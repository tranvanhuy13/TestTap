"""Validate a manually normalized site draft, without granting publication approval."""
import copy
import json
from pathlib import Path
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator


def normalize_draft(content, text, answer_reference, notes):
    site = content.get("site_import")
    if not site or content.get("errors") or not content.get("pages") or any(
            p["error"] or not p["confirmed"] for p in content["pages"]):
        raise ValueError("Cần xử lý lỗi và đối chiếu/xác nhận mọi trang trước khi lưu JSON chuẩn hóa.")
    reference = urlsplit(answer_reference)
    if (reference.scheme != "https" or not reference.hostname or reference.username or reference.password
            or not notes.strip()):
        raise ValueError("Cần URL nguồn đáp án HTTPS và ghi chú đối chiếu, bao gồm chênh lệch/đính chính.")
    package = json.loads(text)
    # Incoming JSON cannot approve itself, even when copied from an approved package.
    package["review"] = {"status": "draft", "reviewer": None,
                         "reviewed_content_sha256": None, "notes": notes}
    schema = Path(__file__).resolve().parents[1] / "contracts/schemas/exam-import.schema.json"
    Draft202012Validator(json.loads(schema.read_text(encoding="utf-8"))).validate(package)
    if package["exam"]["exam_code"] != site["exam_code"]:
        raise ValueError("Mã đề không khớp nguồn.")
    if (package["source"]["reference"] != site["page_url"]
            or package["source"]["original_sha256"] != site["article_sha256"]):
        raise ValueError("Nguồn/checksum JSON không khớp tài liệu đã tải.")
    questions = package["questions"]
    if [q["id"] for q in questions] != [f"q{n}" for n in range(1, site["expected_count"] + 1)]:
        raise ValueError("Cần đủ câu theo thứ tự q1–q50, không trùng ID.")
    passages = [p["id"] for p in package["passages"]]
    if len(set(passages)) != len(passages):
        raise ValueError("ID đoạn đọc trùng.")
    conflicts = []
    for number, q in enumerate(questions, 1):
        choices = [o["id"] for o in q.get("options", [])]
        if (q["type"] != "single_choice" or choices != list("ABCD") or q["answer"] not in choices
                or (q["passage_id"] is not None and q["passage_id"] not in passages)
                or not set(q.get("accepted_answers", [q["answer"]])).issubset(choices)
                or q["answer"] not in q.get("accepted_answers", [q["answer"]])):
            raise ValueError(f"Câu {number}: lựa chọn/đáp án/đoạn đọc không hợp lệ.")
        candidate = site["answer_candidates"].get(str(number))
        if candidate and candidate not in q.get("accepted_answers", [q["answer"]]):
            conflicts.append({"question": number, "candidate": candidate, "reviewed_answer": q["answer"]})
    result = copy.deepcopy(content)
    result["site_import"].update(normalized_package=package,
        answer_verification="admin_confirmed", answer_reference=answer_reference,
        verification_notes=notes, answer_conflicts=conflicts)
    return result
