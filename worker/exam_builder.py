"""Automated exam + answer-key analyzer: URL or separate image uploads -> preview-ready exam JSON."""

from __future__ import annotations

import hashlib
import io
import re
import tempfile
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from PIL import Image, ImageOps
from pypdf import PdfReader

from .adapters import load_profiles, probe_source, resolve_adapter_name, validate_source_url
from .crawler import Crawler
from .ocr import MAX_BYTES, MAX_FILES, MAX_PAGES, MAX_TOTAL, engine, images, recognize, signature
from .parser import CODE, extract_answers_for_code, split_bundled_pages
from .xlsx_answers import parse_xlsx_answers

SUPPORTED_URL_ADAPTERS = {"chinhphu_article_v2", "zim_article_v2", "aggregator_article_v1"}
SUBJECT_INFO: dict[str, dict] = {
    "english": {"label": "Tiếng Anh", "default_category": "reading", "default_duration": 3600},
    "math": {"label": "Toán", "default_category": "calculus", "default_duration": 5400},
    "physics": {"label": "Vật lý", "default_category": "mechanics", "default_duration": 3000},
    "chemistry": {"label": "Hóa học", "default_category": "organic", "default_duration": 3000},
    "biology": {"label": "Sinh học", "default_category": "general", "default_duration": 3000},
    "history": {"label": "Lịch sử", "default_category": "general", "default_duration": 3000},
    "geography": {"label": "Địa lý", "default_category": "general", "default_duration": 3000},
}
SUBJECT_SECTION_MARKERS: dict[str, tuple[str, ...]] = {
    "english": ("tiếng anh", "tieng anh", "english"),
    "math": ("môn toán", "toán học"),
    "physics": ("vật lý", "vật lí"),
    "chemistry": ("hóa học", "hoá học"),
    "biology": ("sinh học",),
    "history": ("lịch sử",),
    "geography": ("địa lý", "địa lí"),
    "literature": ("ngữ văn",),
    "civics": ("giáo dục công dân", "giáo dục kinh tế"),
    "informatics": ("tin học",),
}


def normalize_subject_key(subject: str | None) -> str:
    cleaned = (subject or "").strip().lower()
    return cleaned if cleaned in SUBJECT_INFO else "english"


def profile_subjects(profile: dict) -> list[str]:
    raw = profile.get("subjects")
    if isinstance(raw, list) and raw:
        items = [normalize_subject_key(item) for item in raw if str(item or "").strip().lower() in SUBJECT_INFO]
        if items:
            return list(dict.fromkeys(items))
    spec_subject = (profile.get("exam_spec") or {}).get("subject")
    if spec_subject:
        return [normalize_subject_key(spec_subject)]
    return ["english"]

# Multi-line passage header: "Read the following ... from <start_or_ocr_token> to <end>."
PASSAGE_HEADER_RE = re.compile(
    r"(?im)^[^\n]*?Read\s+the\s+following\b(?:[^\n]*\n){0,3}?[^\n]*?(?:from|questions?\s+from)\s+([0-9A-Za-zÀ-ỹ]{1,4})\s*(?:to|–|-)\s*(\d{1,3})[^\n]*$"
)
QUESTION_RE = re.compile(r"(?im)(?:^|\n)\s*[.•·\-*]?\s*(?:Question|Câu)\s+(\d+)\s*[.:]\s*")
OPTION_RE = re.compile(r"(?:^|\s)([ABCD])\s*[.)]\s*")
PAIR_INLINE_RE = re.compile(r"(?<!\d)(\d{1,3})\s*[.:-]?\s*([ABCD])(?![A-Za-z0-9])")

ProgressCallback = Callable[[str, int], None]


def _notify(cb: ProgressCallback | None, stage: str, percent: int) -> None:
    if cb is not None:
        cb(stage, max(0, min(100, int(percent))))


def supported_url_profiles(repo_root: Path | None = None) -> list[dict]:
    """Return only configured official/supported sources that can be crawled directly by URL."""
    profiles = load_profiles(repo_root)
    supported = []
    for profile in profiles.values():
        adapter = resolve_adapter_name(profile)
        if adapter not in SUPPORTED_URL_ADAPTERS:
            continue
        # Require exam-bearing articles (skip answer-only index pages without exam pages).
        if profile["id"] == "government-official-answers-2025":
            continue
        supported.append(profile)
    return supported


