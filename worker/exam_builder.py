"""Automated exam + answer-key analyzer: URL or separate image uploads -> preview-ready exam JSON."""

from __future__ import annotations

import copy
import hashlib
import io
import json
import re
import tempfile
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator
from PIL import Image, ImageOps
from pypdf import PdfReader

from .adapters import load_profiles, probe_source, resolve_adapter_name, validate_source_url
from .crawler import Crawler
from .docx_parser import is_docx_bytes, parse_docx_bytes
from .gemini_vision import (
    GeminiQuotaError,
    GeminiVisionError,
    extract_answers_with_gemini,
    extract_exam_with_gemini,
    is_gemini_configured,
    reread_suspect_questions_with_gemini,
)
from .layout_ocr import recognize_page_with_optional_onnx
from .ocr import MAX_BYTES, MAX_FILES, MAX_PAGES, MAX_TOTAL, engine, images, recognize, recognize_with_layout, signature
from .parser import CODE, extract_answers_for_code, split_bundled_pages
from .rich_ocr_bridge import is_rich_ocr_available, recognize_pages_with_pix2text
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
# Tolerates OCR border/column rule '|' before markers and common OCR misreads of 'Câu'
# ('Cầu 7:', 'âu 6:'). Bare 'âu' is strictly word-bounded so words like 'hậu'/'bầu' never match.
QUESTION_LINE_RE = re.compile(
    r"(?im)(?:^|\n)\s*(?:[|!\[\]{}]\s*)*[.•·\-*]?\s*(?:Question|C[âầấẩẫậ]u|(?<![A-Za-zÀ-ỹ])âu)\s+(\d{1,3})\s*[.:]\s*"
)
QUESTION_INLINE_RE = re.compile(
    r"(?i)(?<=[.?!|)])\s+(?:[|!\[\]{}]\s*)*[.•·\-*]?\s*(?:Question|C[âầấẩẫậ]u|(?<![A-Za-zÀ-ỹ])âu)\s+(\d{1,3})\s*[.:]\s*"
)
QUESTION_RE = QUESTION_LINE_RE
PIPE_BEFORE_QUESTION_RE = re.compile(
    r"(?i)[ \t]*\|[ \t]*(?=(?:Question|C[âầấẩẫậ]u|(?<![A-Za-zÀ-ỹ])âu)\s+\d{1,3}\s*[.:])"
)
VERTICAL_RULE_LINE_START_RE = re.compile(r"(?m)^[ \t]*(?:\|[ \t]*)+")
VERTICAL_RULE_INLINE_RE = re.compile(r"[ \t]+\|[ \t]+")
OCR_NOISE_RE = re.compile(r"==|[@©®§¢¥¤¡]|['‘’`]\s*—|[“\"']\s*=|\b[xyz]\?(?=\s*[+\-=\d)])")
OCR_GIBBERISH_TOKEN_RE = re.compile(r"(?<![\w\\])(?:[a-z][A-Z][A-Za-z0-9]*|[A-Z][a-z]+[A-Z][A-Za-z0-9]*|[A-Z]{1,2}\d)(?![\w])")
OPTION_MARKER_IN_STEM_RE = re.compile(r"(?:^|\s)[ABCD]\s*[.)]\s*\S")
OPTION_RE = re.compile(r"(?:^|\s)([ABCD])\s*[.)]\s*")
PAIR_INLINE_RE = re.compile(r"(?<!\d)(\d{1,3})\s*[.:-]?\s*([ABCD])(?![A-Za-z0-9])")
RICH_MATH_SUBJECTS = {"math", "physics", "chemistry", "biology"}
FIGURE_CUE_RE = re.compile(
    r"(?i)(?:hình\s*(?:vẽ|bên|dưới|trên|minh\s*họa|\d+)|đồ\s*thị(?:\s+hàm\s+số)?|"
    r"bảng\s*biến\s*thiên|bảng\s*số\s*liệu|biểu\s*đồ|sơ\s*đồ|mạch\s*điện|phả\s*hệ|"
    r"như\s*hình|như\s*bảng|như\s*đồ\s*thị|như\s*sơ\s*đồ|như\s*sau\s*:)"
)
SET_SYMBOL_MAP = {"R": r"\mathbb{R}", "Z": r"\mathbb{Z}", "N": r"\mathbb{N}", "Q": r"\mathbb{Q}", "C": r"\mathbb{C}"}
BROKEN_MATH_FONT_RE = re.compile(r"[\uf000-\uf8ff\ufffd]")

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


def normalize_math_ocr_text(text: str, subject: str = "math") -> str:
    """Repair common Tesseract OCR math/STEM misreads and wrap key math expressions in LaTeX \\(...\\)."""
    if not text or normalize_subject_key(subject) not in RICH_MATH_SUBJECTS:
        return text

    out = text
    # Strip stray box/divider OCR tokens right before option A. or at end of stem (e.g. "cel | A. (0;5).")
    out = re.sub(r"(?i)\b(?:cel|ce|co|ee)\s*\|\s*(?=[ABCD]\s*[.)]|$)", "", out)
    # Fix em-dash/en-dash used as minus sign inside formulas or intervals: "2—x", "(—œ; 2)", "(—00; + 00)"
    out = re.sub(r"(?<=[0-9a-zA-Z()=;,+\s])[—–−](?=\s*(?:[0-9a-zA-Z(∞]|00|oo|œ))", "-", out)
    out = re.sub(r"(?<=[0-9a-zA-Z])-(?=[a-zA-Z]\b)", " - ", out)

    # Fix universal quantifier + set membership: "Vx € R", "Vx e R", "∀x € R", "V x ∈ R"
    def _replace_forall(m: re.Match) -> str:
        var = m.group(1)
        sym = SET_SYMBOL_MAP.get(m.group(2).upper(), m.group(2))
        star = m.group(3) or ""
        return rf"\(\forall {var} \in {sym}{star}\)"

    out = re.sub(
        r"(?:∀|(?<![A-Za-zÀ-ỹ])[Vv])\s*([xyzntmkab])\s*(?:€|£|∈|e)\s*([RZNQC])(\*?)(?![A-Za-zÀ-ỹ])",
        _replace_forall,
        out,
    )

    # Fix standalone set membership: "x € R", "n € N*"
    def _replace_in_set(m: re.Match) -> str:
        var = m.group(1)
        sym = SET_SYMBOL_MAP.get(m.group(2).upper(), m.group(2))
        star = m.group(3) or ""
        return rf"\({var} \in {sym}{star}\)"

    out = re.sub(
        r"(?<![\\A-Za-zÀ-ỹ])([xyzntmkab])\s*(?:€|£|∈)\s*([RZNQC])(\*?)(?![A-Za-zÀ-ỹ])",
        _replace_in_set,
        out,
    )

    # Fix OCR misreads of infinity inside intervals: "(—œ; 2)", "(—00; + 00)", "(2; +00)", "(-oo; +oo)"
    inf_token = r"(?:00|oo|œ|∞)"
    out = re.sub(rf"([(\[])\s*-\s*{inf_token}\s*([;,])\s*\+\s*{inf_token}\s*([)\]])", r"\\(\1-\\infty\2 +\\infty\3\\)", out)
    out = re.sub(rf"([(\[])\s*-\s*{inf_token}\s*([;,])\s*([^)\];\n]{{1,20}}?)\s*([)\]])", r"\\(\1-\\infty\2 \3\4\\)", out)
    out = re.sub(rf"([(\[])\s*([^(\[;\n]{{1,20}}?)\s*([;,])\s*\+\s*{inf_token}\s*([)\]])", r"\\(\1\2\3 +\\infty\4\\)", out)
    # Standalone +00 / -00 / -œ left over in partial intervals (e.g. "+00)" after mangled marker)
    out = re.sub(rf"\+\s*{inf_token}(?=\s*[)\];,.]|$)", r"\\(+\\infty\\)", out)
    out = re.sub(rf"-\s*{inf_token}(?=\s*[)\];,.]|$)", r"\\(-\\infty\\)", out)

    # Fix common comparison / arithmetic symbols when unambiguous
    out = re.sub(r"(?<![\\<])<=(?!=)", r"\\(\\le\\)", out)
    out = re.sub(r"(?<![\\>])>=(?!=)", r"\\(\\ge\\)", out)
    out = re.sub(r"(?<![\\!])!=(?!=)", r"\\(\\ne\\)", out)
    out = re.sub(r"\s{2,}", " ", out)
    return out.strip()


