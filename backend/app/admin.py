"""Admin-only crawl API; network and PDF work belongs to the separate worker."""

import os
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from worker.admin_jobs import JobQueue, REPO, sources
from .auth import SESSION_COOKIE, require_admin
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


def crawl_html(*, embedded=False):
    html = (Path(__file__).with_name("admin_crawl.html")).read_text(encoding="utf-8")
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
            require_admin(session, request, clock())
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            if request.headers.get("origin") != os.environ.get("APP_ORIGIN", "http://127.0.0.1:5173"):
                raise HTTPException(403, "Nguồn yêu cầu không hợp lệ.")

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

    router.include_router(ocr_router(sessions, authorize))
    return router
