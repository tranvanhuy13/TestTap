"""Automated exam + answer-key analyzer: URL or separate image uploads -> preview-ready exam JSON."""

from __future__ import annotations

import hashlib
import io
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from pypdf import PdfReader

from .adapters import load_profiles, probe_source, resolve_adapter_name, validate_source_url
from .crawler import Crawler
from .ocr import MAX_BYTES, MAX_FILES, MAX_PAGES, MAX_TOTAL, engine, images, recognize, signature
from .parser import CODE, extract_answers_for_code

SUPPORTED_URL_ADAPTERS = {"chinhphu_article_v2", "zim_article_v2"}
OTHER_SUBJECT_MARKERS = (
    "giáo dục công dân",
    "giáo dục kinh tế",
    "địa lý",
    "địa lí",
    "hóa học",
    "hoá học",
    "lịch sử",
    "vật lý",
    "vật lí",
    "môn toán",
    "ngữ văn",
    "sinh học",
    "tin học",
)

PASSAGE_HEADER_RE = re.compile(
    r"(?im)^.*Read\s+the\s+following\s+[^\n]*?(?:from|questions?\s+from)?\s*(\d+)\s*(?:to|–|-)\s*(\d+)[^\n]*$"
)
QUESTION_RE = re.compile(r"(?im)(?:^|\n)\s*(?:Question|Câu)\s+(\d+)\s*[.:]\s*")
OPTION_RE = re.compile(r"(?:^|\s)([ABCD])\s*[.)]\s+")
PAIR_INLINE_RE = re.compile(r"(?<!\d)(\d{1,3})\s*[.:-]?\s*([ABCD])(?![A-Za-z0-9])")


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
    for profile in supported_url_profiles(repo_root):
        if parsed.hostname in (profile.get("allowed_hosts") or []):
            validate_source_url(profile, clean)
            return profile
    allowed = ", ".join(
        sorted({h for p in supported_url_profiles(repo_root) for h in p.get("allowed_hosts", []) if "cdn" not in h and "media." not in h})
    )
    raise ValueError(f"URL không phù hợp để crawl. Chỉ hỗ trợ các trang chính thống đã cấu hình: {allowed}.")


def select_exam_and_answer_assets(bundle: dict, exam_code: str | None = None) -> tuple[list[dict], list[dict], str]:
    """Separate English exam pages from answer tables/PDFs and drop unrelated news thumbnails."""
    exam_assets, answer_assets = [], []
    detected_codes = bundle.get("detected_metadata", {}).get("exam_codes") or []
    target_code = (exam_code or "").strip() or (detected_codes[0] if detected_codes else "")

    for asset in bundle.get("assets") or []:
        url_low = asset["url"].lower()
        sec_low = (asset.get("section", "") + " " + asset.get("label", "")).lower()
        if "/thumb_w/" in url_low or any(sub in sec_low for sub in OTHER_SUBJECT_MARKERS):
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
        elif role == "exam_page":
            # If page has multiple exam codes (e.g. 2023 has 401/402/405/409/416), keep only target_code.
            sec_codes = re.findall(r"mã\s*đề(?:\s*thi)?\s*[:：]?\s*(\d{3,4})", sec_low, re.I)
            if target_code and sec_codes and target_code not in sec_codes:
                continue
            # Skip decorative hero banner images (e.g. "ta-1729..." or "t4-1719..." without page index when ta1..ta4 exist).
            if re.match(r"^t[a]?-\d+\.jpg$", fname):
                continue
            exam_assets.append(asset)

    # Prefer official PDF answer key over image answer tables if both exist, keeping images as fallback.
    answer_assets.sort(key=lambda a: (0 if a.get("format_hint") == "pdf" else 1, a.get("order", 0)))
    return exam_assets, answer_assets, target_code