def _clean_trailing_option_noise(text: str) -> str:
    """Remove stray multi-line OCR fraction/footer fragments leaked after option D."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    while len(lines) >= 2:
        last = lines[-1]
        if re.match(r"^[_|~\\-]{1,4}\s+", last) or re.fullmatch(r"[_\-\s0-9A-Za-z+=/|\\]{4,}", last) and "_" in last:
            lines.pop()
            continue
        break
    return " ".join(lines).strip()


def _normalize_option_markers(body: str) -> str:
    """Fix common Tesseract misreads of option markers ('€,'/'Œ.' -> 'C. ', and leading 'A, ' before 'B.')."""
    out = re.sub(r"(?<=\s)[€Œ]\s*[.,]\s*", "C. ", body)
    if re.search(r"(?:^|\s)B\s*[.)]\s*", out) and not re.search(r"(?:^|\s)A\s*[.)]\s*", out):
        out = re.sub(r"(?m)(^|\s|[:?]|bằng|là|đây)([ \t]+)A,\s+(?=\S)", r"\1\2A. ", out, count=1)
        out = re.sub(r"(?m)^A,\s+(?=\S)", "A. ", out, count=1)
    return out


def _find_best_partial_options(matches: list[re.Match]) -> list[re.Match]:
    """Find the rightmost strictly increasing subsequence of A..D markers (length >= 2) when OCR garbled one marker."""
    order = {"A": 0, "B": 1, "C": 2, "D": 3}
    best: list[re.Match] = []
    n = len(matches)
    for start in range(n - 1, -1, -1):
        seq = [matches[start]]
        last_ord = order[matches[start].group(1)]
        for nxt in range(start + 1, n):
            cur_ord = order[matches[nxt].group(1)]
            if cur_ord > last_ord:
                seq.append(matches[nxt])
                last_ord = cur_ord
        if len(seq) > len(best):
            best = seq
            if len(best) == 4:
                break
    return best if len(best) >= 2 else []


def _parse_options(body: str, *, subject: str = "english") -> tuple[str, list[dict]]:
    normalized = _normalize_option_markers(body)
    matches = list(OPTION_RE.finditer(normalized))
    # 1. Prefer the rightmost contiguous A -> B -> C -> D block so geometry/chemistry mentions
    # like 'điểm A.' or 'chất A.' inside the question stem are not misread as choices.
    chosen = []
    for start in range(len(matches) - 4, -1, -1):
        window = matches[start : start + 4]
        if [m.group(1) for m in window] == ["A", "B", "C", "D"]:
            chosen = window
            break
    # 2. Resilient fallback: if OCR mangled one marker (e.g. 'B.' -> '(Đào'), preserve A, C, D instead of dropping all 4!
    if not chosen:
        chosen = _find_best_partial_options(matches)
    if len(chosen) < 2:
        clean_stem = normalize_math_ocr_text(body.strip(), subject)
        return clean_stem, [{"id": c, "text": f"[Kiểm tra phương án {c}]"} for c in "ABCD"]

    raw_stem = normalized[: chosen[0].start()].strip()
    stem = normalize_math_ocr_text(raw_stem, subject)
    by_letter: dict[str, str] = {}
    for i, m in enumerate(chosen):
        end = chosen[i + 1].start() if i + 1 < len(chosen) else len(normalized)
        raw_opt = normalized[m.end() : end].strip()
        if i == len(chosen) - 1:
            raw_opt = _clean_trailing_option_noise(raw_opt)
        else:
            raw_opt = re.sub(r"\s+", " ", raw_opt).strip()
        by_letter[m.group(1)] = raw_opt

    # If B. was dropped between A. and C., try splitting trailing mangled B fragment off A so A stays clean.
    if "A" in by_letter and "B" not in by_letter and "C" in by_letter:
        split_match = re.search(r"([.)])\s+(\([^)]+\)[.,]?)$", by_letter["A"])
        if split_match:
            by_letter["A"] = by_letter["A"][: split_match.start() + 1].strip()
            mangled_b = normalize_math_ocr_text(split_match.group(2).strip(), subject)
            by_letter["B"] = f"[Kiểm tra phương án B: {mangled_b}]"

    options = []
    for letter in "ABCD":
        val = by_letter.get(letter, "").strip()
        if val and not val.startswith("[Kiểm tra"):
            val = normalize_math_ocr_text(val, subject)
        options.append({"id": letter, "text": val or f"[Kiểm tra phương án {letter}]"})
    return stem, options


def _infer_asset_kind(stem: str) -> str:
    low = (stem or "").lower()
    if any(k in low for k in ("đồ thị", "biểu đồ")):
        return "graph"
    if any(k in low for k in ("bảng biến thiên", "bảng số liệu", "như bảng")):
        return "table"
    if "mạch điện" in low:
        return "circuit"
    if any(k in low for k in ("công thức cấu tạo", "cấu trúc")):
        return "structure"
    return "figure"


def _find_missing_numbers(ordered_nums: list[int]) -> list[int]:
    if not ordered_nums:
        return []
    present = set(ordered_nums)
    max_num = ordered_nums[-1]
    if max_num <= 1 or max_num > 200:
        return []
    return [n for n in range(1, max_num + 1) if n not in present]


def _strip_vertical_rules(text: str) -> str:
    """Drop OCR '|' artifacts from scanned borders/column rules while keeping |x| absolute values."""
    text = PIPE_BEFORE_QUESTION_RE.sub("\n", text)
    text = VERTICAL_RULE_LINE_START_RE.sub("", text)
    return re.sub(r"[ \t]{2,}", " ", VERTICAL_RULE_INLINE_RE.sub(" ", text))


def _find_question_matches(full_text: str) -> list[re.Match]:
    """Find question markers at line starts and monotonic inline boundaries after OCR line merges."""
    line_matches = list(QUESTION_LINE_RE.finditer(full_text))
    inline_matches = list(QUESTION_INLINE_RE.finditer(full_text))
    if not inline_matches:
        return line_matches

    by_span = {(m.start(), m.end()): m for m in line_matches}
    combined = sorted(
        [(m.start(), 0, m) for m in line_matches]
        + [(m.start(), 1, m) for m in inline_matches if (m.start(), m.end()) not in by_span],
        key=lambda item: (item[0], item[1]),
    )

    accepted: list[re.Match] = []
    seen_nums: set[int] = set()
    last_num = 0
    for _pos, kind, match in combined:
        num = int(match.group(1))
        if not (1 <= num <= 200) or num in seen_nums:
            continue
        if kind == 1:
            # Accept an inline marker only when it advances monotonically after a prior question.
            if last_num == 0 or not (last_num < num <= last_num + 5):
                continue
        if accepted and match.start() < accepted[-1].end():
            continue
        accepted.append(match)
        seen_nums.add(num)
        if num > last_num:
            last_num = num
    return accepted


def _ocr_suspect_reasons(stem: str, options: list[dict]) -> list[str]:
    """Explain why an extracted question likely contains OCR or Vision recognition errors."""
    reasons: list[str] = []
    missing = [o["id"] for o in options if str(o.get("text") or "").startswith("[Kiểm tra")]
    if missing:
        reasons.append(f"không tách trọn vẹn phương án {', '.join(missing)}")
    valid_opt_texts = [
        str(o.get("text") or "").strip()
        for o in options
        if str(o.get("text") or "").strip() and not str(o.get("text") or "").startswith("[Kiểm tra")
    ]
    if len(valid_opt_texts) >= 2 and len(set(valid_opt_texts)) < len(valid_opt_texts):
        reasons.append("có phương án A–D bị trùng nội dung")
    full_texts = [stem, *(str(o.get("text") or "") for o in options)]
    if any(t.count(r"\(") != t.count(r"\)") or t.count(r"\[") != t.count(r"\]") for t in full_texts):
        reasons.append("công thức LaTeX thiếu dấu đóng/mở \\(…\\)")
    plain_stem = re.sub(r"\\\(.*?\\\)|\\\[.*?\\\]", " ", stem)
    if len(OPTION_MARKER_IN_STEM_RE.findall(plain_stem)) >= 2:
        reasons.append("phương án A–D bị lẫn vào đề bài")
    combined = " ".join([plain_stem, *(str(o.get("text") or "") for o in options)])
    if OCR_NOISE_RE.search(combined):
        reasons.append("ký tự nhiễu hoặc công thức bị OCR đọc sai")
    if len(OCR_GIBBERISH_TOKEN_RE.findall(combined)) >= 2:
        reasons.append("cụm ký tự vô nghĩa (OCR có thể đọc nhầm hình vẽ/đồ thị hoặc công thức)")
    return reasons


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
    embedded_question_images: dict[int, list[dict]] | None = None,
    extractor: str = "tesseract_ocr",
    vision_api_calls: int = 0,
    vision_ai_configured: bool | None = None,
    fallback_reason: str = "",
) -> dict:
    """Parse OCR/PDF/DOCX text from exam pages and answer pages into a preview-ready exam package."""
    resolved_subject = normalize_subject_key(subject)
    subject_meta = SUBJECT_INFO[resolved_subject]
    warnings: list[str] = []
    cleaned_pages = [
        {
            "page": p.get("page", idx + 1),
            "text": _strip_vertical_rules(_strip_exam_footers(p.get("text") or "")),
            "image": p.get("image"),
            "lines": p.get("lines") or [],
        }
        for idx, p in enumerate(exam_pages)
    ]
    page_by_num = {p["page"]: p for p in cleaned_pages}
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

    q_matches = _find_question_matches(full_text)
    by_number: dict[int, dict] = {}
    invalid_options: list[int] = []
    ocr_suspects: list[dict] = []
    missing_answers: list[int] = []
    page_to_qnums: dict[int, list[int]] = {}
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
        stem, options = _parse_options(body, subject=resolved_subject)
        if any(o["text"].startswith("[Kiểm tra") for o in options):
            invalid_options.append(num)
        if extractor in {"tesseract_ocr", "pix2text_ocr", "local_onnx_ocr"}:
            reasons = _ocr_suspect_reasons(stem, options)
            if reasons:
                ocr_suspects.append({"number": num, "reasons": reasons})
        if not stem:
            stem = f"Câu {num}" if resolved_subject != "english" else f"Question {num}"
        src_pages = [pg for s, e, pg in offsets if s < end and e > match.start()] or [1]
        page_to_qnums.setdefault(src_pages[0], []).append(num)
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

    # Attach ONLY clean embedded DOCX images. Never crop raw photographed exam pages
    # (raw exam crops can expose student pencil circles, scratched notes, or adjacent answers).
    assets: list[dict] = []
    questions_needing_figures: list[int] = []
    embedded_map = embedded_question_images or {}
    for num in ordered_nums:
        q = by_number[num]
        explicit_figure = bool(FIGURE_CUE_RE.search(q["stem"]))
        docx_imgs = embedded_map.get(num) or []
        if docx_imgs:
            q_asset_ids: list[str] = []
            for img_idx, item in enumerate(docx_imgs):
                asset_id = f"fig_q{num}" if img_idx == 0 else f"fig_q{num}_{img_idx + 1}"
                assets.append({
                    "id": asset_id,
                    "kind": _infer_asset_kind(q["stem"]),
                    "mime": item["mime"],
                    "data_base64": item["data_base64"],
                    "width": item["width"],
                    "height": item["height"],
                    "alt": f"Hình minh họa Câu {num}",
                    "caption": f"Hình nhúng từ DOCX — Câu {num}",
                })
                q_asset_ids.append(asset_id)
            q["asset_ids"] = q_asset_ids
            continue
        if explicit_figure:
            questions_needing_figures.append(num)

    missing_numbers = _find_missing_numbers(ordered_nums)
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
    if missing_numbers:
        preview_gaps = missing_numbers[:10]
        warnings.append(
            f"Thiếu {len(missing_numbers)} số câu ({preview_gaps}) so với Câu {ordered_nums[-1]}; hệ thống giữ nguyên số thứ tự câu gốc để tránh lệch câu."
        )
    if questions_needing_figures:
        warnings.append(
            f"Các câu {questions_needing_figures[:10]} có nhắc tới hình vẽ/đồ thị/bảng biến thiên; hệ thống không cắt ảnh chụp trang đề gốc để tránh lộ nét khoanh đáp án — hãy bật Gemini Vision AI để vẽ lại SVG sạch hoặc tải ảnh minh họa riêng ở từng câu."
        )
    if missing_answers:
        warnings.append(f"Thiếu đáp án tự động ở {len(missing_answers)} câu ({missing_answers[:10]}); đang đặt tạm A để bạn chỉnh nhanh trước khi xuất bản.")
    if invalid_options:
        warnings.append(f"Có {len(invalid_options)} câu tách phương án A–D chưa trọn vẹn ({invalid_options[:10]}); nên kiểm tra lại trong bản xem trước.")
    if ocr_suspects:
        suspect_nums = [item["number"] for item in ocr_suspects]
        warnings.append(
            f"Nghi lỗi nhận dạng OCR ở {len(suspect_nums)} câu ({suspect_nums[:10]}): "
            "chữ, công thức toán học hoặc hình vẽ bị OCR đọc sai từ ảnh (không phải lỗi trình bày giao diện). "
            "Hãy đối chiếu đề gốc để sửa tay, tải file .docx/PDF có sẵn chữ, hoặc bật Gemini Vision AI."
        )

    clean_title = (title or "").strip() or f"Đề thi {subject_meta['label']} — Mã đề {detected_code}"
    slug = re.sub(r"[^a-z0-9]+", "-", f"{source_id}-{resolved_subject}-{detected_code}".lower()).strip("-")[:96] or "exam-import"
    sha = original_sha256 if re.fullmatch(r"[a-f0-9]{64}", original_sha256 or "") else hashlib.sha256(full_text.encode()).hexdigest()
    content_format = "rich_v1" if resolved_subject in RICH_MATH_SUBJECTS else "plain"
    schema_version = "0.2.0" if (assets or content_format == "rich_v1") else "0.1.0"

    package = {
        "schema_version": schema_version,
        "exam": {
            "id": slug,
            "version": 1,
            "title": clean_title,
            "subject": resolved_subject,
            "category": subject_meta["default_category"],
            "content_format": content_format,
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
            "notes": "Tự động phân tích từ tài liệu/URL; quản trị viên xem trước trước khi xuất bản.",
        },
    }
    if assets:
        package["assets"] = assets
    return {
        "package": package,
        "summary": {
            "subject": resolved_subject,
            "content_format": content_format,
            "question_count": q_count,
            "answered_count": q_count - len(missing_answers),
            "missing_answers": missing_answers,
            "missing_numbers": missing_numbers,
            "invalid_options": invalid_options,
            "ocr_suspect_questions": ocr_suspects,
            "figures_count": len(assets),
            "questions_needing_figures": questions_needing_figures,
            "passages_count": len(passages),
            "duration_seconds": duration_seconds,
            "exam_code": detected_code,
            "extractor": extractor,
            "vision_ai_configured": bool(is_gemini_configured() if vision_ai_configured is None else vision_ai_configured),
            "fallback_reason": fallback_reason,
            "vision_models_used": [],
            "failed_vision_pages": [],
            "reread_questions": [],
            "vision_api_calls": int(vision_api_calls),
        },
        "warnings": warnings,
    }


def build_exam_package_from_structured(
    structured: dict,
    page_images: list[Image.Image],
    answers: dict[int, str],
    *,
    title: str = "",
    subject: str = "math",
    exam_code: str = "",
    source_id: str = "admin-image-upload",
    source_url: str = "https://testtap.io.vn/admin/crawl",
    original_sha256: str = "",
    duration_seconds: int | None = None,
    reference_answers: dict[str, str] | None = None,
    vision_api_calls: int = 1,
    extra_warnings: list[str] | None = None,
    reread_questions: list[int] | None = None,
    failed_vision_pages: list[int] | None = None,
) -> dict:
    """Assemble a schema 0.2.0 exam package from structured Gemini Vision output and clean reconstructed vector SVGs."""
    resolved_subject = normalize_subject_key(subject)
    subject_meta = SUBJECT_INFO[resolved_subject]
    warnings: list[str] = list(extra_warnings or [])

    detected_code = (exam_code or "").strip() or str(structured.get("exam_code") or "").strip() or "AUTO"

    passages: list[dict] = []
    q_to_passage: dict[int, str] = {}
    if resolved_subject == "english":
        for idx, p in enumerate(structured.get("passages") or [], 1):
            pid = f"p{idx}"
            passages.append({"id": pid, "text": p["text"], "source_pages": [p.get("page", 1)]})
            for qnum in range(p["start_question"], p["end_question"] + 1):
                q_to_passage[qnum] = pid

    ref_map = reference_answers or {}
    questions: list[dict] = []
    assets: list[dict] = []
    ordered_nums: list[int] = []
    missing_answers: list[int] = []
    invalid_options: list[int] = []
    ocr_suspects: list[dict] = []
    questions_needing_figures: list[int] = []

    for item in structured.get("questions") or []:
        num = int(item["number"])
        ordered_nums.append(num)
        page_num = int(item.get("page") or 1)
        stem = str(item.get("stem") or "").strip() or f"Câu {num}"
        options = item.get("options") or [{"id": c, "text": f"[Kiểm tra phương án {c}]"} for c in "ABCD"]
        if any(str(o.get("text") or "").startswith("[Kiểm tra") for o in options):
            invalid_options.append(num)
        reasons = _ocr_suspect_reasons(stem, options)
        if reasons:
            ocr_suspects.append({"number": num, "reasons": reasons})
        ans = answers.get(num)
        if ans is None and str(num) in ref_map:
            ans = ref_map[str(num)]
            warnings.append(f"Câu {num}: dùng đáp án tham khảo ({ans}) do chưa đọc được từ bảng đáp án.")
        if ans is None:
            missing_answers.append(num)
            ans = "A"

        q_obj: dict = {
            "id": f"q{num}",
            "type": "single_choice",
            "stem": stem,
            "passage_id": q_to_passage.get(num),
            "source_pages": [page_num],
            "answer_pages": [1],
            "options": options,
            "answer": ans,
            "explanation": {
                "status": "approved",
                "why_correct": f"Đáp án chính thức: {ans}.",
                "alternatives": {},
                "evidence": f"Trích xuất bằng Gemini Vision từ trang {page_num} và đối chiếu bảng đáp án.",
            },
        }

        explicit_figure = bool(item.get("has_figure")) or bool(FIGURE_CUE_RE.search(stem))
        figure_svg = item.get("figure_svg")
        if figure_svg:
            asset_id = f"fig_q{num}"
            assets.append({
                "id": asset_id,
                "kind": item.get("figure_kind") or _infer_asset_kind(stem),
                "mime": "image/svg+xml",
                "svg": figure_svg,
                "width": int(item.get("figure_width") or 420),
                "height": int(item.get("figure_height") or 260),
                "alt": f"Hình minh họa Câu {num}",
                "caption": f"Hình minh họa vector vẽ lại — Câu {num}",
            })
            q_obj["asset_ids"] = [asset_id]
        elif explicit_figure:
            questions_needing_figures.append(num)

        questions.append(q_obj)

    if not questions:
        raise ValueError("Không trích xuất được câu hỏi nào từ ảnh/tài liệu.")

    missing_numbers = _find_missing_numbers(ordered_nums)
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
            f"Môn {subject_meta['label']}: đã trích xuất công thức LaTeX bằng Gemini Vision — hãy rà soát nhanh trước khi xuất bản."
        )
    if missing_numbers:
        warnings.append(
            f"Thiếu {len(missing_numbers)} số câu ({missing_numbers[:10]}) so với Câu {ordered_nums[-1]}; hệ thống giữ nguyên số thứ tự câu gốc để tránh lệch câu."
        )
    if questions_needing_figures:
        warnings.append(
            f"Các câu {questions_needing_figures[:10]} có nhắc tới hình vẽ/đồ thị nhưng chưa vẽ lại được SVG sạch (không cắt ảnh chụp đề gốc để tránh lộ nét khoanh); hãy tải ảnh minh họa riêng ở từng câu."
        )
    if missing_answers:
        warnings.append(f"Thiếu đáp án tự động ở {len(missing_answers)} câu ({missing_answers[:10]}); đang đặt tạm A để bạn chỉnh nhanh trước khi xuất bản.")
    if invalid_options:
        warnings.append(f"Có {len(invalid_options)} câu tách phương án A–D chưa trọn vẹn ({invalid_options[:10]}); nên kiểm tra lại trong bản xem trước.")
    if ocr_suspects:
        suspect_nums = [item["number"] for item in ocr_suspects]
        warnings.append(
            f"Cần rà soát lại {len(suspect_nums)} câu ({suspect_nums[:10]}) có dấu hiệu lỗi ký tự/công thức hoặc thiếu phương án."
        )

    clean_title = (title or "").strip() or f"Đề thi {subject_meta['label']} — Mã đề {detected_code}"
    slug = re.sub(r"[^a-z0-9]+", "-", f"{source_id}-{resolved_subject}-{detected_code}".lower()).strip("-")[:96] or "exam-import"
    sha = original_sha256 if re.fullmatch(r"[a-f0-9]{64}", original_sha256 or "") else hashlib.sha256(
        "\n".join(q["stem"] for q in questions).encode()
    ).hexdigest()
    content_format = "rich_v1" if resolved_subject in RICH_MATH_SUBJECTS else "plain"
    schema_version = "0.2.0" if (assets or content_format == "rich_v1") else "0.1.0"

    package = {
        "schema_version": schema_version,
        "exam": {
            "id": slug,
            "version": 1,
            "title": clean_title,
            "subject": resolved_subject,
            "category": subject_meta["default_category"],
            "content_format": content_format,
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
            "notes": "Tự động phân tích bằng Gemini Vision; quản trị viên xem trước trước khi xuất bản.",
        },
    }
    if assets:
        package["assets"] = assets
    return {
        "package": package,
        "summary": {
            "subject": resolved_subject,
            "content_format": content_format,
            "question_count": q_count,
            "answered_count": q_count - len(missing_answers),
            "missing_answers": missing_answers,
            "missing_numbers": missing_numbers,
            "invalid_options": invalid_options,
            "ocr_suspect_questions": ocr_suspects,
            "figures_count": len(assets),
            "questions_needing_figures": questions_needing_figures,
            "passages_count": len(passages),
            "duration_seconds": duration_seconds,
            "exam_code": detected_code,
            "extractor": "gemini_vision",
            "vision_ai_configured": True,
            "fallback_reason": "",
            "vision_model": str(structured.get("model") or ""),
            "vision_models_used": list(structured.get("models_used") or ([str(structured.get("model"))] if structured.get("model") else [])),
            "failed_vision_pages": list(failed_vision_pages or []),
            "reread_questions": list(reread_questions or []),
            "vision_api_calls": int(vision_api_calls),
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


def _close_page_images(pages: list[dict]) -> None:
    for page in pages:
        img = page.pop("image", None)
        if img is not None:
            try:
                img.close()
            except Exception:
                pass


def _extract_pages_from_bytes(
    blobs: list[bytes],
    *,
    is_answer: bool = False,
    keep_images: bool = False,
    subject: str = "math",
    line_recognizer: Callable[[Image.Image], str] | None = None,
    math_recognizer: Callable[[Image.Image], str] | None = None,
    on_progress: ProgressCallback | None = None,
    progress_start: int = 0,
    progress_end: int = 100,
    label: str = "trang đề",
) -> list[dict]:
    """Extract text pages (and optional layout boxes + source images for figure cropping) from image/PDF payloads."""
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
    use_rich_pix2text = (not is_answer) and (line_recognizer is None) and is_rich_ocr_available()
    pending_rich_slots: list[tuple[int, Image.Image]] = []
    with tempfile.TemporaryDirectory(prefix="testtap-analyze-") as tmpdir:
        tmp = Path(tmpdir)
        try:
            for idx, data in enumerate(blobs):
                pct = progress_start + int((idx / max(1, total_blobs)) * (progress_end - progress_start))
                if not use_rich_pix2text:
                    _notify(on_progress, f"Đang nhận dạng OCR {label} {idx + 1}/{total_blobs}…", pct)
                kind = signature(data)
                path = tmp / f"doc-{idx}.{kind}"
                path.write_bytes(data)
                if kind == "pdf":
                    reader = PdfReader(io.BytesIO(data))
                    if not reader.is_encrypted and len(reader.pages) <= MAX_PAGES:
                        pdf_texts = [(p.extract_text() or "").strip() for p in reader.pages]
                        if any(len(t) >= 20 for t in pdf_texts):
                            rendered_imgs: list[Image.Image | None] = [None] * len(pdf_texts)
                            if keep_images and any(FIGURE_CUE_RE.search(t) for t in pdf_texts):
                                try:
                                    for page_idx, (r_img, _err) in enumerate(images(path)):
                                        if page_idx < len(rendered_imgs):
                                            rendered_imgs[page_idx] = r_img
                                        elif r_img is not None:
                                            r_img.close()
                                except Exception:
                                    pass
                            for page_idx, txt in enumerate(pdf_texts):
                                entry = {"page": len(pages) + 1, "text": txt, "used_ocr": False}
                                if rendered_imgs[page_idx] is not None:
                                    entry["image"] = rendered_imgs[page_idx]
                                pages.append(entry)
                            continue
                if use_rich_pix2text:
                    for img, err in images(path):
                        if len(pages) >= MAX_PAGES:
                            if img is not None:
                                img.close()
                            raise ValueError(f"Tổng số trang vượt giới hạn {MAX_PAGES} trang.")
                        if img is None:
                            raise ValueError(err or "Không đọc được ảnh/trang PDF.")
                        slot_idx = len(pages)
                        entry = {"page": slot_idx + 1, "text": "", "lines": [], "used_ocr": True, "ocr_engine": "pix2text_ocr"}
                        if keep_images:
                            entry["image"] = img.copy()
                        pages.append(entry)
                        pending_rich_slots.append((slot_idx, img))
                    continue
                if not is_answer and line_recognizer is not None:
                    for img, err in images(path):
                        if len(pages) >= MAX_PAGES:
                            if img is not None:
                                img.close()
                            raise ValueError(f"Tổng số trang vượt giới hạn {MAX_PAGES} trang.")
                        if img is None:
                            raise ValueError(err or "Không đọc được ảnh/trang PDF.")
                        try:
                            onnx_res = recognize_page_with_optional_onnx(
                                img,
                                subject=subject,
                                line_recognizer=line_recognizer,
                                math_recognizer=math_recognizer,
                            )
                            txt, page_lines = (onnx_res[0], onnx_res[1]) if onnx_res is not None else ("", [])
                            entry = {"page": len(pages) + 1, "text": txt, "lines": page_lines, "used_ocr": True, "ocr_engine": "local_onnx"}
                            if keep_images:
                                entry["image"] = img.copy()
                            pages.append(entry)
                        finally:
                            img.close()
                    continue
                if tesseract_exe is None:
                    tesseract_exe = engine()
                for img, err in images(path):
                    if len(pages) >= MAX_PAGES:
                        if img is not None:
                            img.close()
                        raise ValueError(f"Tổng số trang vượt giới hạn {MAX_PAGES} trang.")
                    if img is None:
                        raise ValueError(err or "Không đọc được ảnh/trang PDF.")
                    page_lines: list[dict] = []
                    if is_answer:
                        try:
                            txt = _ocr_answer_image(img, tesseract_exe)
                        finally:
                            img.close()
                        pages.append({"page": len(pages) + 1, "text": txt, "used_ocr": True})
                    else:
                        try:
                            txt, page_lines = recognize_with_layout(img, tesseract_exe, psm=3, mask_figures=True)
                            entry = {"page": len(pages) + 1, "text": txt, "lines": page_lines, "used_ocr": True}
                            if keep_images:
                                entry["image"] = img.copy()
                            pages.append(entry)
                        finally:
                            img.close()

            if pending_rich_slots:
                rich_imgs = [img for _, img in pending_rich_slots]
                try:
                    rich_texts = recognize_pages_with_pix2text(
                        rich_imgs,
                        subject=subject,
                        on_progress=on_progress,
                        progress_start=progress_start,
                        progress_end=progress_end,
                    )
                    for (slot_idx, _img), txt in zip(pending_rich_slots, rich_texts):
                        pages[slot_idx]["text"] = txt
                except Exception:
                    # Graceful fallback to Layout-First Tesseract if Pix2Text subprocess fails.
                    if tesseract_exe is None:
                        tesseract_exe = engine()
                    for idx_slot, (slot_idx, img) in enumerate(pending_rich_slots):
                        pct = progress_start + int((idx_slot / max(1, len(pending_rich_slots))) * (progress_end - progress_start))
                        _notify(on_progress, f"Pix2Text lỗi, chuyển sang Tesseract {label} {idx_slot + 1}/{len(pending_rich_slots)}…", pct)
                        txt, page_lines = recognize_with_layout(img, tesseract_exe, psm=3, mask_figures=True)
                        pages[slot_idx]["text"] = txt
                        pages[slot_idx]["lines"] = page_lines
                        pages[slot_idx].pop("ocr_engine", None)
        finally:
            for _, img in pending_rich_slots:
                try:
                    img.close()
                except Exception:
                    pass
    return pages


def _is_clean_text_pdf_group(blobs: list[bytes]) -> bool:
    """Return True if all blobs are unencrypted PDFs with clean embedded text and no broken math fonts."""
    if not blobs:
        return False
    for data in blobs:
        if not data or not data.startswith(b"%PDF-"):
            return False
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted or len(reader.pages) > MAX_PAGES:
                return False
            texts = [(p.extract_text() or "").strip() for p in reader.pages]
        except Exception:
            return False
        if not any(len(t) >= 20 for t in texts):
            return False
        if any(BROKEN_MATH_FONT_RE.search(t) for t in texts):
            return False
    return True


def _render_blobs_to_images(blobs: list[bytes], *, max_pages: int = MAX_PAGES) -> list[Image.Image]:
    """Render image/PDF blobs into PIL Image objects (caller MUST close all returned images)."""
    if len(blobs) > MAX_FILES:
        raise ValueError(f"Tối đa {MAX_FILES} file mỗi nhóm.")
    total = sum(len(b) for b in blobs)
    if any(not b or len(b) > MAX_BYTES for b in blobs) or total > MAX_TOTAL:
        raise ValueError("Mỗi file tối đa 10 MiB và tổng tối đa 50 MiB.")
    rendered: list[Image.Image] = []
    try:
        with tempfile.TemporaryDirectory(prefix="testtap-vision-") as tmpdir:
            tmp = Path(tmpdir)
            for idx, data in enumerate(blobs):
                kind = signature(data)
                path = tmp / f"vision-{idx}.{kind}"
                path.write_bytes(data)
                for img, err in images(path):
                    if len(rendered) >= max_pages:
                        if img is not None:
                            img.close()
                        raise ValueError(f"Tổng số trang vượt giới hạn {max_pages} trang.")
                    if img is None:
                        raise ValueError(err or "Không đọc được ảnh/trang PDF.")
                    rendered.append(img)
    except Exception:
        for img in rendered:
            try:
                img.close()
            except Exception:
                pass
        raise
    return rendered


def _parse_answer_blobs(
    answer_blobs: list[bytes],
    *,
    detected_code: str = "",
    use_gemini: bool = False,
    on_progress: ProgressCallback | None = None,
    progress_start: int = 75,
    progress_end: int = 92,
) -> tuple[list[dict], dict[int, str] | None, list[str], int]:
    """Parse DOCX / XLSX / clean-PDF / image answer blobs, spending 0 RPD wherever local parsing suffices."""
    if not answer_blobs:
        return [], None, [], 0

    docx_ans = [b for b in answer_blobs if is_docx_bytes(b)]
    xlsx_ans = [b for b in answer_blobs if b.startswith(b"PK\x03\x04") and not is_docx_bytes(b)]
    media_ans = [b for b in answer_blobs if not b.startswith(b"PK\x03\x04")]

    answer_pages: list[dict] = []
    pre_parsed: dict[int, str] = {}
    extra_warnings: list[str] = []
    vision_calls = 0

    for blob in docx_ans:
        parsed_docx = parse_docx_bytes(blob)
        if parsed_docx.get("text"):
            answer_pages.append({"page": len(answer_pages) + 1, "text": parsed_docx["text"], "used_ocr": False})

    if xlsx_ans:
        if not detected_code:
            extra_warnings.append("File đáp án XLSX cần nhập Mã đề để ghép đúng cột đáp án.")
        else:
            for blob in xlsx_ans:
                rows, issues = parse_xlsx_answers(blob, detected_code)
                for q_num, (ans, _sheet) in rows.items():
                    pre_parsed[q_num] = ans
                if issues:
                    extra_warnings.append(f"XLSX đáp án ({detected_code}): {', '.join(issues)}")

    if media_ans:
        if use_gemini and not _is_clean_text_pdf_group(media_ans):
            ans_imgs: list[Image.Image] = []
            try:
                _notify(on_progress, "Đang đọc bảng đáp án bằng Gemini Vision…", progress_start)
                ans_imgs = _render_blobs_to_images(media_ans, max_pages=4)
                gem_ans, _gem_code, calls = extract_answers_with_gemini(ans_imgs, exam_code=detected_code)
                vision_calls += calls
                if gem_ans:
                    pre_parsed.update(gem_ans)
                else:
                    answer_pages.extend(
                        _extract_pages_from_bytes(
                            media_ans,
                            is_answer=True,
                            on_progress=on_progress,
                            progress_start=progress_start,
                            progress_end=progress_end,
                            label="bảng đáp án",
                        )
                    )
            except GeminiQuotaError:
                extra_warnings.append("Gemini API chạm hạn mức (HTTP 429) khi đọc bảng đáp án; đã chuyển sang OCR nội bộ.")
                answer_pages.extend(
                    _extract_pages_from_bytes(
                        media_ans,
                        is_answer=True,
                        on_progress=on_progress,
                        progress_start=progress_start,
                        progress_end=progress_end,
                        label="bảng đáp án",
                    )
                )
            except GeminiVisionError as err:
                extra_warnings.append(f"Gemini Vision không đọc được bảng đáp án ({err}); đã chuyển sang OCR nội bộ.")
                answer_pages.extend(
                    _extract_pages_from_bytes(
                        media_ans,
                        is_answer=True,
                        on_progress=on_progress,
                        progress_start=progress_start,
                        progress_end=progress_end,
                        label="bảng đáp án",
                    )
                )
            finally:
                for img in ans_imgs:
                    try:
                        img.close()
                    except Exception:
                        pass
        else:
            answer_pages.extend(
                _extract_pages_from_bytes(
                    media_ans,
                    is_answer=True,
                    on_progress=on_progress,
                    progress_start=progress_start,
                    progress_end=progress_end,
                    label="bảng đáp án",
                )
            )

    return answer_pages, (pre_parsed or None), extra_warnings, vision_calls


def _analyze_blobs_layered(
    exam_blobs: list[bytes],
    answer_blobs: list[bytes],
    *,
    title: str = "",
    subject: str = "english",
    exam_code: str = "",
    source_id: str = "admin-image-upload",
    source_url: str = "https://testtap.io.vn/admin/crawl",
    original_sha256: str = "",
    duration_seconds: int | None = None,
    reference_answers: dict[str, str] | None = None,
    offline_mode: bool = False,
    on_progress: ProgressCallback | None = None,
    exam_progress_start: int = 15,
    exam_progress_end: int = 75,
    ans_progress_start: int = 75,
    ans_progress_end: int = 92,
) -> dict:
    """Layered exam import pipeline:
    Layer 1a: Direct DOCX (OMML -> LaTeX + embedded images, 0 RPD).
    Layer 1b: Clean non-STEM text PDF (pypdf direct, 0 RPD).
    Layer 2:  Optional batched Gemini Vision (1-2 RPD/exam) for photographed / 2D-math / scanned exams.
    Layer 3:  Local pypdf / Tesseract fallback (0 RPD; automatic fallback on 429 with zero retries).
    """
    resolved_subject = normalize_subject_key(subject)
    extra_warnings: list[str] = []

    # Layer 1a: DOCX direct parser (0 RPD even when GEMINI_API_KEY is configured).
    if any(is_docx_bytes(b) for b in exam_blobs):
        _notify(on_progress, "Đang đọc trực tiếp file Word (.docx) — 0 RPD…", exam_progress_start)
        exam_pages: list[dict] = []
        embedded_images: dict[int, list[dict]] = {}
        try:
            for blob in exam_blobs:
                if is_docx_bytes(blob):
                    parsed = parse_docx_bytes(blob)
                    exam_pages.append({"page": len(exam_pages) + 1, "text": parsed["text"], "used_ocr": False})
                    for q_num, imgs in (parsed.get("question_images") or {}).items():
                        embedded_images.setdefault(q_num, []).extend(imgs)
                    extra_warnings.extend(parsed.get("warnings") or [])
                else:
                    exam_pages.extend(
                        _extract_pages_from_bytes([blob], is_answer=False, keep_images=False)
                    )
            detected_code = exam_code.strip()
            if not detected_code:
                found = CODE.findall("\n".join(p.get("text") or "" for p in exam_pages))
                detected_code = found[0] if found else ""
            answer_pages, pre_parsed, ans_warns, _ = _parse_answer_blobs(
                answer_blobs,
                detected_code=detected_code,
                use_gemini=False,
                on_progress=on_progress,
                progress_start=ans_progress_start,
                progress_end=ans_progress_end,
            )
            extra_warnings.extend(ans_warns)
            if not answer_pages and not pre_parsed:
                split_exam, split_ans = split_bundled_pages(exam_pages)
                if split_exam and split_ans:
                    exam_pages, answer_pages = split_exam, split_ans
            _notify(on_progress, "Đang dựng câu hỏi, công thức và hình nhúng từ DOCX…", 95)
            result = build_exam_package(
                exam_pages,
                answer_pages,
                title=title,
                subject=resolved_subject,
                exam_code=exam_code,
                source_id=source_id,
                source_url=source_url,
                original_sha256=original_sha256,
                duration_seconds=duration_seconds,
                reference_answers=reference_answers,
                pre_parsed_answers=pre_parsed,
                embedded_question_images=embedded_images,
                extractor="docx_direct",
                vision_api_calls=0,
            )
            if extra_warnings:
                result["warnings"] = extra_warnings + result["warnings"]
            return result
        finally:
            _close_page_images(exam_pages)

    clean_text_pdf = _is_clean_text_pdf_group(exam_blobs)
    gemini_configured = is_gemini_configured()
    use_gemini_layer = (
        not offline_mode
        and gemini_configured
        and not (clean_text_pdf and resolved_subject not in RICH_MATH_SUBJECTS)
    )
    fallback_reason = ""
    if offline_mode and not clean_text_pdf:
        fallback_reason = "Đang chạy chế độ Layout OCR cục bộ (0 API) theo lựa chọn quản trị viên."
    elif not gemini_configured and not clean_text_pdf:
        fallback_reason = "Chưa cấu hình GEMINI_API_KEY trên máy chủ."

    # Layer 2 & 2.5: Optional batched Gemini Vision (2-phase Text+LaTeX / SVG, model waterfall, per-page recovery).
    if use_gemini_layer:
        page_images: list[Image.Image] = []
        try:
            _notify(on_progress, "Đang chuẩn bị ảnh cho Gemini Vision…", exam_progress_start)
            page_images = _render_blobs_to_images(exam_blobs)
            structured = extract_exam_with_gemini(
                page_images,
                subject=resolved_subject,
                on_progress=on_progress,
                progress_start=exam_progress_start + 5,
                progress_end=exam_progress_end,
            )
            extra_warnings.extend(structured.get("notes") or [])
            total_vision_calls = int(structured.get("api_calls") or 1)

            # Partial page recovery: if individual pages failed in Gemini, fall back to local layout OCR ONLY for those pages.
            failed_page_nums: list[int] = []
            if structured.get("failed_pages"):
                existing_nums = {int(q["number"]) for q in (structured.get("questions") or [])}
                tesseract_exe: str | None = None
                for fp in structured["failed_pages"]:
                    pg_num = int(fp.get("page") or 0)
                    if not (1 <= pg_num <= len(page_images)):
                        continue
                    failed_page_nums.append(pg_num)
                    try:
                        if tesseract_exe is None:
                            tesseract_exe = engine()
                        fb_txt, _fb_lines = recognize_with_layout(page_images[pg_num - 1], tesseract_exe, psm=3, mask_figures=True)
                        fb_txt = _strip_vertical_rules(_strip_exam_footers(fb_txt))
                        fb_matches = _find_question_matches(fb_txt)
                        for m_idx, match in enumerate(fb_matches):
                            qnum = int(match.group(1))
                            if not (1 <= qnum <= 200) or qnum in existing_nums:
                                continue
                            end = fb_matches[m_idx + 1].start() if m_idx + 1 < len(fb_matches) else len(fb_txt)
                            body = fb_txt[match.end() : end].strip()
                            stem, opts = _parse_options(body, subject=resolved_subject)
                            structured["questions"].append({
                                "number": qnum,
                                "page": pg_num,
                                "stem": stem or f"Câu {qnum}",
                                "options": opts,
                                "has_figure": bool(FIGURE_CUE_RE.search(stem)),
                                "figure_kind": _infer_asset_kind(stem),
                                "figure_svg": None,
                                "figure_width": None,
                                "figure_height": None,
                            })
                            existing_nums.add(qnum)
                    except Exception:
                        continue
                structured["questions"].sort(key=lambda item: int(item["number"]))
                extra_warnings.append(
                    f"Trang {failed_page_nums} gặp lỗi trên Gemini Vision nên đã dùng OCR nội bộ riêng cho các trang này; các trang khác vẫn dùng Gemini Vision."
                )

            # Targeted Pass 2 re-read: only re-check questions flagged with clear recognition anomalies.
            reread_nums: list[int] = []
            suspect_targets: list[dict] = []
            for item in structured.get("questions") or []:
                s_reasons = _ocr_suspect_reasons(str(item.get("stem") or ""), item.get("options") or [])
                if s_reasons:
                    suspect_targets.append({
                        "number": int(item["number"]),
                        "page": int(item.get("page") or 1),
                        "reasons": s_reasons,
                    })
            if suspect_targets and page_images:
                _notify(on_progress, f"Đang kiểm định lại {len(suspect_targets)} câu nghi ngờ bằng ảnh nét…", exam_progress_end)
                repaired_map, rr_calls, rr_notes = reread_suspect_questions_with_gemini(
                    page_images,
                    suspect_targets,
                    subject=resolved_subject,
                )
                total_vision_calls += rr_calls
                extra_warnings.extend(rr_notes)
                if repaired_map:
                    for idx_q, item in enumerate(structured["questions"]):
                        num = int(item["number"])
                        candidate = repaired_map.get(num)
                        if candidate is None:
                            continue
                        old_score = len(_ocr_suspect_reasons(str(item.get("stem") or ""), item.get("options") or []))
                        new_score = len(_ocr_suspect_reasons(str(candidate.get("stem") or ""), candidate.get("options") or []))
                        if new_score < old_score:
                            # Keep any already-reconstructed SVG if present.
                            if item.get("figure_svg") and not candidate.get("figure_svg"):
                                candidate["figure_svg"] = item["figure_svg"]
                                candidate["figure_width"] = item.get("figure_width")
                                candidate["figure_height"] = item.get("figure_height")
                            structured["questions"][idx_q] = candidate
                            reread_nums.append(num)

            detected_code = exam_code.strip() or structured.get("exam_code") or ""
            answer_pages, pre_parsed, ans_warns, ans_calls = _parse_answer_blobs(
                answer_blobs,
                detected_code=detected_code,
                use_gemini=True,
                on_progress=on_progress,
                progress_start=ans_progress_start,
                progress_end=ans_progress_end,
            )
            extra_warnings.extend(ans_warns)
            answers: dict[int, str] = dict(pre_parsed or {})
            if answer_pages:
                parsed_text_ans, text_warns = parse_answer_text(
                    answer_pages,
                    exam_code=detected_code if detected_code and detected_code != "AUTO" else None,
                )
                for qn, ch in parsed_text_ans.items():
                    answers.setdefault(qn, ch)
                if not answers:
                    extra_warnings.extend(text_warns)
            _notify(on_progress, "Đang tách hình minh họa và hoàn thiện bản xem trước…", 95)
            return build_exam_package_from_structured(
                structured,
                page_images,
                answers,
                title=title,
                subject=resolved_subject,
                exam_code=detected_code,
                source_id=source_id,
                source_url=source_url,
                original_sha256=original_sha256,
                duration_seconds=duration_seconds,
                reference_answers=reference_answers,
                vision_api_calls=total_vision_calls + ans_calls,
                extra_warnings=extra_warnings,
                reread_questions=reread_nums,
                failed_vision_pages=failed_page_nums,
            )
        except GeminiQuotaError:
            fallback_reason = "Gemini API chạm giới hạn hạn mức (HTTP 429) trên tất cả model dự phòng."
            extra_warnings.append(
                "Gemini API chạm giới hạn hạn mức (HTTP 429); đã dừng gọi AI và chuyển sang bộ đọc nội bộ (0 RPD)."
            )
        except GeminiVisionError as err:
            fallback_reason = f"Gemini Vision lỗi: {err}"
            extra_warnings.append(f"Gemini Vision tạm thời không khả dụng ({err}); đã tự động chuyển sang bộ đọc nội bộ (0 RPD).")
        finally:
            for img in page_images:
                try:
                    img.close()
                except Exception:
                    pass

    # Layer 1b (clean text PDF) & Layer 3 (local layout-first pypdf / ONNX / Tesseract fallback) — 0 RPD.
    line_rec = None
    math_rec = None
    if offline_mode:
        try:
            from .local_import import _load_optional_local_recognizers

            line_rec, math_rec, onnx_notes = _load_optional_local_recognizers()
            extra_warnings.extend(onnx_notes)
        except Exception:
            pass
    exam_pages = _extract_pages_from_bytes(
        exam_blobs,
        is_answer=False,
        keep_images=False,
        subject=resolved_subject,
        line_recognizer=line_rec,
        math_recognizer=math_rec,
        on_progress=on_progress,
        progress_start=exam_progress_start,
        progress_end=exam_progress_end if answer_blobs else max(exam_progress_end, 90),
        label="trang đề",
    )
    try:
        detected_code = exam_code.strip()
        if not detected_code:
            found = CODE.findall("\n".join(p.get("text") or "" for p in exam_pages))
            detected_code = found[0] if found else ""
        answer_pages, pre_parsed, ans_warns, _ = _parse_answer_blobs(
            answer_blobs,
            detected_code=detected_code,
            use_gemini=False,
            on_progress=on_progress,
            progress_start=ans_progress_start,
            progress_end=ans_progress_end,
        )
        extra_warnings.extend(ans_warns)

        if not answer_pages and not pre_parsed:
            split_exam, split_ans = split_bundled_pages(exam_pages)
            if split_exam and split_ans:
                exam_pages, answer_pages = split_exam, split_ans

        _notify(on_progress, "Đang tách câu hỏi, hình minh họa và ghép đáp án…", 95)
        if any(p.get("ocr_engine") == "pix2text_ocr" for p in exam_pages):
            extractor_name = "pix2text_ocr"
            fallback_reason = ""
        elif any(p.get("ocr_engine") == "local_onnx" for p in exam_pages):
            extractor_name = "local_onnx_ocr"
        elif any(p.get("used_ocr") for p in exam_pages):
            extractor_name = "tesseract_ocr"
        else:
            extractor_name = "pdf_text_direct"
        if extractor_name == "pdf_text_direct":
            fallback_reason = ""
        result = build_exam_package(
            exam_pages,
            answer_pages,
            title=title,
            subject=resolved_subject,
            exam_code=exam_code,
            source_id=source_id,
            source_url=source_url,
            original_sha256=original_sha256,
            duration_seconds=duration_seconds,
            reference_answers=reference_answers,
            pre_parsed_answers=pre_parsed,
            extractor=extractor_name,
            vision_api_calls=0,
            vision_ai_configured=gemini_configured,
            fallback_reason=fallback_reason,
        )
        if extra_warnings:
            result["warnings"] = extra_warnings + result["warnings"]
        return result
    finally:
        _close_page_images(exam_pages)


def summarize_imported_draft_package(raw_package: dict) -> dict:
    """Validate a local-CLI generated exam JSON draft (without granting approval) for /admin/crawl Step 2 preview."""
    if not isinstance(raw_package, dict):
        raise ValueError("Bản nháp JSON phải là một đối tượng hợp lệ.")
    package = copy.deepcopy(raw_package)
    # Never allow an uploaded JSON draft to self-approve.
    package["review"] = {
        "status": "needs_review",
        "reviewer": None,
        "reviewed_content_sha256": None,
        "notes": str((package.get("review") or {}).get("notes") or "Nạp bản nháp JSON từ công cụ local; cần xem trước trước khi xuất bản."),
    }
    schema_path = Path(__file__).resolve().parents[1] / "contracts/schemas/exam-import.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(package)

    exam = package["exam"]
    resolved_subject = normalize_subject_key(exam.get("subject"))
    questions = package.get("questions") or []
    ordered_nums: list[int] = []
    invalid_options: list[int] = []
    ocr_suspects: list[dict] = []
    questions_needing_figures: list[int] = []
    for idx, q in enumerate(questions, 1):
        m = re.match(r"^q(\d+)$", str(q.get("id") or ""), re.I)
        num = int(m.group(1)) if m else idx
        ordered_nums.append(num)
        opts = q.get("options") or []
        if any(str(o.get("text") or "").startswith("[Kiểm tra") for o in opts):
            invalid_options.append(num)
        reasons = _ocr_suspect_reasons(str(q.get("stem") or ""), opts)
        if reasons:
            ocr_suspects.append({"number": num, "reasons": reasons})
        if FIGURE_CUE_RE.search(str(q.get("stem") or "")) and not (q.get("asset_ids") or []):
            questions_needing_figures.append(num)

    ordered_nums.sort()
    missing_numbers = _find_missing_numbers(ordered_nums)
    warnings: list[str] = []
    if missing_numbers:
        warnings.append(f"Thiếu {len(missing_numbers)} số câu ({missing_numbers[:10]}) so với Câu {ordered_nums[-1]}.")
    if ocr_suspects:
        suspect_nums = [item["number"] for item in ocr_suspects]
        warnings.append(f"Cần rà soát {len(suspect_nums)} câu ({suspect_nums[:10]}) có dấu hiệu nghi lỗi nhận dạng trong bản nháp local.")
    if questions_needing_figures:
        warnings.append(f"Các câu {questions_needing_figures[:10]} có nhắc hình vẽ/đồ thị nhưng chưa đính kèm hình minh họa.")

    return {
        "package": package,
        "summary": {
            "subject": resolved_subject,
            "content_format": exam.get("content_format") or "plain",
            "question_count": len(questions),
            "answered_count": sum(1 for q in questions if q.get("answer") in {"A", "B", "C", "D"}),
            "missing_answers": [],
            "missing_numbers": missing_numbers,
            "invalid_options": invalid_options,
            "ocr_suspect_questions": ocr_suspects,
            "figures_count": len(package.get("assets") or []),
            "questions_needing_figures": questions_needing_figures,
            "passages_count": len(package.get("passages") or []),
            "duration_seconds": int(exam.get("duration_seconds") or 3000),
            "exam_code": str(exam.get("exam_code") or "LOCAL"),
            "extractor": "local_json_draft",
            "vision_ai_configured": is_gemini_configured(),
            "fallback_reason": "",
            "vision_models_used": [],
            "failed_vision_pages": [],
            "reread_questions": [],
            "vision_api_calls": 0,
        },
        "warnings": warnings,
    }


def analyze_from_uploads(
    exam_blobs: list[bytes],
    answer_blobs: list[bytes],
    *,
    title: str = "",
    subject: str = "english",
    exam_code: str = "",
    duration_seconds: int | None = None,
    offline_mode: bool = False,
    on_progress: ProgressCallback | None = None,
) -> dict:
    """Analyze separately uploaded exam DOCX/PDF/images and answer-key DOCX/XLSX/PDF/images into a preview package."""
    if not exam_blobs:
        raise ValueError("Cần tải lên ít nhất 1 file DOCX, PDF hoặc ảnh trang đề thi.")
    resolved_subject = normalize_subject_key(subject)
    _notify(
        on_progress,
        "Đang chạy Layout OCR cục bộ (0 API)…" if offline_mode else "Đang chuẩn bị phân tích tài liệu đề thi…",
        10,
    )
    digest = hashlib.sha256(b"".join(hashlib.sha256(b).digest() for b in exam_blobs + answer_blobs)).hexdigest()
    result = _analyze_blobs_layered(
        exam_blobs,
        answer_blobs,
        title=title,
        subject=resolved_subject,
        exam_code=exam_code,
        source_id="admin-image-upload",
        source_url="https://testtap.io.vn/admin/crawl",
        original_sha256=digest,
        duration_seconds=duration_seconds,
        offline_mode=offline_mode,
        on_progress=on_progress,
        exam_progress_start=15,
        exam_progress_end=75 if answer_blobs else 90,
        ans_progress_start=75,
        ans_progress_end=92,
    )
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
    """Crawl one supported official URL, separate exam vs answer assets, analyze via layered pipeline, and return preview package."""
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

    spec = profile.get("exam_spec") or {}
    result = _analyze_blobs_layered(
        exam_blobs,
        answer_blobs,
        title=bundle.get("title", ""),
        subject=resolved_subject,
        exam_code=target_code,
        source_id=profile["id"],
        source_url=bundle["page_url"],
        original_sha256=bundle["article_sha256"],
        duration_seconds=spec.get("duration_seconds"),
        reference_answers=bundle.get("reference_answers") or None,
        on_progress=on_progress,
        exam_progress_start=40,
        exam_progress_end=82 if answer_blobs else 92,
        ans_progress_start=82,
        ans_progress_end=94,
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
