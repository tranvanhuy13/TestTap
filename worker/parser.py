"""Multi-subject pre-2025 A–D parser. Unrecognized layouts stay in staging."""

import re
from pathlib import Path

from pypdf import PdfReader

VERSION = "single-choice-multi-subject-v2"
QUESTION = re.compile(r"(?im)^\s*(?:Câu|Question)\s+(\d+)\s*[.:]\s*")
OPTION = re.compile(r"(?<!\S)([ABCD])[.)]\s+")
CODE = re.compile(r"(?:Mã\s*đề(?:\s*thi)?|Exam\s*code)\s*[:：]?\s*([\w-]+)", re.I)
ANSWER_SECTION = re.compile(r"(?im)^\s*(?:BẢNG\s+ĐÁP\s+ÁN|ĐÁP\s+ÁN(?:\s+CHI\s+TIẾT)?|HƯỚNG\s+DẪN\s+GIẢI|ANSWER\s+KEY)\b")
BROKEN_MATH_FONT = re.compile(r"[\uf000-\uf0ff\ufffd]")


def extract(path):
    if Path(path).stat().st_size > 25_000_000:
        raise ValueError("PDF vượt 25 MB.")
    reader = PdfReader(path)
    if reader.is_encrypted or len(reader.pages) > 200:
        raise ValueError("PDF mã hóa hoặc vượt 200 trang.")
    pages = []
    for number, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        resources = page.get("/Resources")
        resources = resources.get_object() if resources else {}
        xobjects = resources.get("/XObject")
        xobject_count = 0
        if xobjects:
            resolved = xobjects.get_object()
            xobject_count = len(resolved)
        pages.append({
            "page": number,
            "text": text,
            "needs_ocr": len(text.strip()) < 20,
            "has_graphics": bool(xobject_count),
            "graphics_count": xobject_count,
            "has_broken_math_font": bool(BROKEN_MATH_FONT.search(text)),
        })
    return pages


def _extract_options(body: str):
    """Find the last valid ordered A, B, C, D sequence so geometry/chemistry mentions
    like 'điểm A.' or 'chất A.' inside the question stem are not misread as choices."""
    matches = list(OPTION.finditer(body))
    if not matches:
        return []
    if [m[1] for m in matches] == list("ABCD"):
        return matches

    # Prefer the rightmost contiguous A -> B -> C -> D subsequence (typical choice block at bottom of question).
    for start in range(len(matches) - 4, -1, -1):
        window = matches[start:start + 4]
        if [m[1] for m in window] == list("ABCD"):
            # Ensure earlier stray letters are not followed by an extra D after this block.
            if start + 4 == len(matches):
                return window

    # Fallback: search for a line-anchored A..D subsequence (handles multi-line stems mentioning A., B.).
    anchored = [m for m in matches if m.start() == 0 or body[m.start() - 1] in "\n\r\t"]
    for start in range(len(anchored) - 4, -1, -1):
        window = anchored[start:start + 4]
        if [m[1] for m in window] == list("ABCD"):
            return window

    return matches


def parse_answer_pages(answer_pages, exam_code: str):
    """Parse single-code pairs (1: A), inline pairs (1A 2B), or multi-code matrix tables."""
    issues = []
    answers: dict[int, tuple[str, int]] = {}
    duplicate_answers: set[int] = set()
    target = exam_code.strip()

    codes_seen = {code for p in answer_pages for code in CODE.findall(p["text"])}
    matrix_mode = False
    code_matched = target in codes_seen

    def record(q_num: int, letter: str, page_num: int):
        if q_num in answers:
            issues.append(f"q{q_num}: duplicate_answer")
            duplicate_answers.add(q_num)
        answers[q_num] = (letter, page_num)

    def _find_matrix_col(cleaned_tokens):
        if (len(cleaned_tokens) >= 3
                and re.fullmatch(r"(?i)(?:câu|stt|question)", cleaned_tokens[0])
                and target in cleaned_tokens[1:]):
            return cleaned_tokens.index(target)
        return None

    # First try multi-code table parsing when header row lists multiple exam codes (e.g. Câu | 101 | 102 | 103).
    for page in answer_pages:
        lines = [line.strip() for line in page["text"].splitlines() if line.strip()]
        target_col = None
        for line in lines:
            tokens = re.split(r"[\s|,\t]+", line)
            cleaned_tokens = [tok.rstrip(":.") for tok in tokens]
            header_col = _find_matrix_col(cleaned_tokens)
            if header_col is not None:
                target_col = header_col
                matrix_mode = True
                code_matched = True
                continue
            if target_col is not None:
                if len(tokens) > target_col and re.fullmatch(r"\d+", tokens[0].rstrip(".:")):
                    ans = tokens[target_col].upper()
                    if ans in {"A", "B", "C", "D"}:
                        record(int(tokens[0].rstrip(".:")), ans, page["page"])
                    continue
                if re.search(r"(?i)^(?:câu|stt|mã\s*đề)", line):
                    target_col = None

    if not matrix_mode:
        if codes_seen != {target}:
            issues.append("answers: missing_or_mismatched_exam_code")
            code_matched = False
        for page in answer_pages:
            # Explicit line format: "1: A", "1. B", "1 - C"
            line_pairs = re.findall(r"(?m)^\s*(\d+)\s*[.:-]\s*([ABCD])\s*$", page["text"])
            if line_pairs:
                for number, answer in line_pairs:
                    record(int(number), answer, page["page"])
                continue
            # Compact answer-grid format common in Math/Physics/Chemistry PDFs: "1A 2B 3C 4D" or "1.A  2.B"
            for number, answer in re.findall(r"(?<!\w)(\d{1,3})\s*[.:-]?\s*([ABCD])(?!\w)", page["text"]):
                record(int(number), answer, page["page"])

    if not code_matched:
        if "answers: missing_or_mismatched_exam_code" not in issues:
            issues.append("answers: missing_or_mismatched_exam_code")
        answers.clear()
    for number in duplicate_answers:
        answers.pop(number, None)
    return answers, issues