def match_url_to_profile(url: str, repo_root: Path | None = None) -> dict:
    """Validate that a URL belongs to one of the supported crawlable official sources."""
    clean = (url or "").strip().split("#")[0]
    parsed = urlsplit(clean)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("URL không hợp lệ: chỉ hỗ trợ đường dẫn HTTPS từ trang web được hỗ trợ.")
    profiles = supported_url_profiles(repo_root)
    # 1. Exact seed URL match first so 2025/2026/2024 articles pick their dedicated profile & exam_spec.
    for profile in profiles:
        if any((seed or "").strip().split("#")[0] == clean for seed in (profile.get("seed_urls") or [])):
            validate_source_url(profile, clean)
            return profile
    # 2. Fallback to any supported profile matching allowed_hosts + URL pattern.
    for profile in profiles:
        if parsed.hostname in (profile.get("allowed_hosts") or []):
            validate_source_url(profile, clean)
            return profile
    allowed = ", ".join(
        sorted({h for p in profiles for h in p.get("allowed_hosts", []) if "cdn" not in h and "media." not in h})
    )
    raise ValueError(f"URL không phù hợp để crawl. Chỉ hỗ trợ các trang chính thống đã cấu hình: {allowed}.")


def _is_other_subject_section(section_and_label: str, target_subject: str) -> bool:
    own_markers = SUBJECT_SECTION_MARKERS.get(target_subject, ())
    if own_markers and any(marker in section_and_label for marker in own_markers):
        return False
    for subj, markers in SUBJECT_SECTION_MARKERS.items():
        if subj == target_subject:
            continue
        if any(marker in section_and_label for marker in markers):
            return True
    return False


def select_exam_and_answer_assets(
    bundle: dict,
    exam_code: str | None = None,
    *,
    target_subject: str | None = None,
) -> tuple[list[dict], list[dict], str]:
    """Separate exam pages/PDFs from answer tables/PDFs for the target subject and drop unrelated news thumbnails."""
    exam_assets, answer_assets = [], []
    detected_codes = bundle.get("detected_metadata", {}).get("exam_codes") or []
    target_code = (exam_code or "").strip() or (detected_codes[0] if detected_codes else "")
    detected_subjects = [
        s for s in (bundle.get("detected_metadata", {}).get("subjects") or []) if s in SUBJECT_INFO
    ]
    active_subject = normalize_subject_key(
        target_subject or bundle.get("subject") or (detected_subjects[0] if len(detected_subjects) == 1 else "english")
    )

    for asset in bundle.get("assets") or []:
        url_low = asset["url"].lower()
        sec_low = (asset.get("section", "") + " " + asset.get("label", "")).lower()
        if "/thumb_w/" in url_low or _is_other_subject_section(sec_low, active_subject):
            continue
        role = asset.get("role", "")
        fname = urlsplit(url_low).path.rsplit("/", 1)[-1]
        if role == "suggestion_image" or "goiy" in fname:
            continue
        if role in {"answer_table", "answer_pdf"} or "dapan" in fname:
            if "dapan" in fname and role == "exam_page":
                # Official 2026 article places suggested answer images under exam heading; skip them if official PDF/table exists.
                continue
            answer_assets.append(asset)
        elif role in {"exam_page", "embedded_pdf", "exam_or_attachment_pdf"}:
            # If page has multiple exam codes (e.g. 2023/2024 articles), keep only target_code.
            sec_codes = re.findall(r"mã\s*đề(?:\s*thi)?\s*[:：]?\s*(\d{3,4})", sec_low, re.I)
            if target_code and sec_codes and target_code not in sec_codes:
                continue
            # Skip decorative hero banner images (e.g. "ta-1729..." or "t4-1719..." without page index when ta1..ta4 exist).
            if role == "exam_page" and re.match(r"^t[a]?-\d+\.jpg$", fname):
                continue
            exam_assets.append(asset)

    # Prefer official PDF answer key over image answer tables if both exist, keeping images as fallback.
    answer_assets.sort(key=lambda a: (0 if a.get("format_hint") == "pdf" else 1, a.get("order", 0)))
    return exam_assets, answer_assets, target_code


def _extract_row_numbers(line: str) -> list[int]:
    """Parse a horizontal question-number row ('Câu 1 2 ... 10'), recovering common OCR merges like '2930' or '1 12 13'."""
    raw_tokens = re.findall(r"\d+", line)
    nums: list[int] = []
    for tok in raw_tokens:
        if len(tok) == 4 and nums:
            # Handle fused 2-digit numbers like "2930" -> 29, 30.
            a, b = int(tok[:2]), int(tok[2:])
            if b == a + 1 and a == nums[-1] + 1:
                nums.extend([a, b])
                continue
        val = int(tok)
        if 1 <= val <= 200:
            nums.append(val)
    # Recover OCR dropping a digit on the first column (e.g. "1 12 13 ... 20" -> "11 12 13 ... 20").
    if len(nums) >= 4 and nums[1:] == list(range(nums[1], nums[1] + len(nums) - 1)) and nums[0] != nums[1] - 1:
        if nums[1] > 1:
            nums[0] = nums[1] - 1
    return nums


