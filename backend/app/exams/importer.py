import copy
import hashlib
import json
from pathlib import Path
from uuid import uuid4

from jsonschema import Draft202012Validator
from sqlalchemy import select

from ..core.assets import prepare_asset, store_asset
from ..db.database import ExamAsset, ExamVersion
from ..core.subjects import normalize_subject

# Policy and question-type registries allow adding 2025 formats or essay later
# without rewriting the publication pipeline.
SUPPORTED_SCORING_POLICIES = {"single-choice-equal-10-v1"}
SUPPORTED_QUESTION_TYPES = {"single_choice"}


def content_hash(package):
    content = {key: value for key, value in package.items() if key != "review"}
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def _prepare_assets(package):
    raw_assets = package.get("assets") or []
    asset_ids = [asset["id"] for asset in raw_assets]
    if len(asset_ids) != len(set(asset_ids)):
        raise ValueError("ID tài nguyên hình ảnh bị trùng.")
    prepared = []
    for asset in raw_assets:
        prepared.append(prepare_asset(asset))
    return prepared


def validate_publication(package):
    schema = Path(__file__).resolve().parents[3] / "contracts/schemas/exam-import.schema.json"
    Draft202012Validator(json.loads(schema.read_text(encoding="utf-8"))).validate(package)
    source, review = package["source"], package["review"]
    if (source["rights_status"] != "approved" or source["kind"] == "unverified"
            or not source["rights_evidence"].strip() or source["original_sha256"] == "0" * 64):
        raise ValueError("Nguồn chưa đủ điều kiện xuất bản.")
    if (review["status"] != "approved" or not (review["reviewer"] or "").strip()
            or review["reviewed_content_sha256"] != content_hash(package)):
        raise ValueError("Nội dung chưa được duyệt hoặc đã thay đổi sau duyệt.")
    if package["exam"]["scoring_policy"] not in SUPPORTED_SCORING_POLICIES:
        raise ValueError("Chỉ hỗ trợ single-choice-equal-10-v1.")
    prepared_assets = _prepare_assets(package)
    known_assets = {meta["id"] for meta, _ in prepared_assets}
    passages = [p["id"] for p in package["passages"]]
    ids = [q["id"] for q in package["questions"]]
    if len(ids) != len(set(ids)) or len(passages) != len(set(passages)):
        raise ValueError("ID câu hỏi hoặc đoạn đọc trùng.")
    for passage in package["passages"]:
        for asset_id in passage.get("asset_ids", []):
            if asset_id not in known_assets:
                raise ValueError("Thiếu tài nguyên hình ảnh tham chiếu trong đoạn đọc.")
    for q in package["questions"]:
        if q["type"] not in SUPPORTED_QUESTION_TYPES:
            raise ValueError("Hiện chỉ hỗ trợ câu trắc nghiệm một đáp án đúng (cấu trúc trước 2025).")
        options = [o["id"] for o in q["options"]]
        if len(options) != len(set(options)) or q["answer"] not in options:
            raise ValueError("Lựa chọn hoặc đáp án không hợp lệ.")
        accepted = q.get("accepted_answers", [q["answer"]])
        if q["answer"] not in accepted or not set(accepted).issubset(options):
            raise ValueError("Đáp án được chấp nhận không hợp lệ.")
        if q["passage_id"] is not None and q["passage_id"] not in passages:
            raise ValueError("Thiếu đoạn đọc tham chiếu.")
        for asset_id in q.get("asset_ids", []):
            if asset_id not in known_assets:
                raise ValueError("Thiếu tài nguyên hình ảnh tham chiếu trong câu hỏi.")
        for option in q["options"]:
            if option.get("asset_id") is not None and option["asset_id"] not in known_assets:
                raise ValueError("Thiếu tài nguyên hình ảnh tham chiếu trong lựa chọn.")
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
    return prepared_assets


def publish(factory, package):
    prepared_assets = validate_publication(package)
    stored_package = copy.deepcopy(package)
    if prepared_assets:
        stored_package["assets"] = [meta for meta, _ in prepared_assets]
    exam = stored_package["exam"]
    subject = normalize_subject(exam["subject"])
    with factory.begin() as session:
        existing = session.scalar(select(ExamVersion).where(
            ExamVersion.exam_id == exam["id"], ExamVersion.version == exam["version"]))
        if existing:
            if existing.content == stored_package:
                return existing.id
            raise ValueError("Phiên bản đã xuất bản là bất biến; hãy tăng version.")
        for meta, raw_bytes in prepared_assets:
            store_asset(session, ExamAsset, meta, raw_bytes)
        version = ExamVersion(id=str(uuid4()), exam_id=exam["id"], version=exam["version"],
                              subject=subject, content=stored_package)
        session.add(version)
        return version.id
