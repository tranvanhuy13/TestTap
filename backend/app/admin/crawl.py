"""Admin-only crawl API; network and PDF work belongs to the separate worker."""

import os
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from worker.admin_jobs import JobQueue, REPO, sources
from ..core.auth import SESSION_COOKIE, require_admin
from .ocr import ocr_router


class CrawlBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str = Field(min_length=1, max_length=128)
    command: Literal["discover", "ingest", "site_import"] = "discover"
    rights_evidence: str = Field(default="", max_length=4000)
    page_url: str = Field(min_length=1, max_length=2000)
    max_pages: int = Field(default=1, ge=1, le=1)
    ingest_mode: Literal["pdf_pair", "pdf_bundled", "pdf_plus_xlsx"] = "pdf_pair"
    subject_filter: Literal["english", "math", "physics", "chemistry", "biology", "history", "geography"] | None = None
    exam_pdf: str | None = Field(default=None, max_length=2000)
    answer_pdf: str | None = Field(default=None, max_length=2000)
    expected_count: int | None = Field(default=None, ge=1, le=200)
    exam: dict | None = None


class PublishPackageBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=2, max_length=4_000_000)
    rights_evidence: str = Field(default="", max_length=4000)
    review_notes: str = Field(default="", max_length=4000)
    confirmed_review: bool = True


class ImportDraftBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=2, max_length=8_000_000)


class AnalyzeUrlBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=1, max_length=2000)
    subject: Literal["", "english", "math", "physics", "chemistry", "biology", "history", "geography"] = ""
    exam_code: str = Field(default="", max_length=32)
    async_mode: bool = False


class AnalyzeChunkBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["exam", "answer"]
    file_index: int = Field(ge=0, le=9)
    chunk_index: int = Field(ge=0, le=100)
    data: str = Field(min_length=1, max_length=1_100_000)


class AnalyzeSessionStartBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(default="", max_length=255)
    subject: Literal["", "english", "math", "physics", "chemistry", "biology", "history", "geography"] = ""
    exam_code: str = Field(default="", max_length=32)
    duration_seconds: int | None = Field(default=None, ge=60, le=14400)
    offline_mode: bool = False


class CrawlAssetUploadBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(default="", max_length=64)
    kind: Literal["figure", "graph", "circuit", "structure", "table"] = "figure"
    mime: Literal["image/png", "image/jpeg", "image/webp", "image/svg+xml"]
    data_base64: str = Field(min_length=1, max_length=1_300_000)
    alt: str = Field(default="Hình minh họa câu hỏi", min_length=1, max_length=200)
    caption: str = Field(default="", max_length=240)


def crawl_html(*, embedded=False):
    html = ((Path(__file__).resolve().parent / "templates" / "admin_crawl.html")).read_text(encoding="utf-8")
    if embedded:
        # React owns the outer header and heading. Preserve every crawl/OCR
        # control and script instead of maintaining a second implementation.
        html = html.replace("</style>", """
header, #account-dialog, main > .eyebrow, main > h1,
main > a[href="/"], main > .muted, #admin-session{display:none!important}
:root{background:#fff}main{max-width:none;margin:0;padding:0}
.workspace-tabs{margin-top:0}
</style>""", 1)
        html = html.replace('<a href="/login?', '<a target="_parent" href="/login?')
        html = html.replace('<a href="/">', '<a target="_parent" href="/">')
    return html