def _normalize_choice_token(tok: str) -> str | None:
    """Map an OCR cell token from a 'Chọn' row to A/B/C/D."""
    clean = re.sub(r"[^A-Za-zÀ-ỹ€Œ]", "", tok).strip()
    if not clean:
        return None
    up = clean.upper()
    if up in {"A", "B", "C", "D"}:
        return up
    if up in {"CC", "É", "€", "€C", "Œ", "G", "Ẹ", "È", "Ê", "C."}:
        return "C"
    if up in {"DB", "DD", "D."}:
        return "D"
    if up in {"LA", "AA", "AC"}:
        return up[-1] if up[-1] in {"A", "B", "C", "D"} else "A"
    if up in {"BB"}:
        return "B"
    return None


def _extract_choice_row(line: str) -> list[str]:
    """Extract A-D choices from a horizontal answer row ('Chọn A B D ...')."""
    stripped = re.sub(r"(?i)^\s*[`'‘’\"]*(?:ch[oọôơòó]n|chon|đáp\s*án)\b[:|\s]*", "", line).strip()
    stripped = stripped.replace("|", " ")
    choices: list[str] = []
    for tok in stripped.split():
        ch = _normalize_choice_token(tok)
        if ch:
            choices.append(ch)
    return choices


def parse_answer_text(answer_pages: list[dict], exam_code: str | None = None) -> tuple[dict[int, str], list[str]]:
    """Parse answers from horizontal row tables, multi-code columnar tables, or explicit number-letter pairs."""
    warnings: list[str] = []
    answers: dict[int, str] = {}

    # 1. Try multi-code columnar / sectioned parser only when exam_code looks like a numeric MOET code (e.g. 401, 1116).
    if exam_code and re.fullmatch(r"\d{3,4}", exam_code.strip()):
        extracted, _ = extract_answers_for_code(answer_pages, exam_code.strip())
        if extracted:
            return {num: choice for num, (choice, _) in extracted.items()}, warnings

    # 2. Try horizontal paired rows (e.g. MOET 2025 table: "Câu 1 2 3 ... 10" / "Chọn A B D ... A").
    for page in answer_pages:
        lines = [line.strip() for line in (page.get("text") or "").splitlines() if line.strip()]
        idx = 0
        while idx < len(lines) - 1:
            nums = _extract_row_numbers(lines[idx])
            if len(nums) >= 4 and nums == list(range(nums[0], nums[0] + len(nums))):
                for offset in (1, 2):
                    if idx + offset >= len(lines):
                        break
                    choices = _extract_choice_row(lines[idx + offset])
                    if len(choices) == len(nums):
                        for num, ch in zip(nums, choices):
                            answers[num] = ch
                        idx += offset
                        break
            idx += 1

    if answers:
        return answers, warnings

    # 2b. Sequential 'Chọn' rows fallback (4 rows × 10 answers when OCR missed a 'Câu' header row).
    for page in answer_pages:
        seq_rows = []
        for line in (page.get("text") or "").splitlines():
            if re.match(r"(?i)^\s*[`'‘’\"]*(?:ch[oọôơòó]n|chon)\b", line):
                ch = _extract_choice_row(line)
                if len(ch) >= 5:
                    seq_rows.append(ch)
        if seq_rows:
            cursor = 1
            for row in seq_rows:
                for ch in row:
                    answers[cursor] = ch
                    cursor += 1
            return answers, warnings

    # 3. Fallback: explicit pairs like "1. A", "1: B", "Câu 1: C", or compact "1A 2B".
    for page in answer_pages:
        for num_s, ch in PAIR_INLINE_RE.findall(page.get("text") or ""):
            num = int(num_s)
            if 1 <= num <= 200 and num not in answers:
                answers[num] = ch

    if not answers:
        warnings.append("Không trích xuất được đáp án tự động từ ảnh/PDF đáp án; hãy kiểm tra lại cột đáp án trong bản xem trước.")
    return answers, warnings


