"""Admin-only crawl API; network and PDF work belongs to the separate worker."""

import os
import secrets
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from worker.admin_jobs import JobQueue, REPO, sources


class CrawlBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str = Field(min_length=1, max_length=128)
    command: Literal["discover", "ingest"] = "discover"
    rights_evidence: str = Field(min_length=10, max_length=4000)
    max_pages: int = Field(default=10, ge=1, le=20)
    exam_pdf: str | None = Field(default=None, max_length=2000)
    answer_pdf: str | None = Field(default=None, max_length=2000)
    expected_count: int | None = Field(default=None, ge=1, le=200)
    exam: dict | None = None


def admin_router():
    router = APIRouter()

    def authorize(request: Request):
        expected = os.environ.get("ADMIN_CRAWL_TOKEN", "")
        if len(expected) < 32:
            raise HTTPException(503, "Quản trị crawl chưa được cấu hình.")
        supplied = request.headers.get("authorization", "")
        if not secrets.compare_digest(supplied.encode(), f"Bearer {expected}".encode()):
            raise HTTPException(401, "Cần khóa quản trị hợp lệ.")

    def queue():
        return JobQueue(Path(os.environ.get("IMPORT_DATA_ROOT", str(REPO / "data"))))

    @router.get("/admin/crawl", response_class=HTMLResponse)
    def page():
        return (Path(__file__).with_name("admin_crawl.html")).read_text(encoding="utf-8")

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
            raise HTTPException(422, "Kiểm tra nguồn, quyền sử dụng, host PDF và metadata đề.") from None

    @router.get("/api/admin/crawl/jobs/{job_id}", dependencies=[Depends(authorize)])
    def detail(job_id: str):
        job = queue().get(job_id)
        if job is None:
            raise HTTPException(404, "Không tìm thấy tác vụ.")
        return job

    return router
