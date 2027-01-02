"""Per-question issue reporting from submitted attempt reviews and admin triage."""
from datetime import datetime, timezone
import hashlib
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, case, desc, func, or_, select

from ..core.auth import current_user, require_admin
from ..db.database import Attempt, ExamVersion, QuestionReport, User
from ..exams.quick_practice import attempt_content

REPORT_REASONS = frozenset({
    "wrong_answer",
    "typo_or_formula",
    "unclear_explanation",
    "broken_image",
    "other",
})
REPORT_STATUSES = frozenset({"open", "resolved", "dismissed"})
MAX_DETAIL_LENGTH = 500


def _iso(value: float) -> str:
    return datetime.fromtimestamp(value, timezone.utc).isoformat().replace("+00:00", "Z")


def _owner_hash(request: Request) -> str | None:
    token = request.cookies.get("testtap_session", "")
    return hashlib.sha256(token.encode()).hexdigest() if token else None


def _owned_submitted_attempt(session, attempt_id: str, request: Request, now: float):
    user = current_user(session, request, now)
    guest_hash = _owner_hash(request)
    if user is None and guest_hash is None:
        raise HTTPException(404, "Không tìm thấy lượt làm bài.")
    conditions = []
    if guest_hash is not None:
        conditions.append(and_(Attempt.user_id.is_(None), Attempt.owner_hash == guest_hash))
    if user is not None:
        conditions.append(Attempt.user_id == user.id)
    permission = or_(*conditions) if len(conditions) > 1 else conditions[0]
    attempt = session.scalar(
        select(Attempt).where(Attempt.id == attempt_id, permission).with_for_update()
    )
    if attempt is None:
        raise HTTPException(404, "Không tìm thấy lượt làm bài.")
    if attempt.result is None:
        raise HTTPException(409, "Bài chưa nộp. Chưa thể báo lỗi câu hỏi.")
    return attempt, user


def _validate_detail(detail: str | None) -> str | None:
    if detail is None:
        return None
    trimmed = detail.strip()
    if not trimmed:
        return None
    if len(trimmed) > MAX_DETAIL_LENGTH:
        raise HTTPException(422, f"Ghi chú chi tiết không được vượt quá {MAX_DETAIL_LENGTH} ký tự.")
    return trimmed


class QuestionReportBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attemptId: str = Field(min_length=1, max_length=36)
    questionId: str = Field(min_length=1, max_length=128)
    questionNumber: int | None = Field(default=None, ge=1, le=500, strict=True)
    reason: Literal[
        "wrong_answer",
        "typo_or_formula",
        "unclear_explanation",
        "broken_image",
        "other",
    ]
    detail: str | None = Field(default=None, max_length=1000)


class QuestionReportStatusBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["open", "resolved", "dismissed"]


def question_reports_router(sessions, clock) -> APIRouter:
    router = APIRouter()

    @router.post("/api/question-reports", status_code=201)
    def create_question_report(body: QuestionReportBody, request: Request):
        cleaned_detail = _validate_detail(body.detail)
        now = clock()
        with sessions().begin() as session:
            attempt, user = _owned_submitted_attempt(session, body.attemptId, request, now)
            version = session.get(ExamVersion, attempt.version_id)
            if version is None:
                raise HTTPException(404, "Không tìm thấy đề thi của lượt làm bài.")
            questions = attempt_content(attempt, version)["questions"]
            question_index = next(
                (index for index, item in enumerate(questions) if item["id"] == body.questionId),
                None,
            )
            if question_index is None:
                raise HTTPException(400, "Câu hỏi không thuộc lượt làm bài này.")

            existing = session.scalar(
                select(QuestionReport).where(
                    QuestionReport.attempt_id == attempt.id,
                    QuestionReport.question_id == body.questionId,
                )
            )
            if existing is not None:
                return JSONResponse(
                    {
                        "id": existing.id,
                        "saved": True,
                        "alreadyReported": True,
                        "status": existing.status,
                    },
                    status_code=200,
                )

            record = QuestionReport(
                id=str(uuid4()),
                attempt_id=attempt.id,
                exam_version_id=attempt.version_id,
                question_id=body.questionId,
                question_number=question_index + 1,
                reason=body.reason,
                detail=cleaned_detail,
                user_id=user.id if user else None,
                guest_session_hash=None if user else attempt.owner_hash,
                status="open",
                created_at=now,
            )
            session.add(record)
            return {
                "id": record.id,
                "saved": True,
                "alreadyReported": False,
                "status": record.status,
            }

    @router.get("/api/admin/question-reports")
    def admin_question_reports_list(
        request: Request,
        offset: int = Query(default=0, ge=0, le=1_000_000),
        limit: int = Query(default=20, ge=1, le=100),
        status: Literal["", "open", "resolved", "dismissed"] = "",
    ):
        now = clock()
        with sessions()() as session:
            require_admin(session, request, now)
            totals = session.execute(
                select(
                    func.count(QuestionReport.id),
                    func.sum(case((QuestionReport.status == "open", 1), else_=0)),
                    func.sum(case((QuestionReport.status == "resolved", 1), else_=0)),
                    func.sum(case((QuestionReport.status == "dismissed", 1), else_=0)),
                ).select_from(QuestionReport)
            ).one()
            all_count, open_count, resolved_count, dismissed_count = (int(v or 0) for v in totals)

            where = [QuestionReport.status == status] if status else []
            total = int(
                session.scalar(select(func.count()).select_from(QuestionReport).where(*where)) or 0
            )
            rows = session.execute(
                select(QuestionReport, User, ExamVersion)
                .outerjoin(User, User.id == QuestionReport.user_id)
                .outerjoin(ExamVersion, ExamVersion.id == QuestionReport.exam_version_id)
                .where(*where)
                .order_by(desc(QuestionReport.created_at), desc(QuestionReport.id))
                .offset(offset)
                .limit(limit)
            ).all()

            items = []
            for report, user_row, version_row in rows:
                exam_id = version_row.exam_id if version_row is not None else None
                exam_title = report.exam_version_id
                if version_row is not None:
                    content = version_row.content if isinstance(version_row.content, dict) else {}
                    exam_title = content.get("exam", {}).get("title") or version_row.exam_id
                items.append({
                    "id": report.id,
                    "attemptId": report.attempt_id,
                    "examVersionId": report.exam_version_id,
                    "examId": exam_id,
                    "examTitle": exam_title,
                    "questionId": report.question_id,
                    "questionNumber": report.question_number,
                    "reason": report.reason,
                    "detail": report.detail,
                    "status": report.status,
                    "user": (
                        {"id": user_row.id, "name": user_row.name, "email": user_row.email}
                        if user_row is not None
                        else None
                    ),
                    "isGuest": user_row is None,
                    "createdAt": _iso(report.created_at),
                })

            return {
                "items": items,
                "total": total,
                "offset": offset,
                "limit": limit,
                "summary": {
                    "total": all_count,
                    "open": open_count,
                    "resolved": resolved_count,
                    "dismissed": dismissed_count,
                },
            }

    @router.patch("/api/admin/question-reports/{report_id}")
    def admin_update_question_report_status(
        report_id: str,
        body: QuestionReportStatusBody,
        request: Request,
    ):
        now = clock()
        with sessions().begin() as session:
            require_admin(session, request, now)
            report = session.scalar(
                select(QuestionReport).where(QuestionReport.id == report_id).with_for_update()
            )
            if report is None:
                raise HTTPException(404, "Không tìm thấy báo lỗi câu hỏi.")
            report.status = body.status
            return {
                "id": report.id,
                "status": report.status,
                "updated": True,
            }

    return router