def _extract_passages_and_ranges(full_text: str) -> tuple[list[dict], dict[int, str]]:
    """Detect reading passage blocks ('Read the following ... from X to Y') and map question numbers to passage IDs."""
    passages: list[dict] = []
    q_to_passage: dict[int, str] = {}
    headers = list(PASSAGE_HEADER_RE.finditer(full_text))
    for idx, match in enumerate(headers):
        raw_start, raw_end = match.group(1), match.group(2)
        end_q = int(raw_end)
        block_start = match.end()
        next_q = QUESTION_RE.search(full_text, block_start)
        next_h = headers[idx + 1].start() if idx + 1 < len(headers) else len(full_text)
        block_end = min(next_q.start() if next_q else len(full_text), next_h)

        if raw_start.isdigit():
            start_q = int(raw_start)
        elif next_q is not None:
            # Recover OCR-mangled start number (e.g. "from I to 6" or "from Tổ to 22") from first following Question N.
            start_q = int(next_q.group(1))
        else:
            continue

        if not (1 <= start_q <= end_q <= 200):
            continue
        body = re.sub(r"[ \t]+\n", "\n", full_text[block_start:block_end]).strip()
        if len(body) >= 40:
            pid = f"p{len(passages) + 1}"
            passages.append({"id": pid, "text": body, "source_pages": [1]})
            for qnum in range(start_q, end_q + 1):
                q_to_passage[qnum] = pid
    return passages, q_to_passage


def _normalize_option_markers(body: str) -> str:
    """Fix common Tesseract misreads of option marker 'C.' (like '€,' or 'Œ.') when flanked by B. and D."""
    return re.sub(r"(?<=\s)[€Œ]\s*[.,]\s*", "C. ", body)


def _parse_options(body: str) -> tuple[str, list[dict]]:
    normalized = _normalize_option_markers(body)
    matches = list(OPTION_RE.finditer(normalized))
    # Prefer the rightmost contiguous A -> B -> C -> D block so geometry/chemistry mentions
    # like 'điểm A.' or 'chất A.' inside the question stem are not misread as choices.
    chosen = []
    for start in range(len(matches) - 4, -1, -1):
        window = matches[start : start + 4]
        if [m.group(1) for m in window] == ["A", "B", "C", "D"]:
            chosen = window
            break
    if not chosen:
        for m in matches:
            letter = m.group(1)
            expected = "ABCD"[len(chosen)] if len(chosen) < 4 else None
            if letter == expected:
                chosen.append(m)
            elif letter == "A" and len(chosen) < 4:
                chosen = [m]
    if len(chosen) < 2:
        return body.strip(), [{"id": c, "text": f"[Kiểm tra phương án {c}]"} for c in "ABCD"]
    stem = normalized[: chosen[0].start()].strip()
    options = []
    for i, m in enumerate(chosen):
        end = chosen[i + 1].start() if i + 1 < len(chosen) else len(normalized)
        text = re.sub(r"\s+", " ", normalized[m.end() : end]).strip() or f"[Kiểm tra phương án {m.group(1)}]"
        options.append({"id": m.group(1), "text": text})
    present = {o["id"] for o in options}
    for c in "ABCD":
        if c not in present:
            options.append({"id": c, "text": f"[Kiểm tra phương án {c}]"})
    options.sort(key=lambda o: "ABCD".index(o["id"]))
    return stem, options


def _strip_exam_footers(text: str) -> str:
    """Remove trailing 'THE END', 'HẾT', page numbers ('Trang 4/4'), and exam-paper footer lines."""
    lines = []
    for line in text.splitlines():
        s = line.strip()
        if re.match(r"^(?:[-=_*]{4,}|Te={3,}.*|.*[-=]{3,}\s*(?:THE\s+END|HẾT)\b.*|THE\s+END\b.*|HẾT\b.*|Trang\s+\d+\s*/\s*\d+)$", s, re.I):
            continue
        if re.search(r"Th[ií]\s+sinh\s+kh[oô]ng\s+được\s+sử\s+dụng|Gi[aá]m\s+th[ịi]\s+kh[oô]ng\s+gi[aả]i\s+th[ií]ch", s, re.I):
            continue
        # Strip inline trailing footer if OCR merged it onto the final option line.
        cleaned = re.sub(r"\s*(?:Te={3,}.*|[-=]{4,}\s*(?:THE\s+END|HẾT).*|\bTHE\s+END\s*[-=]{3,}.*)$", "", line, flags=re.I)
        if cleaned.strip():
            lines.append(cleaned)
    return "\n".join(lines)