def parse_answer_text(answer_pages: list[dict], exam_code: str | None = None) -> tuple[dict[int, str], list[str]]:
    """Parse answers from horizontal row tables, multi-code columnar tables, or explicit number-letter pairs."""
    warnings: list[str] = []
    answers: dict[int, str] = {}

    # 1. Try multi-code columnar / sectioned parser if exam_code is provided.
    if exam_code:
        extracted, _ = extract_answers_for_code(answer_pages, exam_code)
        if extracted:
            return {num: choice for num, (choice, _) in extracted.items()}, warnings

    # 2. Try horizontal paired rows (e.g. MOET 2025 table: "Câu 1 2 3 ... 10" / "Chọn A B D ... A").
    for page in answer_pages:
        lines = [line.strip() for line in (page.get("text") or "").splitlines() if line.strip()]
        idx = 0
        while idx < len(lines) - 1:
            nums = [int(tok) for tok in re.findall(r"\b(\d{1,3})\b", lines[idx]) if 1 <= int(tok) <= 200]
            if len(nums) >= 4 and nums == list(range(nums[0], nums[0] + len(nums))):
                # Look ahead up to 2 lines for matching A-D choices.
                for offset in (1, 2):
                    if idx + offset >= len(lines):
                        break
                    choices = re.findall(r"\b([ABCD])\b", lines[idx + offset])
                    if len(choices) == len(nums):
                        for num, ch in zip(nums, choices):
                            answers[num] = ch
                        idx += offset
                        break
            idx += 1

    if answers:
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
        start_q, end_q = int(match.group(1)), int(match.group(2))
        if not (1 <= start_q <= end_q <= 200):
            continue
        block_start = match.end()
        next_q = QUESTION_RE.search(full_text, block_start)
        next_h = headers[idx + 1].start() if idx + 1 < len(headers) else len(full_text)
        block_end = min(next_q.start() if next_q else len(full_text), next_h)
        body = re.sub(r"[ \t]+\n", "\n", full_text[block_start:block_end]).strip()
        if len(body) >= 40:
            pid = f"p{len(passages) + 1}"
            passages.append({"id": pid, "text": body, "source_pages": [1]})
            for qnum in range(start_q, end_q + 1):
                q_to_passage[qnum] = pid
    return passages, q_to_passage


def _parse_options(body: str) -> tuple[str, list[dict]]:
    matches = list(OPTION_RE.finditer(body))
    # Keep the last valid sequence of A, B, C, D in case stem contains stray letters.
    chosen = []
    for m in matches:
        letter = m.group(1)
        expected = "ABCD"[len(chosen)] if len(chosen) < 4 else None
        if letter == expected:
            chosen.append(m)
        elif letter == "A" and len(chosen) < 4:
            chosen = [m]
    if len(chosen) < 2:
        return body.strip(), [{"id": c, "text": f"[Kiểm tra phương án {c}]"} for c in "ABCD"]
    stem = body[: chosen[0].start()].strip()
    options = []
    for i, m in enumerate(chosen):
        end = chosen[i + 1].start() if i + 1 < len(chosen) else len(body)
        text = re.sub(r"\s+", " ", body[m.end() : end]).strip() or f"[Kiểm tra phương án {m.group(1)}]"
        options.append({"id": m.group(1), "text": text})
    present = {o["id"] for o in options}
    for c in "ABCD":
        if c not in present:
            options.append({"id": c, "text": f"[Kiểm tra phương án {c}]"})
    options.sort(key=lambda o: "ABCD".index(o["id"]))
    return stem, options


