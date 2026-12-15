"""Conservative A–D parser. Unrecognized layout remains in staging."""

import re
from pathlib import Path

from pypdf import PdfReader

VERSION = "single-choice-text-v1"
QUESTION = re.compile(r"(?im)^\s*(?:Câu|Question)\s+(\d+)\s*[.:]\s*")
OPTION = re.compile(r"(?<!\S)([ABCD])[.)]\s+")
CODE = re.compile(r"(?:Mã\s*đề(?:\s*thi)?|Exam\s*code)\s*[:：]?\s*([\w-]+)", re.I)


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


def parse(pages, answer_pages, exam_code, expected_count):
    issues = ["visual_review_required: kiểm tra đoạn đọc, bảng, công thức và bố cục PDF"]
    matching_codes = True
    for role, document in (("exam", pages), ("answers", answer_pages)):
        codes = {code for p in document for code in CODE.findall(p["text"])}
        if codes != {exam_code}:
            issues.append(f"{role}: missing_or_mismatched_exam_code")
            matching_codes = False
        for page in document:
            if page.get("needs_ocr"):
                issues.append(f"{role}: page_{page['page']}_needs_ocr")
            if page.get("has_graphics"):
                issues.append(f"{role}: page_{page['page']}_graphics_need_review")
    # Deliberately support explicit pairs only, not ambiguous multi-code tables.
    answers = {}
    duplicate_answers = set()
    for page in answer_pages:
        for number, answer in re.findall(r"(?m)^\s*(\d+)\s*[.:-]\s*([ABCD])\s*$", page["text"]):
            number = int(number)
            if number in answers:
                issues.append(f"q{number}: duplicate_answer")
                duplicate_answers.add(number)
            answers[number] = (answer, page["page"])
    if not matching_codes:
        answers.clear()
    for number in duplicate_answers:
        answers.pop(number, None)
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