def build_exam_package(
    exam_pages: list[dict],
    answer_pages: list[dict],
    *,
    title: str = "",
    subject: str = "english",
    exam_code: str = "",
    source_id: str = "admin-quick-import",
    source_url: str = "https://testtap.io.vn/admin/crawl",
    original_sha256: str = "",
    duration_seconds: int | None = None,
    reference_answers: dict[str, str] | None = None,
    pre_parsed_answers: dict[int, str] | None = None,
) -> dict:
    """Parse OCR/PDF text from exam pages and answer pages into a preview-ready exam package."""
    resolved_subject = normalize_subject_key(subject)
    subject_meta = SUBJECT_INFO[resolved_subject]
    warnings: list[str] = []
    cleaned_pages = [{"page": p.get("page", idx + 1), "text": _strip_exam_footers(p.get("text") or "")} for idx, p in enumerate(exam_pages)]
    full_text = "\n".join(p["text"] for p in cleaned_pages)

    detected_code = exam_code.strip()
    if not detected_code:
        found = CODE.findall(full_text)
        detected_code = found[0] if found else "AUTO"

    if pre_parsed_answers:
        answers = dict(pre_parsed_answers)
    else:
        answers, ans_warnings = parse_answer_text(answer_pages, exam_code=detected_code if detected_code != "AUTO" else None)
        warnings.extend(ans_warnings)

    passages, q_to_passage = _extract_passages_and_ranges(full_text) if resolved_subject == "english" else ([], {})

    # Track page offsets for source_pages attribution.
    offsets, cursor = [], 0
    for page in cleaned_pages:
        txt = page.get("text") or ""
        offsets.append((cursor, cursor + len(txt), page.get("page", 1)))
        cursor += len(txt) + 1

    q_matches = list(QUESTION_RE.finditer(full_text))
    by_number: dict[int, dict] = {}
    invalid_options: list[int] = []
    missing_answers: list[int] = []
    ref_map = reference_answers or {}

    for idx, match in enumerate(q_matches):
        num = int(match.group(1))
        if not (1 <= num <= 200) or num in by_number:
            continue
        end = q_matches[idx + 1].start() if idx + 1 < len(q_matches) else len(full_text)
        # Cut off if a new passage header starts inside this question's tail.
        if resolved_subject == "english":
            next_passage = PASSAGE_HEADER_RE.search(full_text, match.end(), end)
            if next_passage:
                end = next_passage.start()
        body = full_text[match.end() : end].strip()
        stem, options = _parse_options(body)
        if any(o["text"].startswith("[Kiểm tra") for o in options):
            invalid_options.append(num)
        if not stem:
            stem = f"Câu {num}" if resolved_subject != "english" else f"Question {num}"
        src_pages = [pg for s, e, pg in offsets if s < end and e > match.start()] or [1]
        ans = answers.get(num)
        if ans is None and str(num) in ref_map:
            ans = ref_map[str(num)]
            warnings.append(f"Câu {num}: dùng đáp án tham khảo ({ans}) do chưa đọc được từ bảng đáp án.")
        if ans is None:
            missing_answers.append(num)
            ans = "A"
        by_number[num] = {
            "id": f"q{num}",
            "type": "single_choice",
            "stem": stem,
            "passage_id": q_to_passage.get(num),
            "source_pages": src_pages,
            "answer_pages": [1],
            "options": options,
            "answer": ans,
            "explanation": {
                "status": "approved",
                "why_correct": f"Đáp án chính thức: {ans}.",
                "alternatives": {},
                "evidence": f"Đối chiếu trang {src_pages[0]} và bảng đáp án nguồn.",
            },
        }

    ordered_nums = sorted(by_number)
    questions = [by_number[n] for n in ordered_nums]
    if not questions:
        raise ValueError("Không nhận diện được câu hỏi nào (dạng 'Question 1.' hoặc 'Câu 1.') từ ảnh/tài liệu.")

    q_count = len(questions)
    if duration_seconds is None:
        if resolved_subject == "math" and q_count >= 45:
            duration_seconds = 5400
        elif q_count == 40:
            duration_seconds = 3000
        elif q_count == 50:
            duration_seconds = 3600
        else:
            duration_seconds = max(300, q_count * 75)

    if resolved_subject in {"math", "physics", "chemistry"}:
        warnings.append(
            f"Môn {subject_meta['label']}: cần đối chiếu kỹ công thức LaTeX, chỉ số hóa học và hình vẽ/đồ thị trước khi xuất bản."
        )
    if missing_answers:
        warnings.append(f"Thiếu đáp án tự động ở {len(missing_answers)} câu ({missing_answers[:10]}); đang đặt tạm A để bạn chỉnh nhanh trước khi xuất bản.")
    if invalid_options:
        warnings.append(f"Có {len(invalid_options)} câu tách phương án A–D chưa trọn vẹn ({invalid_options[:10]}); nên kiểm tra lại trong bản xem trước.")

    clean_title = (title or "").strip() or f"Đề thi {subject_meta['label']} — Mã đề {detected_code}"
    slug = re.sub(r"[^a-z0-9]+", "-", f"{source_id}-{resolved_subject}-{detected_code}".lower()).strip("-")[:96] or "exam-import"
    sha = original_sha256 if re.fullmatch(r"[a-f0-9]{64}", original_sha256 or "") else hashlib.sha256(full_text.encode()).hexdigest()

    package = {
        "schema_version": "0.1.0",
        "exam": {
            "id": slug,
            "version": 1,
            "title": clean_title,
            "subject": resolved_subject,
            "category": subject_meta["default_category"],
            "exam_code": detected_code,
            "duration_seconds": int(duration_seconds),
            "scoring_policy": "single-choice-equal-10-v1",
        },
        "source": {
            "id": source_id,
            "kind": "permission_granted",
            "reference": source_url,
            "rights_status": "pending",
            "rights_evidence": "Quản trị viên xác nhận trực tiếp trên /admin/crawl.",
            "original_sha256": sha,
        },
        "passages": passages,
        "questions": questions,
        "review": {
            "status": "needs_review",
            "reviewer": None,
            "reviewed_content_sha256": None,
            "notes": "Tự động phân tích từ ảnh/URL; quản trị viên xem trước trước khi xuất bản.",
        },
    }
    return {
        "package": package,
        "summary": {
            "subject": resolved_subject,
            "question_count": q_count,
            "answered_count": q_count - len(missing_answers),
            "missing_answers": missing_answers,
            "invalid_options": invalid_options,
            "passages_count": len(passages),
            "duration_seconds": duration_seconds,
            "exam_code": detected_code,
        },
        "warnings": warnings,
    }