def build_exam_package(
    exam_pages: list[dict],
    answer_pages: list[dict],
    *,
    title: str = "",
    exam_code: str = "",
    source_id: str = "admin-quick-import",
    source_url: str = "https://testtap.io.vn/admin/crawl",
    original_sha256: str = "",
    duration_seconds: int | None = None,
    reference_answers: dict[str, str] | None = None,
) -> dict:
    """Parse OCR/PDF text from exam pages and answer pages into a preview-ready exam package."""
    warnings: list[str] = []
    full_text = "\n".join(p.get("text") or "" for p in exam_pages)

    detected_code = exam_code.strip()
    if not detected_code:
        found = CODE.findall(full_text)
        detected_code = found[0] if found else "AUTO"

    answers, ans_warnings = parse_answer_text(answer_pages, exam_code=detected_code if detected_code != "AUTO" else None)
    warnings.extend(ans_warnings)

    passages, q_to_passage = _extract_passages_and_ranges(full_text)

    # Track page offsets for source_pages attribution.
    offsets, cursor = [], 0
    for page in exam_pages:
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
        next_passage = PASSAGE_HEADER_RE.search(full_text, match.end(), end)
        if next_passage:
            end = next_passage.start()
        body = full_text[match.end() : end].strip()
        stem, options = _parse_options(body)
        if any(o["text"].startswith("[Kiểm tra") for o in options):
            invalid_options.append(num)
        if not stem:
            stem = f"Question {num}"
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
        if q_count == 40:
            duration_seconds = 3000
        elif q_count == 50:
            duration_seconds = 3600
        else:
            duration_seconds = max(300, q_count * 75)

    if missing_answers:
        warnings.append(f"Thiếu đáp án tự động ở {len(missing_answers)} câu ({missing_answers[:10]}); đang đặt tạm A để bạn chỉnh nhanh trước khi xuất bản.")
    if invalid_options:
        warnings.append(f"Có {len(invalid_options)} câu tách phương án A–D chưa trọn vẹn ({invalid_options[:10]}); nên kiểm tra lại trong bản xem trước.")

    clean_title = (title or "").strip() or f"Đề thi Tiếng Anh — Mã đề {detected_code}"
    slug = re.sub(r"[^a-z0-9]+", "-", f"{source_id}-{detected_code}".lower()).strip("-")[:96] or "exam-import"
    sha = original_sha256 if re.fullmatch(r"[a-f0-9]{64}", original_sha256 or "") else hashlib.sha256(full_text.encode()).hexdigest()

    package = {
        "schema_version": "0.1.0",
        "exam": {
            "id": slug,
            "version": 1,
            "title": clean_title,
            "subject": "english",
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


def _extract_pages_from_bytes(blobs: list[bytes]) -> list[dict]:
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
    with tempfile.TemporaryDirectory(prefix="testtap-analyze-") as tmpdir:
        tmp = Path(tmpdir)
        for idx, data in enumerate(blobs):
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
                    txt = recognize(img, tesseract_exe)
                finally:
                    img.close()
                pages.append({"page": len(pages) + 1, "text": txt})
    return pages


def analyze_from_uploads(
    exam_blobs: list[bytes],
    answer_blobs: list[bytes],
    *,
    title: str = "",
    exam_code: str = "",
    duration_seconds: int | None = None,
) -> dict:
    """Analyze separately uploaded exam images/PDFs and answer-key images/PDFs into a preview package."""
    if not exam_blobs:
        raise ValueError("Cần tải lên ít nhất 1 ảnh hoặc PDF trang đề thi.")
    digest = hashlib.sha256(b"".join(hashlib.sha256(b).digest() for b in exam_blobs + answer_blobs)).hexdigest()
    exam_pages = _extract_pages_from_bytes(exam_blobs)
    answer_pages = _extract_pages_from_bytes(answer_blobs) if answer_blobs else []
    result = build_exam_package(
        exam_pages,
        answer_pages,
        title=title,
        exam_code=exam_code,
        source_id="admin-image-upload",
        source_url="https://testtap.io.vn/admin/crawl",
        original_sha256=digest,
        duration_seconds=duration_seconds,
    )
    result["detected_assets"] = {
        "exam_files": len(exam_blobs),
        "answer_files": len(answer_blobs),
    }
    return result


def analyze_from_url(url: str, *, exam_code: str = "", crawler: Crawler | None = None) -> dict:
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
        bundle = probe_source(profile, url=url, crawler=crawler)
        exam_assets, answer_assets, target_code = select_exam_and_answer_assets(bundle, exam_code=exam_code)
        if not exam_assets:
            raise ValueError("Trang web không chứa ảnh trang đề thi hợp lệ để phân tích.")
        crawler.max_bytes = MAX_BYTES
        exam_blobs = [crawler.fetch(a["url"])[0] for a in exam_assets[:MAX_FILES]]
        answer_blobs = [crawler.fetch(a["url"])[0] for a in answer_assets[:4]]
    finally:
        if owned:
            crawler.close()

    exam_pages = _extract_pages_from_bytes(exam_blobs)
    answer_pages = _extract_pages_from_bytes(answer_blobs) if answer_blobs else []
    spec = profile.get("exam_spec") or {}
    result = build_exam_package(
        exam_pages,
        answer_pages,
        title=bundle.get("title", ""),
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
        "adapter": bundle["adapter"],
        "exam_assets": [a["url"] for a in exam_assets],
        "answer_assets": [a["url"] for a in answer_assets],
    }
    return result
