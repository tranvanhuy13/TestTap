import hashlib
import json
from pathlib import Path
from uuid import uuid4

from jsonschema import Draft202012Validator
from sqlalchemy import select

from .database import ExamVersion


def content_hash(package):
    content = {key: value for key, value in package.items() if key != "review"}
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def validate_publication(package):
    schema = Path(__file__).resolve().parents[2] / "contracts/schemas/exam-import.schema.json"
    Draft202012Validator(json.loads(schema.read_text(encoding="utf-8"))).validate(package)
    source, review = package["source"], package["review"]
    if (source["rights_status"] != "approved" or source["kind"] == "unverified"
            or not source["rights_evidence"].strip() or source["original_sha256"] == "0" * 64):
        raise ValueError("Nguồn chưa đủ điều kiện xuất bản.")
    if (review["status"] != "approved" or not (review["reviewer"] or "").strip()
            or review["reviewed_content_sha256"] != content_hash(package)):
        raise ValueError("Nội dung chưa được duyệt hoặc đã thay đổi sau duyệt.")
    if package["exam"]["scoring_policy"] != "single-choice-equal-10-v1":
        raise ValueError("Chỉ hỗ trợ single-choice-equal-10-v1.")
    passages = [p["id"] for p in package["passages"]]
    ids = [q["id"] for q in package["questions"]]
    if len(ids) != len(set(ids)) or len(passages) != len(set(passages)):
        raise ValueError("ID câu hỏi hoặc đoạn đọc trùng.")
    for q in package["questions"]:
        if q["type"] != "single_choice":
            raise ValueError("MVP chỉ hỗ trợ câu một đáp án đúng.")
        options = [o["id"] for o in q["options"]]
        if len(options) != len(set(options)) or q["answer"] not in options:
            raise ValueError("Lựa chọn hoặc đáp án không hợp lệ.")
        accepted = q.get("accepted_answers", [q["answer"]])
        if q["answer"] not in accepted or not set(accepted).issubset(options):
            raise ValueError("Đáp án được chấp nhận không hợp lệ.")
        if q["passage_id"] is not None and q["passage_id"] not in passages:
            raise ValueError("Thiếu đoạn đọc tham chiếu.")
        formatting = q.get("formatting", {})
        if any(fragment not in q["stem"] for fragment in formatting.get("stem_underlines", [])):
            raise ValueError("Phần gạch chân không có trong câu hỏi.")
        option_text = {o["id"]: o["text"] for o in q["options"]}
        for option_id, fragments in formatting.get("option_underlines", {}).items():
            if option_id not in option_text or any(fragment not in option_text[option_id] for fragment in fragments):
                raise ValueError("Phần gạch chân không có trong lựa chọn.")
        if q["explanation"]["status"] != "approved":
            raise ValueError("Lời giải chưa được duyệt.")
        if not set(q["explanation"]["alternatives"]).issubset(set(options) - set(accepted)):
            raise ValueError("Lời giải lựa chọn không hợp lệ.")


def publish(factory, package):
    validate_publication(package)
    exam = package["exam"]
    with factory.begin() as session:
        existing = session.scalar(select(ExamVersion).where(
            ExamVersion.exam_id == exam["id"], ExamVersion.version == exam["version"]))
        if existing:
            if existing.content == package:
                return existing.id
            raise ValueError("Phiên bản đã xuất bản là bất biến; hãy tăng version.")
        version = ExamVersion(id=str(uuid4()), exam_id=exam["id"], version=exam["version"],
                              subject=exam["subject"], content=package)
        session.add(version)
        return version.id