def admin_router(sessions, clock):
    router = APIRouter()

    def authorize(request: Request):
        if not request.cookies.get(SESSION_COOKIE):
            raise HTTPException(401, "Vui lòng đăng nhập để sử dụng chức năng này.")
        with sessions()() as session:
            admin_user = require_admin(session, request, clock())
            identity = {"id": admin_user.id, "name": admin_user.name, "email": admin_user.email}
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            if request.headers.get("origin") != os.environ.get("APP_ORIGIN", "http://127.0.0.1:5173"):
                raise HTTPException(403, "Nguồn yêu cầu không hợp lệ.")
        return identity

    def queue():
        return JobQueue(Path(os.environ.get("IMPORT_DATA_ROOT", str(REPO / "data"))), factory=sessions())

    @router.get("/admin/crawl", response_class=HTMLResponse)
    @router.get("/api/admin/crawl/workspace", response_class=HTMLResponse)
    def page(request: Request):
        try:
            authorize(request)
        except HTTPException as error:
            # Public, static denial view; never render private forms/job data.
            title = "Đăng nhập để tiếp tục" if error.status_code == 401 else "Không có quyền quản trị"
            action = '<a target="_parent" href="/login?next=/admin/crawl">Đăng nhập bằng Google</a>' if error.status_code == 401 else ''
            return HTMLResponse(
                '<!doctype html><html lang="vi"><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                f'<title>{title} — TestTap</title>'
                '<style>body{margin:0;background:#f6f8f6;color:#202923;font:16px system-ui}'
                'main{max-width:560px;margin:12vh auto;padding:32px;background:white;border:1px solid #e2e7e3;border-radius:12px}'
                'p{line-height:1.7}a{display:inline-block;padding:14px;color:#0b6b50}'
                'a:focus-visible{outline:3px solid #0b6b50}@media(max-width:640px){main{margin:24px 16px;padding:24px}}</style>'
                f'<main id="main"><h1>{title}</h1><p>Công cụ crawl chỉ dành cho quản trị viên.</p>'
                f'{action}<a target="_parent" href="/">Về thư viện đề</a></main></html>',
                status_code=error.status_code, headers={"Cache-Control": "private, no-store"})
        return HTMLResponse(crawl_html(embedded=request.url.path == "/api/admin/crawl/workspace"),
                            headers={"Cache-Control": "private, no-store"})

    @router.get("/api/admin/crawl/sources", dependencies=[Depends(authorize)])
    def catalog():
        return list(sources().values())

    @router.get("/api/admin/crawl/jobs", dependencies=[Depends(authorize)])
    def jobs():
        return queue().list()[:100]

    @router.post("/api/admin/crawl/jobs", status_code=202, dependencies=[Depends(authorize)])
    def create(body: CrawlBody):
        try:
            return queue().enqueue(body.model_dump())
        except (ValueError, KeyError, TypeError):
            raise HTTPException(422, "Kiểm tra nguồn, URL được hỗ trợ, host PDF và metadata đề.") from None

    @router.get("/api/admin/crawl/jobs/{job_id}", dependencies=[Depends(authorize)])
    def detail(job_id: str):
        job = queue().get(job_id)
        if job is None:
            raise HTTPException(404, "Không tìm thấy tác vụ.")
        return job

    @router.post("/api/admin/crawl/jobs/{job_id}/retry", dependencies=[Depends(authorize)])
    def retry(job_id: str):
        job = queue().get(job_id)
        if job is None:
            raise HTTPException(404, "Không tìm thấy tác vụ.")
        if job["status"] not in {"failed", "partial_failed"}:
            raise HTTPException(409, "Chỉ thử lại tác vụ đã thất bại.")
        try:
            return queue().enqueue(job["request"])
        except ValueError:
            raise HTTPException(409, "Hàng đợi đang bận hoặc đầy.") from None

    @router.get("/api/admin/crawl/capabilities", dependencies=[Depends(authorize)])
    def crawl_capabilities():
        from worker.gemini_vision import gemini_model_name, gemini_model_waterfall, is_gemini_configured
        from worker.layout_ocr import local_ocr_capabilities
        from worker.rich_ocr_bridge import RICH_OCR_ENGINE_LABEL, is_rich_ocr_available
        rich_ocr = is_rich_ocr_available()
        return {
            "vision_ai_enabled": is_gemini_configured(),
            "vision_model": gemini_model_name(),
            "vision_fallback_models": gemini_model_waterfall(),
            "rich_offline_ocr_enabled": rich_ocr,
            "rich_offline_ocr_engine": RICH_OCR_ENGINE_LABEL if rich_ocr else "",
            "local_layout_ocr": local_ocr_capabilities(),
            "local_draft_import_supported": True,
            "docx_supported": True,
            "xlsx_supported": True,
        }

    @router.get("/api/admin/crawl/supported-urls", dependencies=[Depends(authorize)])
    def supported_urls():
        from worker.exam_builder import profile_subjects, supported_url_profiles
        return [
            {
                "id": p["id"],
                "name": p["name"],
                "trust_tier": p.get("trust_tier", "official_news"),
                "adapter": p.get("domain_adapter") or p.get("adapter", ""),
                "subjects": profile_subjects(p),
                "default_ingest_mode": p.get("default_ingest_mode", "article_images"),
                "allowed_hosts": p.get("allowed_hosts", []),
                "seed_urls": p.get("seed_urls", []),
                "exam_spec": p.get("exam_spec"),
                "notes": p.get("notes", ""),
            }
            for p in supported_url_profiles()
        ]

    def materialize_preview_assets(result: dict) -> dict:
        """Persist extracted figure assets in ExamAsset so preview & publish payloads stay compact (< 1 MB)."""
        from ..core.assets import prepare_asset, store_asset
        from ..db.database import ExamAsset

        pkg = result.get("package") if isinstance(result, dict) else None
        raw_assets = pkg.get("assets") if isinstance(pkg, dict) else None
        if not raw_assets:
            return result
        stored_metas = []
        with sessions().begin() as session:
            for asset in raw_assets:
                meta, raw_bytes = prepare_asset(asset)
                store_asset(session, ExamAsset, meta, raw_bytes)
                stored_metas.append(meta)
        pkg["assets"] = stored_metas
        return result

    def build_portable_package(raw_package: dict) -> dict:
        """Build a self-contained schema-valid exam package (inlining stored ExamAsset bytes) for Local <-> Prod sync."""
        import base64
        import copy
        from sqlalchemy import select
        from ..db.database import ExamAsset

        pkg = copy.deepcopy(raw_package)
        pkg["review"] = {
            "status": "needs_review",
            "reviewer": None,
            "reviewed_content_sha256": None,
            "notes": "Xuất gói đề JSON để đồng bộ giữa các môi trường TestTap.",
        }
        raw_assets = pkg.get("assets") or []
        if raw_assets:
            sha_list = [
                str(a.get("sha256") or "").strip()
                for a in raw_assets
                if isinstance(a, dict) and a.get("sha256") and not a.get("svg") and not a.get("data_base64")
            ]
            by_sha = {}
            if sha_list:
                with sessions()() as session:
                    rows = session.scalars(select(ExamAsset).where(ExamAsset.sha256.in_(sha_list))).all()
                    by_sha = {row.sha256: row for row in rows}
            portable_assets = []
            for asset in raw_assets:
                if not isinstance(asset, dict):
                    continue
                item = dict(asset)
                sha = str(item.get("sha256") or "").strip()
                if sha and not item.get("svg") and not item.get("data_base64") and sha in by_sha:
                    row = by_sha[sha]
                    if row.mime_type == "image/svg+xml":
                        item["svg"] = row.content.decode("utf-8")
                    else:
                        item["data_base64"] = base64.b64encode(row.content).decode("ascii")
                    item.pop("url", None)
                    item.pop("sha256", None)
                    item.pop("size_bytes", None)
                portable_assets.append(item)
            pkg["assets"] = portable_assets
        return pkg

    def analyze_store():
        from .analyze_tasks import AnalyzeStore
        return AnalyzeStore(
            Path(os.environ.get("IMPORT_DATA_ROOT", str(REPO / "data"))),
            post_process=materialize_preview_assets,
        )

    @router.post("/api/admin/crawl/assets", status_code=201, dependencies=[Depends(authorize)])
    def upload_crawl_asset(body: CrawlAssetUploadBody):
        from uuid import uuid4
        from ..core.assets import prepare_asset, store_asset
        from ..db.database import ExamAsset

        asset_id = body.id.strip() or f"fig_{uuid4().hex[:10]}"
        payload = {
            "id": asset_id,
            "kind": body.kind,
            "mime": body.mime,
            "data_base64": body.data_base64,
            "alt": body.alt.strip() or "Hình minh họa câu hỏi",
        }
        if body.caption.strip():
            payload["caption"] = body.caption.strip()
        try:
            meta, raw_bytes = prepare_asset(payload)
            with sessions().begin() as session:
                store_asset(session, ExamAsset, meta, raw_bytes)
            return meta
        except ValueError as error:
            raise HTTPException(422, str(error)) from None

    @router.post("/api/admin/crawl/analyze-url", dependencies=[Depends(authorize)])
    def analyze_url_endpoint(body: AnalyzeUrlBody):
        from fastapi.responses import JSONResponse
        from worker.exam_builder import analyze_from_url
        try:
            if body.async_mode:
                task = analyze_store().start_url_task(body.url, subject=body.subject, exam_code=body.exam_code)
                return JSONResponse(status_code=202, content=task)
            return materialize_preview_assets(analyze_from_url(body.url, subject=body.subject, exam_code=body.exam_code))
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        except Exception as error:
            raise HTTPException(502, f"Không thể crawl hoặc OCR từ URL ({type(error).__name__}).") from None

    @router.post("/api/admin/crawl/analyze-sessions", status_code=201, dependencies=[Depends(authorize)])
    def create_analyze_session():
        return analyze_store().create_session()

    @router.post("/api/admin/crawl/analyze-sessions/{session_id}/chunks", dependencies=[Depends(authorize)])
    def upload_analyze_chunk(session_id: str, body: AnalyzeChunkBody):
        try:
            return analyze_store().append_chunk(
                session_id,
                role=body.role,
                file_index=body.file_index,
                chunk_index=body.chunk_index,
                data_b64=body.data,
            )
        except LookupError as error:
            raise HTTPException(404, str(error)) from None
        except ValueError as error:
            raise HTTPException(422, str(error)) from None

    @router.post("/api/admin/crawl/analyze-sessions/{session_id}/start", status_code=202, dependencies=[Depends(authorize)])
    def start_analyze_session(session_id: str, body: AnalyzeSessionStartBody):
        try:
            return analyze_store().start_session_task(
                session_id,
                title=body.title,
                subject=body.subject or "english",
                exam_code=body.exam_code,
                duration_seconds=body.duration_seconds,
                offline_mode=body.offline_mode,
            )
        except LookupError as error:
            raise HTTPException(404, str(error)) from None
        except ValueError as error:
            raise HTTPException(422, str(error)) from None

    @router.get("/api/admin/crawl/analyze-tasks/{task_id}", dependencies=[Depends(authorize)])
    def get_analyze_task(task_id: str):
        task = analyze_store().get_task(task_id)
        if task is None:
            raise HTTPException(404, "Không tìm thấy tác vụ phân tích hoặc tác vụ đã hết hạn.")
        return task

    @router.post("/api/admin/crawl/analyze-images", dependencies=[Depends(authorize)])
    async def analyze_images_endpoint(request: Request):
        import base64
        import json
        from fastapi.responses import JSONResponse
        from worker.exam_builder import analyze_from_uploads

        payload = bytearray()
        async for chunk in request.stream():
            payload.extend(chunk)
            if len(payload) > 70 * 1024 * 1024:
                raise HTTPException(413, "Yêu cầu vượt 70 MiB truyền tải.")
        try:
            body = json.loads(payload)
            raw_exam = body.get("exam_files") or []
            raw_ans = body.get("answer_files") or []
            if not isinstance(raw_exam, list) or not isinstance(raw_ans, list) or not raw_exam:
                raise ValueError("Cần tải lên ít nhất 1 ảnh chụp trang đề thi.")
            exam_blobs = [base64.b64decode(item["data"], validate=True) for item in raw_exam]
            answer_blobs = [base64.b64decode(item["data"], validate=True) for item in raw_ans]
            duration = body.get("duration_seconds")
            duration_int = int(duration) if duration not in (None, "") else None
            subject = str(body.get("subject") or "english")
            if body.get("async_mode"):
                task = analyze_store().start_uploads_task(
                    exam_blobs,
                    answer_blobs,
                    title=str(body.get("title") or ""),
                    subject=subject,
                    exam_code=str(body.get("exam_code") or ""),
                    duration_seconds=duration_int,
                )
                return JSONResponse(status_code=202, content=task)
            return materialize_preview_assets(analyze_from_uploads(
                exam_blobs,
                answer_blobs,
                title=str(body.get("title") or ""),
                subject=subject,
                exam_code=str(body.get("exam_code") or ""),
                duration_seconds=duration_int,
            ))
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        except (KeyError, TypeError):
            raise HTTPException(422, "Dữ liệu ảnh base64 không hợp lệ.") from None
        except Exception as error:
            raise HTTPException(500, f"Không thể phân tích ảnh ({type(error).__name__}).") from None

    @router.post("/api/admin/crawl/import-draft", dependencies=[Depends(authorize)])
    def import_local_draft(body: ImportDraftBody):
        import json
        from jsonschema.exceptions import ValidationError
        from worker.exam_builder import summarize_imported_draft_package

        try:
            raw_package = json.loads(body.text)
            result = summarize_imported_draft_package(raw_package)
            return materialize_preview_assets(result)
        except (ValueError, KeyError, TypeError, ValidationError) as error:
            raise HTTPException(422, f"Bản nháp JSON không hợp lệ: {error}") from None

    @router.post("/api/admin/crawl/export-package", dependencies=[Depends(authorize)])
    def export_preview_package(body: ImportDraftBody):
        import json
        import re
        from jsonschema.exceptions import ValidationError
        from worker.exam_builder import summarize_imported_draft_package

        try:
            raw_package = json.loads(body.text)
            portable = build_portable_package(raw_package)
            summarized = summarize_imported_draft_package(portable)
        except (ValueError, KeyError, TypeError, ValidationError) as error:
            raise HTTPException(422, f"Gói đề JSON không hợp lệ để xuất: {error}") from None
        exam = summarized["package"]["exam"]
        slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", str(exam.get("id") or "exam-draft")).strip("-")[:80] or "exam-draft"
        return {
            "filename": f"{slug}.json",
            "package": summarized["package"],
        }

    @router.get("/api/admin/crawl/published-exams", dependencies=[Depends(authorize)])
    def list_published_exams():
        from sqlalchemy import select
        from ..db.database import ExamVersion, WithdrawnExam

        with sessions()() as session:
            withdrawn = set(session.scalars(select(WithdrawnExam.exam_id)).all())
            rows = session.scalars(select(ExamVersion).order_by(ExamVersion.exam_id.asc(), ExamVersion.version.desc())).all()
        latest_by_id = {}
        for row in rows:
            if row.exam_id in withdrawn or row.exam_id in latest_by_id:
                continue
            exam_meta = (row.content or {}).get("exam") or {}
            latest_by_id[row.exam_id] = {
                "id": row.exam_id,
                "version": row.version,
                "title": str(exam_meta.get("title") or row.exam_id),
                "subject": str(exam_meta.get("subject") or row.subject or "english"),
                "exam_code": str(exam_meta.get("exam_code") or ""),
                "question_count": len((row.content or {}).get("questions") or []),
            }
        return list(latest_by_id.values())

    @router.get("/api/admin/crawl/published-exams/{exam_id}/export", dependencies=[Depends(authorize)])
    def export_published_exam(exam_id: str):
        import re
        from sqlalchemy import select
        from ..db.database import ExamVersion

        with sessions()() as session:
            row = session.scalars(
                select(ExamVersion)
                .where(ExamVersion.exam_id == exam_id)
                .order_by(ExamVersion.version.desc())
                .limit(1)
            ).first()
        if row is None:
            raise HTTPException(404, "Không tìm thấy đề thi đã xuất bản.")
        portable = build_portable_package(row.content)
        slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", f"{row.exam_id}-v{row.version}").strip("-")[:80] or "exam-export"
        return {
            "filename": f"{slug}.json",
            "package": portable,
        }

    @router.post("/api/admin/crawl/publish", status_code=201)
    def publish_direct(body: PublishPackageBody, admin: dict = Depends(authorize)):
        import json
        from uuid import uuid4
        from jsonschema.exceptions import ValidationError
        from ..db.database import AdminAudit
        from ..exams.importer import content_hash, publish

        if not body.confirmed_review:
            raise HTTPException(422, "Cần xác nhận đã xem trước đề thi trước khi xuất bản.")
        rights = body.rights_evidence.strip() or "Quản trị viên xác nhận trực tiếp trên /admin/crawl."
        notes = body.review_notes.strip() or "Đã xem trước và xuất bản trực tiếp bởi quản trị viên."
        try:
            package = json.loads(body.text)
            if not isinstance(package, dict) or not isinstance(package.get("source"), dict):
                raise ValueError("JSON đề thi thiếu thông tin nguồn.")
            package["source"]["rights_status"] = "approved"
            package["source"]["rights_evidence"] = rights
            package["review"] = {
                "status": "approved",
                "reviewer": admin["email"],
                "reviewed_content_sha256": None,
                "notes": notes,
            }
            package["review"]["reviewed_content_sha256"] = content_hash(package)
            version_id = publish(sessions(), package)
        except (ValueError, KeyError, TypeError, ValidationError) as error:
            raise HTTPException(422, f"Không thể xuất bản: {error}") from None

        with sessions().begin() as session:
            session.add(AdminAudit(
                id=str(uuid4()),
                actor_id=admin["id"],
                actor_name=admin["name"],
                target_id=version_id,
                target_name=package["exam"]["id"][:255],
                action="publish_exam",
                reason=notes[:500],
                created_at=clock(),
            ))
        return {
            "version_id": version_id,
            "exam_id": package["exam"]["id"],
            "version": package["exam"]["version"],
            "title": package["exam"]["title"],
            "question_count": len(package["questions"]),
        }

    router.include_router(ocr_router(sessions, authorize, clock))
    return router
