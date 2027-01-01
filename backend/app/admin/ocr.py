"""Private admin OCR endpoints; HTTP only stores bounded input, never decodes it."""
import base64
import hashlib
import json
import os
import shutil
import time
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from ..db.database import OcrJob
from worker.admin_jobs import JobQueue, REPO
from worker.ocr import MAX_BYTES, MAX_FILES, MAX_TOTAL, engine, signature


class EditBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=2_000_000)
    confirmed: bool


class NormalizedBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=2_000_000)
    answer_reference: str = Field(min_length=1, max_length=2000)
    verification_notes: str = Field(min_length=1, max_length=4000)


class PublishOcrBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rights_evidence: str = Field(default="", max_length=4000)
    source_kind: str = Field(default="permission_granted", max_length=32)


def ocr_router(sessions, authorize, clock=None):
    router = APIRouter(prefix="/api/admin/crawl/ocr", dependencies=[Depends(authorize)])

    def root():
        return Path(os.environ.get("IMPORT_DATA_ROOT", str(REPO / "data")))

    def find(session, job_id, lock=False):
        query = select(OcrJob).where(OcrJob.id == job_id)
        job = session.scalar(query.with_for_update() if lock else query)
        if job is None:
            raise HTTPException(404, "Không tìm thấy tác vụ OCR.")
        return job

    def view(job):
        return {"id": job.id, "status": job.status, "created_at": job.created_at, **job.content}

    @router.get("/capabilities")
    def capabilities():
        try:
            engine()
            return {"available": True}
        except Exception:
            return {"available": False, "message": "Cần cài Tesseract và bộ ngôn ngữ vie+eng trên worker."}

    @router.get("")
    def listing():
        with sessions()() as session:
            # Do not load up to 100 full OCR documents into an HTTP response.
            return [{"id": row.id, "status": row.status, "created_at": row.created_at}
                    for row in session.execute(select(OcrJob.id, OcrJob.status, OcrJob.created_at)
                                               .order_by(OcrJob.created_at.desc()).limit(100))]

    @router.post("", status_code=202)
    async def upload(request: Request):
        # Base64 JSON has a documented 70 MiB wire limit, independently enforced while streaming.
        payload = bytearray()
        async for chunk in request.stream():
            payload.extend(chunk)
            if len(payload) > 70 * 1024 * 1024:
                raise HTTPException(413, "Yêu cầu vượt 70 MiB truyền tải.")
        try:
            body = json.loads(payload)
            rights = body.get("rights_evidence", "").strip()
            files = body["files"]
            if len(rights) > 4000 or not 1 <= len(files) <= MAX_FILES:
                raise ValueError()
            decoded = [base64.b64decode(file["data"], validate=True) for file in files]
            if any(not data or len(data) > MAX_BYTES for data in decoded) or sum(map(len, decoded)) > MAX_TOTAL:
                raise HTTPException(413, "Tối đa 10 MiB/file và 50 MiB/tác vụ.")
            kinds = [signature(data) for data in decoded]
        except HTTPException:
            raise
        except (ValueError, KeyError, TypeError):
            raise HTTPException(422, "File, dữ liệu base64 không hợp lệ.") from None
        queue = JobQueue(root())
        queue.jobs.mkdir(parents=True, exist_ok=True)
        lock = queue.jobs / ".enqueue-lock"
        try:
            lock.mkdir()
        except FileExistsError:
            raise HTTPException(409, "Hàng đợi đang bận.") from None
        folder = None
        try:
            fingerprint = hashlib.sha256(rights.encode() + b"".join(hashlib.sha256(data).digest() for data in decoded)).hexdigest()
            with sessions()() as session:
                active = list(session.scalars(select(OcrJob).where(OcrJob.status.in_(["queued", "running"]))))
                duplicate = next((job for job in active if job.fingerprint == fingerprint), None)
                if duplicate:
                    return view(duplicate)
                if len(active) + sum(job["status"] in {"queued", "running"} for job in queue.list()) >= 20:
                    raise HTTPException(409, "Đã có 20 tác vụ chờ/chạy.")
                job_id = str(uuid4())
                folder = root() / "ocr" / job_id
                folder.mkdir(parents=True, mode=0o700)
                names = []
                for index, (data, kind) in enumerate(zip(decoded, kinds)):
                    name = f"input-{index}.{kind}"
                    (folder / name).write_bytes(data)
                    (folder / name).chmod(0o600)
                    names.append(name)
                job = OcrJob(id=job_id, created_at=time.time(), status="queued", fingerprint=fingerprint,
                             content={"files": names, "rights_evidence": rights, "pages": [],
                                      "completed": 0, "total": None, "errors": []})
                session.add(job)
                session.commit()
                folder = None
                return view(job)
        finally:
            if folder is not None:
                shutil.rmtree(folder)
            lock.rmdir()

    @router.get("/{job_id}")
    def detail(job_id: str):
        with sessions()() as session:
            return view(find(session, job_id))

    @router.get("/{job_id}/files/{index}")
    def original(job_id: str, index: int):
        with sessions()() as session:
            job = find(session, job_id)
            if not 0 <= index < len(job.content["files"]):
                raise HTTPException(404, "Không có file.")
            return FileResponse(root() / "ocr" / job.id / job.content["files"][index],
                                filename=f"original-{index}", headers={"X-Content-Type-Options": "nosniff"})

    @router.get("/{job_id}/pages/{index}/image")
    def image(job_id: str, index: int):
        with sessions()() as session:
            job = find(session, job_id)
            pages = job.content["pages"]
            if not 0 <= index < len(pages) or not pages[index].get("image"):
                raise HTTPException(404, "Không có ảnh trang.")
            return FileResponse(root() / "ocr" / job.id / pages[index]["image"], media_type="image/png",
                                headers={"X-Content-Type-Options": "nosniff"})

    @router.post("/{job_id}/pages/{index}")
    def edit(job_id: str, index: int, body: EditBody):
        with sessions()() as session:
            job = find(session, job_id, True)
            content = json.loads(json.dumps(job.content))
            if job.status not in {"needs_review", "partial_failed"} or not 0 <= index < len(content["pages"]):
                raise HTTPException(409, "Trang chưa sẵn sàng để sửa.")
            page = content["pages"][index]
            if page["error"]:
                raise HTTPException(409, "Cần xử lý lỗi OCR bằng tác vụ mới trước khi xác nhận.")
            page.update(edited_text=body.text, confirmed=body.confirmed)
            if content.get("site_import"):
                content["site_import"].update(normalized_package=None, answer_verification="pending")
            job.content = content
            session.commit()
            return view(job)

    @router.get("/{job_id}/text")
    def txt(job_id: str):
        with sessions()() as session:
            job = find(session, job_id)
            if not job.content["pages"]:
                raise HTTPException(409, "Chưa có kết quả.")
            text = "\n\f\n".join(page["edited_text"] for page in job.content["pages"])
            return Response(text, media_type="text/plain; charset=utf-8",
                            headers={"Content-Disposition": 'attachment; filename="ocr.txt"'})

    @router.post("/{job_id}/review")
    def review(job_id: str):
        with sessions()() as session:
            job = find(session, job_id, True)
            if (job.status != "needs_review" or job.content.get("errors") or not job.content["pages"]
                    or any(page["error"] or not page["confirmed"] for page in job.content["pages"])):
                raise HTTPException(409, "Cần đối chiếu/xác nhận mọi trang và xử lý mọi lỗi.")
            job.status = "text_review"
            session.commit()
            return view(job)

    @router.post("/{job_id}/normalized")
    def normalized(job_id: str, body: NormalizedBody):
        from jsonschema.exceptions import ValidationError
        from worker.site_draft import normalize_draft
        with sessions()() as session:
            job = find(session, job_id, True)
            if job.status not in {"needs_review", "text_review"}:
                raise HTTPException(409, "Bản nháp chưa sẵn sàng chuẩn hóa.")
            try:
                job.content = normalize_draft(job.content, body.text, body.answer_reference,
                                              body.verification_notes)
            except (ValueError, KeyError, TypeError, ValidationError):
                raise HTTPException(422, "JSON chưa hợp lệ: kiểm tra mã đề, số câu A–D, đáp án, đoạn đọc, xác nhận trang và nguồn đối chiếu.") from None
            session.commit()
            return view(job)

    @router.post("/{job_id}/normalized/review")
    def normalized_review(job_id: str):
        with sessions()() as session:
            job = find(session, job_id, True)
            site = job.content.get("site_import", {})
            if not site.get("normalized_package") or site.get("answer_verification") != "admin_confirmed":
                raise HTTPException(409, "Cần lưu JSON hợp lệ và xác minh đáp án trước.")
            content = json.loads(json.dumps(job.content))
            if job.status not in {"needs_review", "text_review"} or content.get("errors") or any(
                    p["error"] or not p["confirmed"] for p in content["pages"]):
                raise HTTPException(409, "Cần xác nhận mọi trang và xử lý lỗi trước.")
            content["site_import"]["normalized_package"]["review"]["status"] = "needs_review"
            job.content = content
            session.commit()
            return view(job)

    @router.post("/{job_id}/publish", status_code=201)
    def publish_ocr(job_id: str, body: PublishOcrBody, admin: dict = Depends(authorize)):
        from jsonschema.exceptions import ValidationError
        from ..db.database import AdminAudit, ExamVersion
        from ..exams.importer import content_hash, validate_publication

        if body.source_kind not in {"original", "licensed", "permission_granted"}:
            raise HTTPException(422, "Loại quyền nguồn phải là original, licensed hoặc permission_granted.")
        with sessions()() as session:
            job = find(session, job_id, True)
            content = json.loads(json.dumps(job.content))
            site = content.get("site_import") or {}
            package = site.get("normalized_package")
            if not package or site.get("answer_verification") != "admin_confirmed":
                raise HTTPException(409, "Cần lưu JSON hợp lệ và xác minh đáp án trước khi xuất bản.")
            if job.status not in {"needs_review", "text_review"} or content.get("errors") or not content.get("pages") or any(
                    p["error"] or not p["confirmed"] for p in content["pages"]):
                raise HTTPException(409, "Cần xác nhận mọi trang OCR và xử lý hết lỗi trước khi xuất bản.")
            rights = (body.rights_evidence or content.get("rights_evidence") or package.get("source", {}).get("rights_evidence", "")).strip()
            if not rights:
                raise HTTPException(422, "Cần nhập căn cứ quyền sử dụng trước khi xuất bản.")
            notes = (site.get("verification_notes") or package.get("review", {}).get("notes", "")).strip()
            if not notes:
                raise HTTPException(422, "Cần có ghi chú đối chiếu trước khi xuất bản.")

            package = json.loads(json.dumps(package))
            package["source"]["kind"] = body.source_kind
            package["source"]["rights_status"] = "approved"
            package["source"]["rights_evidence"] = rights
            package["review"] = {
                "status": "approved",
                "reviewer": admin["email"],
                "reviewed_content_sha256": None,
                "notes": notes,
            }
            package["review"]["reviewed_content_sha256"] = content_hash(package)
            try:
                validate_publication(package)
                exam = package["exam"]
                existing = session.scalar(select(ExamVersion).where(
                    ExamVersion.exam_id == exam["id"], ExamVersion.version == exam["version"]))
                if existing:
                    if existing.content == package:
                        version_id = existing.id
                    else:
                        raise ValueError("Phiên bản đã xuất bản là bất biến; hãy tăng version.")
                else:
                    version_id = str(uuid4())
                    session.add(ExamVersion(id=version_id, exam_id=exam["id"], version=exam["version"],
                                            subject=exam["subject"], content=package))
            except (ValueError, KeyError, TypeError, ValidationError) as error:
                raise HTTPException(422, f"Không thể xuất bản: {error}") from None

            content["rights_evidence"] = rights
            content["site_import"]["normalized_package"] = package
            content["site_import"]["published_version_id"] = version_id
            job.content = content
            job.status = "published"
            session.add(AdminAudit(
                id=str(uuid4()),
                actor_id=admin["id"],
                actor_name=admin["name"],
                target_id=version_id,
                target_name=package["exam"]["id"][:255],
                action="publish_exam",
                reason=notes[:500],
                created_at=clock() if clock else time.time(),
            ))
            session.commit()
            return {
                "job": view(job),
                "version_id": version_id,
                "exam_id": package["exam"]["id"],
                "version": package["exam"]["version"],
                "title": package["exam"]["title"],
                "question_count": len(package["questions"]),
            }

    @router.post("/{job_id}/retry")
    def retry(job_id: str):
        queue = JobQueue(root())
        queue.jobs.mkdir(parents=True, exist_ok=True)
        lock = queue.jobs / ".enqueue-lock"
        try:
            lock.mkdir()
        except FileExistsError:
            raise HTTPException(409, "Hàng đợi đang bận.") from None
        try:
            with sessions()() as session:
                job = find(session, job_id, True)
                if job.status not in {"failed", "partial_failed"}:
                    raise HTTPException(409, "Chỉ thử lại tác vụ OCR lỗi.")
                active = len(list(session.scalars(select(OcrJob.id).where(OcrJob.status.in_(["queued", "running"])))))
                if active + sum(item["status"] in {"queued", "running"} for item in queue.list()) >= 20:
                    raise HTTPException(409, "Hàng đợi đầy.")
                job.status = "queued"
                session.commit()
                return view(job)
        finally:
            lock.rmdir()

    return router