def split_bundled_pages(pages):
    """Split a single bundled PDF (exam + answer section) into (exam_pages, answer_pages)."""
    exam_pages = []
    answer_pages = []
    in_answers = False
    for page in pages:
        text = page["text"]
        if not in_answers:
            match = ANSWER_SECTION.search(text)
            if match:
                before = text[:match.start()].strip()
                after = text[match.start():].strip()
                if before:
                    exam_pages.append({**page, "text": before})
                answer_pages.append({**page, "text": after})
                in_answers = True
                continue
            exam_pages.append(page)
        else:
            answer_pages.append(page)
    return exam_pages, answer_pages


def parse(pages, answer_pages, exam_code, expected_count, *, subject="english", pre_parsed_answers=None):
    issues = ["visual_review_required: kiểm tra đoạn đọc, bảng, công thức và bố cục PDF"]
    if subject in {"math", "physics", "chemistry"}:
        issues.append(f"subject_{subject}: đối chiếu kỹ công thức LaTeX, chỉ số hóa học và hình vẽ/đồ thị với PDF gốc")

    exam_codes = {code for p in pages for code in CODE.findall(p["text"])}
    matching_exam_code = exam_codes == {exam_code}
    if not matching_exam_code:
        issues.append("exam: missing_or_mismatched_exam_code")

    for role, document in (("exam", pages), ("answers", answer_pages)):
        for page in document:
            if page.get("needs_ocr"):
                issues.append(f"{role}: page_{page['page']}_needs_ocr")
            if page.get("has_graphics"):
                issues.append(f"{role}: page_{page['page']}_graphics_need_review")
            if page.get("has_broken_math_font"):
                issues.append(f"{role}: page_{page['page']}_broken_math_font_needs_ocr")

    if pre_parsed_answers is not None:
        answers, answer_issues = pre_parsed_answers
        issues.extend(answer_issues)
    else:
        answers, answer_issues = parse_answer_pages(answer_pages, exam_code)
        issues.extend(answer_issues)

    if not matching_exam_code:
        answers = {}

    text = "\n".join(p["text"] for p in pages)
    offsets, cursor = [], 0
    for page in pages:
        offsets.append((cursor, cursor + len(page["text"]), page["page"]))
        cursor += len(page["text"]) + 1
    matches = list(QUESTION.finditer(text))
    questions = []
    numbers = []
    for index, match in enumerate(matches):
        number = int(match[1])
        numbers.append(number)
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[match.end():end].strip()
        options = _extract_options(body)
        if [m[1] for m in options] != list("ABCD"):
            issues.append(f"q{number}: invalid_options_or_unsupported_type")
        stem = body[:options[0].start()].strip() if options else body
        choices = [{"id": m[1], "text": body[m.end():options[i + 1].start()
                   if i + 1 < len(options) else len(body)].strip()} for i, m in enumerate(options)]
        if not stem or any(not o["text"] for o in choices):
            issues.append(f"q{number}: empty_content")
        answer, answer_page = answers.get(number, (None, None))
        if answer is None:
            issues.append(f"q{number}: missing_answer")
        questions.append({"id": f"q{number}", "type": "single_choice", "stem": stem,
                          "passage_id": None, "options": choices, "answer": answer,
                          "source_pages": [n for start, stop, n in offsets if start < end and stop > match.start()],
                          "answer_pages": [answer_page] if answer_page else [],
                          "explanation": {"status": "draft", "why_correct": "",
                                          "alternatives": {}, "evidence": ""}})
    if numbers != list(range(1, expected_count + 1)):
        issues.append("question_count_or_order_mismatch")
    if set(answers) != set(numbers):
        issues.append("answer_count_mismatch")
    return questions, sorted(set(issues))
