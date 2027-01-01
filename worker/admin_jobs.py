"""Local durable admin queue. Run separately from the HTTP server."""

import argparse
import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from jsonschema import Draft202012Validator

from .__main__ import ingest, validate_config, write_json
from .crawler import Crawler

REPO = Path(__file__).resolve().parents[1]


def sources():
    paths = [REPO / "worker/source.example.json", *sorted((REPO / "worker/sources").glob("*.json"))]
    return {item["id"]: item for item in
            (json.loads(path.read_text(encoding="utf-8")) for path in paths)}


def _allowed_download_hosts(config):
    return set(config.get("allowed_hosts") or []) | set(config.get("download_hosts") or [])


def prepare(body):
    registry = sources()
    if body["source_id"] not in registry:
        raise ValueError("Nguồn không nằm trong danh mục quản trị.")
    config = copy.deepcopy(registry[body["source_id"]])
    config.update(download_allowed=True, rights_evidence=body.get("rights_evidence", "").strip())
    page_url = body["page_url"].strip()
    parsed_page = urlsplit(page_url)
    if (parsed_page.scheme != "https" or parsed_page.hostname not in config["allowed_hosts"]
            or parsed_page.username or parsed_page.password or parsed_page.port not in {None, 443}):
        raise ValueError("URL trang phải là HTTPS trên host nguồn đã chọn.")
    config["seed_urls"] = [page_url.split("#")[0]]
    if body.get("subject_filter"):
        config["subject_filter"] = body["subject_filter"]
    if body["command"] == "site_import":
        from .site_adapters import validate_site
        validate_site(body["source_id"], page_url)
    if body["command"] == "ingest":
        ingest_mode = body.get("ingest_mode") or "pdf_pair"
        if ingest_mode not in {"pdf_pair", "pdf_bundled", "pdf_plus_xlsx"}:
            raise ValueError("Chế độ nhập không hợp lệ.")
        config["ingest_mode"] = ingest_mode
        download_hosts = _allowed_download_hosts(config)
        required_roles = ("exam_pdf",) if ingest_mode == "pdf_bundled" else ("exam_pdf", "answer_pdf")
        for role in required_roles:
            url = body.get(role) or ""
            parsed = urlsplit(url)
            if (parsed.scheme != "https" or parsed.hostname not in download_hosts
                    or parsed.username or parsed.password or parsed.port not in {None, 443}):
                raise ValueError("Tài liệu phải dùng HTTPS và host trong danh mục nguồn.")
            target_role = "answer_xlsx" if (role == "answer_pdf" and ingest_mode == "pdf_plus_xlsx") else role
            config[target_role] = {"url": url}
        config.update(exam=body.get("exam") or {}, expected_count=body.get("expected_count"))
        schema = json.loads((REPO / "contracts/schemas/exam-import.schema.json").read_text(encoding="utf-8"))
        if not Draft202012Validator(schema["properties"]["exam"]).is_valid(config["exam"]):
            raise ValueError("Metadata đề không đúng contract.")
    validate_config(config, require_documents=body["command"] == "ingest")
    return config


def ocr_is_next(ocr, pending):
    """Compare FIFO timestamps only after checking that each candidate exists."""
    if ocr is None:
        return False
    if not pending:
        return True
    ocr_timestamp = ocr.created_at
    pending_timestamp = datetime.fromisoformat(pending[0]["created_at"]).timestamp()
    return ocr_timestamp <= pending_timestamp