def _find_line_runs(length: int, ratio_fn, min_ratio: float) -> list[int]:
    raw = [i for i in range(length) if ratio_fn(i) >= min_ratio]
    groups: list[list[int]] = []
    for pos in raw:
        if not groups or pos > groups[-1][-1] + 4:
            groups.append([pos])
        else:
            groups[-1].append(pos)
    return [sum(g) // len(g) for g in groups]


def _ocr_answer_image(img: Image.Image, tesseract_exe: str) -> str:
    """Detect bordered answer tables, erase grid lines inside the table box, and OCR cleanly."""
    gray = img.convert("L")
    w, h = gray.size
    if w >= 200 and h >= 100 and w * h <= 8_000_000:
        px = gray.load()
        h_lines = _find_line_runs(h, lambda y: sum(1 for x in range(0, w, 2) if px[x, y] < 220) / max(1, w // 2), 0.35)
        if len(h_lines) >= 2:
            y0, y1 = h_lines[0], h_lines[-1]
            th = max(1, y1 - y0)
            v_lines = _find_line_runs(
                w, lambda x: sum(1 for y in range(y0, y1 + 1, 2) if px[x, y] < 220) / max(1, th // 2), 0.45
            )
            if len(v_lines) >= 3:
                clean = gray.copy()
                cpx = clean.load()
                x0, x1 = v_lines[0], v_lines[-1]
                for y in h_lines:
                    for dy in range(-3, 4):
                        if 0 <= y + dy < h:
                            for x in range(max(0, x0 - 4), min(w, x1 + 5)):
                                cpx[x, y + dy] = 255
                for x in v_lines:
                    for dx in range(-3, 4):
                        if 0 <= x + dx < w:
                            for y in range(max(0, y0 - 4), min(h, y1 + 5)):
                                cpx[x + dx, y] = 255
                crop = ImageOps.autocontrast(
                    clean.crop((max(0, x0 - 10), max(0, y0 - 10), min(w, x1 + 10), min(h, y1 + 10)))
                )
                return recognize(crop, tesseract_exe, psm=6, lang="eng")
    return recognize(img, tesseract_exe, psm=6)


def _extract_pages_from_bytes(
    blobs: list[bytes],
    *,
    is_answer: bool = False,
    on_progress: ProgressCallback | None = None,
    progress_start: int = 0,
    progress_end: int = 100,
    label: str = "trang đề",
) -> list[dict]:
    """Extract text pages from image/PDF byte payloads using pypdf (for text PDFs) or Tesseract OCR."""
    if not blobs:
        return []
    if len(blobs) > MAX_FILES:
        raise ValueError(f"Tối đa {MAX_FILES} file mỗi nhóm.")
    total = sum(len(b) for b in blobs)
    if any(not b or len(b) > MAX_BYTES for b in blobs) or total > MAX_TOTAL:
        raise ValueError("Mỗi file tối đa 10 MiB và tổng tối đa 50 MiB.")

    pages: list[dict] = []
    tesseract_exe: str | None = None
    total_blobs = len(blobs)
    with tempfile.TemporaryDirectory(prefix="testtap-analyze-") as tmpdir:
        tmp = Path(tmpdir)
        for idx, data in enumerate(blobs):
            pct = progress_start + int((idx / max(1, total_blobs)) * (progress_end - progress_start))
            _notify(on_progress, f"Đang nhận dạng OCR {label} {idx + 1}/{total_blobs}…", pct)
            kind = signature(data)
            path = tmp / f"doc-{idx}.{kind}"
            path.write_bytes(data)
            if kind == "pdf":
                reader = PdfReader(io.BytesIO(data))
                if not reader.is_encrypted and len(reader.pages) <= MAX_PAGES:
                    pdf_texts = [(p.extract_text() or "").strip() for p in reader.pages]
                    if any(len(t) >= 20 for t in pdf_texts):
                        for txt in pdf_texts:
                            pages.append({"page": len(pages) + 1, "text": txt})
                        continue
            if tesseract_exe is None:
                tesseract_exe = engine()
            for img, err in images(path):
                if len(pages) >= MAX_PAGES:
                    raise ValueError(f"Tổng số trang vượt giới hạn {MAX_PAGES} trang.")
                if img is None:
                    raise ValueError(err or "Không đọc được ảnh/trang PDF.")
                try:
                    txt = _ocr_answer_image(img, tesseract_exe) if is_answer else recognize(img, tesseract_exe, psm=6)
                finally:
                    img.close()
                pages.append({"page": len(pages) + 1, "text": txt})
    return pages


def analyze_from_uploads(
    exam_blobs: list[bytes],
    answer_blobs: list[bytes],
    *,
    title: str = "",
    subject: str = "english",
    exam_code: str = "",
    duration_seconds: int | None = None,
    on_progress: ProgressCallback | None = None,
) -> dict:
    """Analyze separately uploaded exam images/PDFs and answer-key images/PDFs/XLSX into a preview package."""
    if not exam_blobs:
        raise ValueError("Cần tải lên ít nhất 1 ảnh hoặc PDF trang đề thi.")
    resolved_subject = normalize_subject_key(subject)
    _notify(on_progress, "Đang chuẩn bị OCR ảnh đề thi…", 10)
    digest = hashlib.sha256(b"".join(hashlib.sha256(b).digest() for b in exam_blobs + answer_blobs)).hexdigest()
    exam_pages = _extract_pages_from_bytes(
        exam_blobs,
        is_answer=False,
        on_progress=on_progress,
        progress_start=15,
        progress_end=75 if answer_blobs else 90,
        label="trang đề",
    )
    xlsx_blobs = [b for b in answer_blobs if b.startswith(b"PK\x03\x04")]
    media_answer_blobs = [b for b in answer_blobs if not b.startswith(b"PK\x03\x04")]
    answer_pages = (
        _extract_pages_from_bytes(
            media_answer_blobs,
            is_answer=True,
            on_progress=on_progress,
            progress_start=75,
            progress_end=92,
            label="bảng đáp án",
        )
        if media_answer_blobs
        else []
    )
    pre_parsed_answers: dict[int, str] | None = None
    extra_warnings: list[str] = []
    if xlsx_blobs:
        detected_code = exam_code.strip()
        if not detected_code:
            found = CODE.findall("\n".join(p.get("text") or "" for p in exam_pages))
            detected_code = found[0] if found else ""
        if not detected_code:
            extra_warnings.append("File đáp án XLSX cần nhập Mã đề để ghép đúng cột đáp án.")
        else:
            parsed_xlsx: dict[int, str] = {}
            for blob in xlsx_blobs:
                rows, issues = parse_xlsx_answers(blob, detected_code)
                for q_num, (ans, _sheet) in rows.items():
                    parsed_xlsx[q_num] = ans
                if issues:
                    extra_warnings.append(f"XLSX đáp án ({detected_code}): {', '.join(issues)}")
            if parsed_xlsx:
                pre_parsed_answers = parsed_xlsx

    if not answer_pages and not pre_parsed_answers:
        split_exam, split_ans = split_bundled_pages(exam_pages)
        if split_exam and split_ans:
            exam_pages, answer_pages = split_exam, split_ans

    _notify(on_progress, "Đang tách đoạn đọc, câu hỏi và ghép đáp án…", 95)
    result = build_exam_package(
        exam_pages,
        answer_pages,
        title=title,
        subject=resolved_subject,
        exam_code=exam_code,
        source_id="admin-image-upload",
        source_url="https://testtap.io.vn/admin/crawl",
        original_sha256=digest,
        duration_seconds=duration_seconds,
        pre_parsed_answers=pre_parsed_answers,
    )
    if extra_warnings:
        result["warnings"] = extra_warnings + result["warnings"]
    result["detected_assets"] = {
        "exam_files": len(exam_blobs),
        "answer_files": len(answer_blobs),
    }
    _notify(on_progress, "Hoàn tất phân tích đề thi.", 100)
    return result


def analyze_from_url(
    url: str,
    *,
    subject: str = "",
    exam_code: str = "",
    crawler: Crawler | None = None,
    on_progress: ProgressCallback | None = None,
) -> dict:
    """Crawl one supported official URL, separate exam vs answer assets, OCR/parse, and return preview package."""
    profile = match_url_to_profile(url)
    policy = profile.get("fetch_policy") or {}
    owned = crawler is None
    if crawler is None:
        crawler = Crawler(
            profile["allowed_hosts"],
            delay=policy.get("min_delay_sec", 2),
            max_bytes=policy.get("max_bytes", 10_000_000),
            max_redirects=policy.get("max_redirects", 2),
        )
    try:
        _notify(on_progress, "Đang tải bài viết từ trang chính thống…", 8)
        bundle = probe_source(profile, url=url, crawler=crawler)
        prof_subjects = profile_subjects(profile)
        detected_subjects = [
            s for s in (bundle.get("detected_metadata", {}).get("subjects") or []) if s in SUBJECT_INFO
        ]
        resolved_subject = normalize_subject_key(
            subject
            or (profile.get("exam_spec") or {}).get("subject")
            or (prof_subjects[0] if len(prof_subjects) == 1 else "")
            or (detected_subjects[0] if detected_subjects else "english")
        )
        exam_assets, answer_assets, target_code = select_exam_and_answer_assets(
            bundle,
            exam_code=exam_code,
            target_subject=resolved_subject,
        )
        if not exam_assets:
            raise ValueError("Trang web không chứa ảnh hoặc PDF trang đề thi hợp lệ để phân tích.")
        crawler.max_bytes = MAX_BYTES
        # Static CDN image assets can be fetched with a shorter respectful pause than HTML pages.
        if owned and hasattr(crawler, "delay"):
            crawler.delay = min(crawler.delay, 0.4)
        exam_blobs = []
        selected_exam = exam_assets[:MAX_FILES]
        for idx, asset in enumerate(selected_exam):
            _notify(on_progress, f"Đang tải tài liệu trang đề ({idx + 1}/{len(selected_exam)})…", 15 + int(idx * 15 / max(1, len(selected_exam))))
            exam_blobs.append(crawler.fetch(asset["url"])[0])
        answer_blobs = []
        selected_ans = answer_assets[:4]
        for idx, asset in enumerate(selected_ans):
            _notify(on_progress, f"Đang tải ảnh/PDF đáp án ({idx + 1}/{len(selected_ans)})…", 30 + int(idx * 8 / max(1, len(selected_ans))))
            answer_blobs.append(crawler.fetch(asset["url"])[0])
    finally:
        if owned:
            crawler.close()

    exam_pages = _extract_pages_from_bytes(
        exam_blobs,
        is_answer=False,
        on_progress=on_progress,
        progress_start=40,
        progress_end=82 if answer_blobs else 92,
        label="trang đề",
    )
    answer_pages = (
        _extract_pages_from_bytes(
            answer_blobs,
            is_answer=True,
            on_progress=on_progress,
            progress_start=82,
            progress_end=94,
            label="bảng đáp án",
        )
        if answer_blobs
        else []
    )
    if not answer_pages:
        split_exam, split_ans = split_bundled_pages(exam_pages)
        if split_exam and split_ans:
            exam_pages, answer_pages = split_exam, split_ans
    _notify(on_progress, "Đang tách đoạn đọc, câu hỏi và ghép đáp án…", 96)
    spec = profile.get("exam_spec") or {}
    result = build_exam_package(
        exam_pages,
        answer_pages,
        title=bundle.get("title", ""),
        subject=resolved_subject,
        exam_code=target_code,
        source_id=profile["id"],
        source_url=bundle["page_url"],
        original_sha256=bundle["article_sha256"],
        duration_seconds=spec.get("duration_seconds"),
        reference_answers=bundle.get("reference_answers") or None,
    )
    result["warnings"] = list(bundle.get("warnings") or []) + result["warnings"]
    result["detected_assets"] = {
        "source_id": profile["id"],
        "subject": resolved_subject,
        "adapter": bundle["adapter"],
        "exam_assets": [a["url"] for a in exam_assets],
        "answer_assets": [a["url"] for a in answer_assets],
    }
    _notify(on_progress, "Hoàn tất phân tích đề thi.", 100)
    return result
