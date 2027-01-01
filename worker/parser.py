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
HEADER_CODE_LINE = re.compile(r"^\s*(?:Câu|STT|Question|Mã\s*đề(?:\s*thi)?)\b(.+)$", re.I)
TABLE_CODE_TOKEN = re.compile(r"\b(\d{3,4})\b")
ANSWER_PAIR = re.compile(r"^\s*(\d+)\s*[.:-]\s*([ABCD])\s*$")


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
            if start + 4 == len(matches):
                return window

    # Fallback: search for a line-anchored A..D subsequence (handles multi-line stems mentioning A., B.).
    # Require the window to be the final anchored block so extra trailing anchored options still fail closed.
    anchored = [m for m in matches if m.start() == 0 or body[m.start() - 1] in "\n\r\t"]
    for start in range(len(anchored) - 4, -1, -1):
        window = anchored[start:start + 4]
        if [m[1] for m in window] == list("ABCD") and start + 4 == len(anchored):
            return window

    return matches


def extract_answers_for_code(answer_pages, exam_code):
    """Extract answers for one exam_code from single-code, inline grid, sectioned, or multi-code tabular PDFs.

    Returns (answers_dict, issues_list) where answers_dict maps int(question_number) -> (choice, page_num).
    Fail-closed: never guesses when exam_code is missing, mismatched, or a row is ambiguous.
    """
    issues = []
    answers = {}
    duplicate_answers = set()
    code_str = str(exam_code).strip()

    def record(number: int, choice: str, page_num: int):
        if number in answers:
            issues.append(f"q{number}: duplicate_answer")
            duplicate_answers.add(number)
        else:
            answers[number] = (choice, page_num)

    # 1. Try columnar multi-code table format (e.g. "Câu  401  402  403" or "Câu | 201 | 202").
    table_found_target = False
    for page in answer_pages:
        lines = [line.strip() for line in page["text"].splitlines() if line.strip()]
        col_index = None
        col_count = 0
        for line in lines:
            header_match = HEADER_CODE_LINE.match(line)
            if header_match:
                codes_in_header = TABLE_CODE_TOKEN.findall(header_match.group(1))
                if len(codes_in_header) >= 2:
                    if code_str in codes_in_header:
                        col_index = codes_in_header.index(code_str)
                        col_count = len(codes_in_header)
                        table_found_target = True
                    else:
                        col_index = None
                        col_count = 0
                    continue
            if col_index is not None:
                tokens = [tok for tok in re.split(r"[\s|,\t]+", line) if tok]
                if tokens and tokens[0].rstrip(".:").isdigit():
                    number = int(tokens[0].rstrip(".:"))
                    choices = [tok.upper() for tok in tokens[1:]]
                    if len(choices) != col_count or choices[col_index] not in {"A", "B", "C", "D"}:
                        issues.append(f"q{number}: invalid_table_row")
                        continue
                    record(number, choices[col_index], page["page"])

    if table_found_target:
        for number in duplicate_answers:
            answers.pop(number, None)
        return answers, issues

    # 2. Fallback to explicit single-code, compact inline grid, or sectioned multi-code lines.
    all_codes = {code for p in answer_pages for code in CODE.findall(p["text"])}
    if code_str not in all_codes:
        issues.append("answers: missing_or_mismatched_exam_code")
        return {}, issues

    if len(all_codes) == 1:
        for page in answer_pages:
            matched_line = False
            for line in page["text"].splitlines():
                match = ANSWER_PAIR.match(line)
                if match:
                    matched_line = True
                    record(int(match[1]), match[2], page["page"])
            if not matched_line:
                # Compact answer-grid format common in Math/Physics/Chemistry PDFs: "1A 2B 3C 4D"
                for number, answer in re.findall(r"(?<!\w)(\d{1,3})\s*[.:-]?\s*([ABCD])(?!\w)", page["text"]):
                    record(int(number), answer, page["page"])
    else:
        active_code = None
        for page in answer_pages:
            for line in page["text"].splitlines():
                found_codes = CODE.findall(line)
                if found_codes:
                    active_code = found_codes[-1] if len(set(found_codes)) == 1 else None
                    continue
                if active_code != code_str:
                    continue
                match = ANSWER_PAIR.match(line)
                if match:
                    record(int(match[1]), match[2], page["page"])

    for number in duplicate_answers:
        answers.pop(number, None)
    return answers, issues


parse_answer_pages = extract_answers_for_code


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
    exam_code_matches = exam_codes == {exam_code}
    if not exam_code_matches:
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
        answers, answer_issues = extract_answers_for_code(answer_pages, exam_code)
        issues.extend(answer_issues)

    if not exam_code_matches:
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