class JobQueue:
    def __init__(self, root, factory=None):
        self.root = Path(root)
        self.factory = factory
        self.jobs = self.root / "admin-jobs"

    def list(self):
        if not self.jobs.exists():
            return []
        return sorted((json.loads(path.read_text(encoding="utf-8"))
                       for path in self.jobs.glob("*.json")),
                      key=lambda item: item["created_at"], reverse=True)

    def get(self, job_id):
        try:
            if str(UUID(job_id)) != job_id:
                return None
        except ValueError:
            return None
        path = self.jobs / f"{job_id}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def enqueue(self, body):
        config = prepare(body)
        self.jobs.mkdir(parents=True, exist_ok=True)
        lock = self.jobs / ".enqueue-lock"
        try:
            lock.mkdir()
        except FileExistsError:
            raise ValueError("Hàng đợi đang bận; thử lại sau.") from None
        try:
            active = [job for job in self.list() if job["status"] in {"queued", "running"}]
            from backend.app.db.database import OcrJob, database
            from sqlalchemy import select
            factory = self.factory
            if factory is None:
                _, factory = database()
            with factory() as session:
                ocr_active = len(list(session.scalars(select(OcrJob.id).where(
                    OcrJob.status.in_(["queued", "running"])))))
            for job in active:
                if job["request"] == body:
                    return job
            if len(active) + ocr_active >= 20:
                raise ValueError("Đã có 20 tác vụ đang chờ/chạy.")
            job = {"id": str(uuid4()), "created_at": datetime.now(timezone.utc).isoformat(),
                   "status": "queued", "request": body, "config": config}
            write_json(self.jobs / f"{job['id']}.json", job)
            return job
        finally:
            lock.rmdir()

    def run_one(self):
        self.jobs.mkdir(parents=True, exist_ok=True)
        # Only one worker may crawl at a time on this local queue.
        lock = self.jobs / ".worker-lock"
        try:
            lock.mkdir()
        except FileExistsError:
            raise ValueError("Worker khác đang chạy hoặc cần khôi phục lock sau sự cố.") from None
        try:
            pending = [job for job in reversed(self.list()) if job["status"] == "queued"]
            from backend.app.db.database import OcrJob, database
            from sqlalchemy import select
            from .ocr import process
            factory = self.factory
            if factory is None:
                _, factory = database()
            with factory() as session:
                ocr = session.scalar(select(OcrJob).where(OcrJob.status == "queued")
                                     .order_by(OcrJob.created_at).limit(1))
                if ocr_is_next(ocr, pending):
                    ocr.status = "running"
                    session.commit()
                    content = copy.deepcopy(ocr.content)
                    def persist(value):
                        ocr.content = copy.deepcopy(value)
                        session.commit()
                    try:
                        ocr.status = process(content, self.root / "ocr" / ocr.id, persist)
                    except Exception:
                        content.setdefault("errors", []).append(
                            "Worker OCR lỗi; kiểm tra engine vie+eng, file và tài nguyên trước khi tạo lại tác vụ.")
                        ocr.status = "failed"
                    persist(content)
                    return {"id": ocr.id, "status": ocr.status}
            if not pending:
                return None
            job = pending[0]
            path = self.jobs / f"{job['id']}.json"
            job["status"] = "running"
            job["progress"] = {"completed": 0, "total": None, "unit": "page"}
            write_json(path, job)
            try:
                if job["request"]["command"] == "site_import":
                    from .site_import import run_site
                    run_site(job, self.root, factory, lambda: write_json(path, job))
                elif job["request"]["command"] == "discover":
                    crawler = Crawler(
                        job["config"]["allowed_hosts"],
                        download_hosts=job["config"].get("download_hosts"),
                        allow_allowlist_redirects=bool(job["config"].get("allow_allowlist_redirects", False)),
                    )
                    def progress(completed):
                        job["progress"]["completed"] = completed
                        write_json(path, job)
                    try:
                        if isinstance(Crawler, type) and isinstance(crawler, Crawler):
                            discovered = crawler.discover_documents(
                                job["config"]["seed_urls"], 1, progress=progress, single_page=True,
                                allowed_extensions=job["config"].get("allowed_extensions", (".pdf", ".xlsx")),
                                exclude_patterns=job["config"].get("url_exclude_patterns", ()),
                                subject_filter=job["config"].get("subject_filter"),
                            )
                            job["result"] = discovered
                        else:
                            # Preserves test mocks patching worker.admin_jobs.Crawler with .discover().
                            pdfs = crawler.discover(
                                job["config"]["seed_urls"], 1, progress=progress, single_page=True)
                            job["result"] = {"pdf_urls": pdfs}
                    finally:
                        crawler.close()
                    job["status"] = "discovered"
                else:
                    job["result"] = ingest(job["config"], self.root)
                    job["status"] = "needs_review"
            except Exception as error:
                job.update(status="failed", error=f"{type(error).__name__}: {error}")
            job["finished_at"] = datetime.now(timezone.utc).isoformat()
            if job["status"] == "discovered":
                job["progress"]["total"] = job["progress"]["completed"]
            write_json(path, job)
            return job
        finally:
            lock.rmdir()


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Xử lý một tác vụ admin; không xuất bản đề")
    parser.add_argument("--data-root", type=Path, default=REPO / "data")
    args = parser.parse_args()
    job = JobQueue(args.data_root).run_one()
    print(json.dumps({"id": job["id"], "status": job["status"]} if job else {"status": "idle"}))


if __name__ == "__main__":
    main()
