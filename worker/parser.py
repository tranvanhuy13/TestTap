"""Conservative A–D parser. Unrecognized layout remains in staging."""

import re
from pathlib import Path

from pypdf import PdfReader

VERSION = "single-choice-text-v2"
QUESTION = re.compile(r"(?im)^\s*(?:Câu|Question)\s+(\d+)\s*[.:]\s*")
OPTION = re.compile(r"(?<!\S)([ABCD])[.)]\s+")
CODE = re.compile(r"(?:Mã\s*đề(?:\s*thi)?|Exam\s*code)\s*[:：]?\s*([\w-]+)", re.I)
HEADER_CODE_LINE = re.compile(r"^\s*(?:Câu|STT|Mã\s*đề(?:\s*thi)?)\b(.+)$", re.I)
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
        pages.append({"page": number, "text": text,
                      "needs_ocr": len(text.strip()) < 20,
                      "has_graphics": bool(resources.get("/XObject"))})
    return pages


def extract_answers_for_code(answer_pages, exam_code):
    """Extract answers for one exam_code from single-code, sectioned, or multi-code tabular PDFs.

    Returns (answers_dict, issues_list) where answers_dict maps int(question_number) -> (choice, page_num).
    Fail-closed: never guesses when exam_code is missing, mismatched, or a row is ambiguous.
    """
    issues = []
    answers = {}
    duplicate_answers = set()
    code_str = str(exam_code).strip()

    # 1. Try columnar multi-code table format (e.g. "Câu  401  402  403" + "1  A  B  C").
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
                tokens = line.split()
                if tokens and tokens[0].isdigit():
                    number = int(tokens[0])
                    choices = tokens[1:]
                    if len(choices) != col_count or choices[col_index] not in {"A", "B", "C", "D"}:
                        issues.append(f"q{number}: invalid_table_row")
                        continue
                    choice = choices[col_index]
                    if number in answers:
                        issues.append(f"q{number}: duplicate_answer")
                        duplicate_answers.add(number)
                    else:
                        answers[number] = (choice, page["page"])

    if table_found_target:
        for number in duplicate_answers:
            answers.pop(number, None)
        return answers, issues

    # 2. Fallback to explicit single-code or sectioned multi-code lines ("Mã đề: 401" + "1: B").
    all_codes = {code for p in answer_pages for code in CODE.findall(p["text"])}
    if code_str not in all_codes:
        issues.append("answers: missing_or_mismatched_exam_code")
        return {}, issues

    if len(all_codes) == 1:
        for page in answer_pages:
            for line in page["text"].splitlines():
                match = ANSWER_PAIR.match(line)
                if match:
                    number, answer = int(match[1]), match[2]
                    if number in answers:
                        issues.append(f"q{number}: duplicate_answer")
                        duplicate_answers.add(number)
                    answers[number] = (answer, page["page"])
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
                    number, answer = int(match[1]), match[2]
                    if number in answers:
                        issues.append(f"q{number}: duplicate_answer")
                        duplicate_answers.add(number)
                    answers[number] = (answer, page["page"])

    for number in duplicate_answers:
        answers.pop(number, None)
    return answers, issues


def parse(pages, answer_pages, exam_code, expected_count):
    issues = ["visual_review_required: kiểm tra đoạn đọc, bảng, công thức và bố cục PDF"]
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
    answers, answer_issues = extract_answers_for_code(answer_pages, exam_code)
    issues.extend(answer_issues)
    if not exam_code_matches:
        answers.clear()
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
        options = list(OPTION.finditer(body))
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
