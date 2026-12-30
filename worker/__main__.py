"""Run with python -m worker from the repository root."""

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .crawler import Crawler
from .parser import VERSION, extract, parse


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def validate_config(config, require_documents=True):
    if config.get("download_allowed") is not True:
        raise ValueError("Cần xác minh quyền tải/chuyển đổi và ghi bằng chứng nguồn.")
    if config.get("category") not in {"official", "school_trial", "provincial_trial"}:
        raise ValueError("category phải là official/school_trial/provincial_trial.")
    if not config.get("allowed_hosts"):
        raise ValueError("Cần danh sách host được cho phép.")
    if not require_documents:
        if not config.get("seed_urls"):
            raise ValueError("Cần seed_urls cho discovery.")
        return
    if not all(config.get(role, {}).get("url") for role in ("exam_pdf", "answer_pdf")):
        raise ValueError("Cấu hình discovery chưa có cặp URL PDF đề và đáp án đã đối chiếu.")
    if type(config.get("expected_count")) is not int or not 1 <= config["expected_count"] <= 200:
        raise ValueError("expected_count phải là số nguyên 1–200.")
    exam = config["exam"]
    if not all(exam.get(key) for key in ("id", "version", "title", "subject", "exam_code",
                                          "duration_seconds", "scoring_policy")):
        raise ValueError("Thiếu metadata đề.")


def load_document(config, role, root, crawler, local):
    item = config[role]
    if local:
        path = Path(item["path"])
        if path.stat().st_size > 25_000_000:
            raise ValueError("PDF vượt 25 MB.")
        body = path.read_bytes()
    else:
        body, mime = crawler.fetch(item["url"])
        if "application/pdf" not in mime and "application/octet-stream" not in mime:
            raise ValueError("Content-Type không phải PDF.")
    if not body.startswith(b"%PDF-"):
        raise ValueError("File không có chữ ký PDF.")
    checksum = digest(body)
    path = root / "raw" / (checksum + ".pdf")
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_bytes(body)
    return {"url": item["url"], "sha256": checksum, "path": str(path),
            "fetched_at": datetime.now(timezone.utc).isoformat()}


def ingest(config, root=Path("data"), local=False):
    validate_config(config)
    crawler = Crawler(config["allowed_hosts"])
    job = {"status": "discovered", "parser_version": VERSION, "source": config, "documents": {}}
    # Config includes answer URL and metadata, so changing the answer key creates a new job.
    config_hash = digest(json.dumps(config, sort_keys=True, ensure_ascii=False).encode())
    report_path = root / "normalized" / (config_hash + ".job.json")
    write_json(report_path, job)
    try:
        for role in ("exam_pdf", "answer_pdf"):
            job["documents"][role] = load_document(config, role, root, crawler, local)
        job["status"] = "downloaded"
        write_json(report_path, job)
        identity = digest((VERSION + config_hash + "".join(
            job["documents"][role]["sha256"] for role in ("exam_pdf", "answer_pdf"))).encode())
        output = root / "normalized" / (identity + ".json")
        if output.exists():
            job.update(status="needs_review", output=str(output), duplicate=True)
            write_json(report_path, job)
            return job
        documents = {role: extract(doc["path"]) for role, doc in job["documents"].items()}
        write_json(root / "extracted" / (identity + ".json"), documents)
        job["status"] = "extracted"
        write_json(report_path, job)
        questions, issues = parse(documents["exam_pdf"], documents["answer_pdf"],
                                  config["exam"]["exam_code"], config["expected_count"])
        package = {"schema_version": "0.1.0", "exam": config["exam"],
                   "source": {"id": config["id"], "kind": "unverified",
                              "reference": config["exam_pdf"]["url"], "rights_status": "pending",
                              "rights_evidence": config.get("rights_evidence", ""),
                              "original_sha256": job["documents"]["exam_pdf"]["sha256"]},
                   "passages": [], "questions": questions,
                   "review": {"status": "needs_review", "reviewer": None,
                              "reviewed_content_sha256": None, "notes": "\n".join(issues)}}
        # Envelope is intentionally NOT a publishable package: unresolved null answers,
        # empty explanations and unverified reading passages stay outside the import contract.
        write_json(output, {"staging_version": "1", "import_key": identity,
                            "provenance": job["documents"], "parser_version": VERSION,
                            "issues": issues, "candidate": package})
        job.update(status="needs_review", output=str(output), issues=issues,
                   question_count=len(questions),
                   answered_count=sum(q["answer"] is not None for q in questions))
    except Exception as error:
        job.update(status="failed", error=f"{type(error).__name__}: {error}")
        write_json(report_path, job)
        raise
    finally:
        crawler.close()
    write_json(report_path, job)
    return job


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Worker crawl/PDF → JSON nội bộ, không xuất bản")
    parser.add_argument("command", choices=["discover", "ingest", "probe"])
    parser.add_argument("config", help="Đường dẫn file cấu hình JSON hoặc source_id (với lệnh probe)")
    parser.add_argument("--local", action="store_true", help="Đọc PDF local tự tạo/được phép")
    parser.add_argument("--max-pages", type=int, default=10)
    parser.add_argument("--url", default=None, help="URL bài viết cụ thể trong allowlist (chỉ dùng với probe)")
    parser.add_argument("--out", type=Path, default=None, help="Ghi báo cáo JSON ra file (chỉ dùng với probe)")
    parser.add_argument("--db", type=Path, default=None, help="Ghi kết quả vào SQLite staging (chỉ dùng với probe)")
    args = parser.parse_args()
    if args.command == "probe":
        from .adapters import load_profiles, probe_source
        config_path = Path(args.config)
        if config_path.exists():
            profile = json.loads(config_path.read_text(encoding="utf-8"))
        else:
            profiles = load_profiles()
            if args.config not in profiles:
                parser.error(f"Không tìm thấy file cấu hình hoặc source_id: {args.config}")
            profile = profiles[args.config]
        report = probe_source(profile, url=args.url)
        if args.db:
            from .crawl_store import save_bundle
            report["sqlite"] = save_bundle(args.db, report)
        if args.out:
            write_json(args.out, report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    validate_config(config, require_documents=args.command == "ingest")
    if args.command == "ingest":
        result = ingest(config, local=args.local)
        print(json.dumps({k: v for k, v in result.items() if k != "source"}, ensure_ascii=False, indent=2))
    else:
        if not 1 <= args.max_pages <= 100:
            parser.error("max-pages phải trong khoảng 1–100")
        crawler = Crawler(config["allowed_hosts"])
        try:
            result = crawler.discover(config["seed_urls"], args.max_pages)
            write_json(Path("data/extracted/discovered.json"), result)
            print(f"Tìm được {len(result)} PDF; xem data/extracted/discovered.json")
        finally:
            crawler.close()


if __name__ == "__main__":
    main()
