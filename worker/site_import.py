"""Fetch and OCR one configured article inside the existing single-worker slot."""
import copy
import hashlib
import time
from pathlib import Path

from sqlalchemy.orm.attributes import flag_modified

from backend.app.db.database import OcrJob
from .crawler import Crawler
from .ocr import MAX_BYTES, MAX_TOTAL, process, signature
from .site_adapters import SITES, extract_article


def run_site(job, root, factory, persist_job):
    source_id = job["request"]["source_id"]
    url = job["request"]["page_url"]
    folder = Path(root) / "ocr" / job["id"]
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    crawler = Crawler(SITES[source_id]["hosts"], max_bytes=5_000_000)

    def progress(stage, completed, total, unit):
        job["progress"] = {"stage": stage, "completed": completed, "total": total, "unit": unit}
        persist_job()

    def store(name, data):
        path = folder / name
        path.write_bytes(data)
        path.chmod(0o600)

    try:
        progress("fetch_article", 0, None, "article")
        raw, mime = crawler.fetch(url)
        if "text/html" not in mime.lower():
            raise ValueError("Nguồn không trả về HTML.")
        extraction = extract_article(source_id, url, raw.decode("utf-8", errors="strict"))
        store("article.html", raw)
        extraction["article_sha256"] = hashlib.sha256(raw).hexdigest()
        extraction["fetched_at"] = time.time()
        files, errors, total_bytes = [], [], 0
        crawler.max_bytes = MAX_BYTES
        for index, asset in enumerate(extraction["assets"]):
            progress("download_assets", index, len(extraction["assets"]), "file")
            try:
                data, _ = crawler.fetch(asset["url"])
                kind = signature(data)
                if kind == "pdf":
                    raise ValueError("Adapter này yêu cầu ảnh tĩnh, không nhận PDF thay cho ảnh.")
                total_bytes += len(data)
                if total_bytes > MAX_TOTAL:
                    raise ValueError("Tổng tài liệu vượt 50 MiB.")
                name = f"input-{index}.{kind}"
                store(name, data)
                asset.update(file=name, sha256=hashlib.sha256(data).hexdigest(), error=None)
                files.append(name)
            except Exception as error:
                message = str(error) if isinstance(error, ValueError) else type(error).__name__
                asset["error"] = message
                errors.append(f"Tài liệu {index + 1} ({asset['role']}): {message}")
        progress("download_assets", len(extraction["assets"]), len(extraction["assets"]), "file")
    finally:
        crawler.close()
    content = {"files": files, "rights_evidence": job["config"].get("rights_evidence", ""),
               "pages": [], "completed": 0, "total": None, "errors": [],
               "site_import": extraction, "download_errors": errors, "crawl_job_id": job["id"]}
    with factory() as session:
        ocr = OcrJob(id=job["id"], created_at=time.time(), status="running",
                     fingerprint=hashlib.sha256((source_id + extraction["article_sha256"]).encode()).hexdigest(),
                     content=copy.deepcopy(content))
        session.add(ocr)
        session.commit()
        job["result"] = {"ocr_job_id": ocr.id, "warnings": extraction["warnings"],
                         "adapter_version": extraction["adapter_version"],
                         "answer_candidate_count": len(extraction["answer_candidates"])}
        persist_job()

        def persist(value):
            ocr.content = copy.deepcopy(value)
            flag_modified(ocr, "content")
            session.commit()
            progress("ocr", value["completed"], value["total"], "page")

        try:
            if files:
                ocr.status = process(content, folder, persist)
            else:
                content.update(errors=errors, total=0)
                ocr.status = "partial_failed"
        except Exception as error:
            content.setdefault("errors", []).append(str(error) if isinstance(error, ValueError)
                                                    else "Worker OCR lỗi; kiểm tra engine/tài nguyên.")
            ocr.status = "failed"
        persist(content)
        job["status"] = ocr.status
        return job["result"]
