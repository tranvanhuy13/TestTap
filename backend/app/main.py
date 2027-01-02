import hashlib
import json
import logging
import os
import re
import secrets
import time
from uuid import uuid4
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, and_, or_, func, text

from .core.auth import register_auth, current_user, require_user

from .db.database import Attempt, Base, ExamAsset, ExamVersion, database
from .exams.catalog import listed_exam
from .exams.service import grade, public_attempt, public_exam
from .core.subjects import list_subjects, normalize_subject
from .exams.quick_practice import attempt_content, capabilities, configure, practice_options
from .admin.crawl import admin_router
from .admin.management import admin_management_router
from .core.operations import RequestLimiter
from .learner.statistics import account_results, summarize
from .learner.topic_analytics import enrich_weak_area_recommendations
from .learner.study_rhythm import rhythm_router
from .exams.discovery import discovery_router
from .exams.wrong_questions import wrong_questions_router
from .exams.study_mode import study_mode_router
from .learner.feedback import feedback_router
from .learner.question_reports import question_reports_router

LOG = logging.getLogger('uvicorn.error.testtap')


class StartBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    examId: str = Field(min_length=1, max_length=128)
    mode: Literal["full", "quick"] = "full"
    durationMinutes: Literal[10, 15, 20, 30] | None = None
    shuffleQuestions: bool | None = Field(default=None, strict=True)
    shuffleOptions: bool | None = Field(default=None, strict=True)
    expectedVersion: int | None = Field(default=None, ge=1, strict=True)


class AnswerBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    questionId: str = Field(min_length=1, max_length=128)
    optionId: str = Field(min_length=1, max_length=128)


def create_app(factory=None, clock=time.time, secure_cookie=True, limiter=None):
    app = FastAPI(title="TestTap API")
    limiter = limiter or RequestLimiter()

    def sessions():
        # Lazy connection: importing the app does not connect or modify schema.
        nonlocal factory
        if factory is None:
            _, factory = database()
        return factory

    app.include_router(admin_router(sessions, clock))
    app.include_router(admin_management_router(sessions, clock))
    app.include_router(rhythm_router(sessions, clock))
    app.include_router(feedback_router(sessions, clock))
    app.include_router(question_reports_router(sessions, clock))
    app.include_router(wrong_questions_router(sessions, clock, secure_cookie))
    app.include_router(study_mode_router(sessions, clock, secure_cookie))
    # Register the literal /exams/popular before the generic /exams/{exam_id}.
    app.include_router(discovery_router(sessions, clock))
    register_auth(app, sessions, clock, secure_cookie)

    @app.exception_handler(HTTPException)
    async def http_error(request, error):
        return JSONResponse({"message": error.detail}, status_code=error.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, error):
        return JSONResponse({"message": "Dữ liệu không hợp lệ."}, status_code=422)

    @app.middleware("http")
    async def protect(request: Request, call_next):
        if request.method in {"POST", "PUT", "DELETE", "PATCH"}:
            origin = request.headers.get("origin")
            allowed = os.environ.get("APP_ORIGIN", "http://127.0.0.1:5173")
            if origin and origin != allowed:
                return JSONResponse({"message": "Nguồn yêu cầu không hợp lệ."}, status_code=403)
            if request.headers.get("sec-fetch-site") == "cross-site":
                return JSONResponse({"message": "Nguồn yêu cầu không hợp lệ."}, status_code=403)
        retry = limiter.retry_after(request.method, request.url.path,
                                    request.client.host if request.client else 'unknown')
        if retry:
            LOG.warning(json.dumps({'event': 'rate_limited', 'method': request.method, 'status': 429}))
            return JSONResponse({'message': 'Quá nhiều yêu cầu. Vui lòng thử lại sau.'}, status_code=429,
                                headers={'Retry-After': str(retry), 'Cache-Control': 'no-store'})
        response = await call_next(request)
        if not request.url.path.startswith("/api/assets/"):
            response.headers["Cache-Control"] = "no-store"
        # Log only the declared route template, method and status, never URL/query/headers/body.
        route = getattr(request.scope.get('route'), 'path', 'unmatched')
        LOG.info(json.dumps({'event': 'request', 'method': request.method,
                             'route': route, 'status': response.status_code}))
        return response

    @app.get('/api/health/live')
    def live():
        return {'status': 'alive'}

    @app.get('/api/health/ready')
    def ready():
        checking = 'connection'
        try:
            with sessions()() as session:
                session.execute(text('SELECT 1'))
                # A reachable but empty/outdated database must not pass readiness.
                for table in Base.metadata.sorted_tables:
                    checking = table.name
                    session.execute(select(*table.columns).limit(0))
        except Exception as error:
            # Log only table name and exception type; never log URL, credentials or data.
            LOG.warning(json.dumps({
                'event': 'readiness_unavailable',
                'table': checking,
                'errorType': type(error).__name__,
            }))
            return JSONResponse({'status': 'unavailable'}, status_code=503)
        return {'status': 'ready'}

    def owner(request):
        token = request.cookies.get("testtap_session", "")
        return hashlib.sha256(token.encode()).hexdigest() if token else None

    def owned(session, attempt_id, request):
        user = current_user(session, request, clock())
        guest = and_(Attempt.user_id.is_(None), Attempt.owner_hash == owner(request))
        permission = or_(guest, Attempt.user_id == user.id) if user else guest
        attempt = session.scalar(select(Attempt).where(
            Attempt.id == attempt_id, permission).with_for_update())
        if attempt is None:
            raise HTTPException(404, "Không tìm thấy lượt làm bài.")
        version = session.get(ExamVersion, attempt.version_id)
        if clock() >= attempt.ends_at:
            grade(attempt, version, clock())
        return attempt, version

    @app.get("/api/meta/subjects")
    def subjects():
        return list_subjects()

    @app.get("/api/assets/{sha256}")
    def asset(sha256: str):
        if not re.fullmatch(r"[a-f0-9]{64}", sha256):
            raise HTTPException(404, "Không tìm thấy tài nguyên.")
        with sessions()() as session:
            item = session.get(ExamAsset, sha256)
            if item is None:
                raise HTTPException(404, "Không tìm thấy tài nguyên.")
            headers = {
                "Cache-Control": "public, max-age=31536000, immutable",
                "X-Content-Type-Options": "nosniff",
            }
            if item.mime_type == "image/svg+xml":
                headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
            return Response(content=item.content, media_type=item.mime_type, headers=headers)

    @app.get("/api/exams")
    def exams(subject: str | None = None, exam_format: str | None = None, topic: str | None = None):
        with sessions()() as session:
            latest_sub = (
                select(ExamVersion.exam_id, func.max(ExamVersion.version).label("version"))
                .where(listed_exam())
                .group_by(ExamVersion.exam_id)
                .subquery()
            )
            query = (
                select(ExamVersion)
                .join(latest_sub, and_(
                    ExamVersion.exam_id == latest_sub.c.exam_id,
                    ExamVersion.version == latest_sub.c.version,
                ))
                .order_by(ExamVersion.exam_id.asc())
            )
            if subject:
                query = query.where(ExamVersion.subject == normalize_subject(subject))
            items = [public_exam(version) for version in session.scalars(query)]
            if exam_format:
                items = [item for item in items if item.get("examFormat") == exam_format]
            if topic:
                items = [item for item in items if topic in (item.get("topics") or []) or item.get("category") == topic]
            return items

    @app.get("/api/exams/{exam_id}")
    def exam(exam_id: str):
        with sessions()() as session:
            version = session.scalar(select(ExamVersion).where(
                ExamVersion.exam_id == exam_id, listed_exam()).order_by(ExamVersion.version.desc()))
            if not version:
                raise HTTPException(404, "Không tìm thấy đề.")
            return {**public_exam(version), "practiceOptions": practice_options(version.content),
                    **capabilities(version.content)}

    @app.post("/api/attempts", status_code=201)
    def start(body: StartBody, request: Request, response: Response):
        token = request.cookies.get("testtap_session")
        if not token or len(token) != 64:
            token = secrets.token_hex(32)
            response.set_cookie("testtap_session", token, httponly=True,
                                secure=secure_cookie, samesite="strict", path="/")
        with sessions().begin() as session:
            version = session.scalar(select(ExamVersion).where(
                ExamVersion.exam_id == body.examId, listed_exam()).order_by(ExamVersion.version.desc()))
            if version is None:
                raise HTTPException(404, "Không tìm thấy đề.")
            if body.expectedVersion is not None and body.expectedVersion != version.version:
                raise HTTPException(409, "Đề đã có phiên bản mới. Vui lòng tải lại để chọn thời lượng.")
            try:
                configuration = configure(version.content, body.mode, body.durationMinutes,
                                          body.shuffleQuestions, body.shuffleOptions)
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
            user = current_user(session, request, clock())
            if request.cookies.get("testtap_auth") and user is None:
                raise HTTPException(401, "Phiên đã hết hạn. Vui lòng đăng nhập lại.")
            now = clock()
            attempt = Attempt(id=str(uuid4()), owner_hash=hashlib.sha256(token.encode()).hexdigest(),
                              user_id=user.id if user else None, version_id=version.id, started_at=now,
                              ends_at=now + configuration["durationSeconds"], answers={}, configuration=configuration)
            attempt.rhythm_eligible_since = now if user else None
            session.add(attempt)
            return public_attempt(attempt, version, clock())

    @app.get("/api/attempts/{attempt_id}")
    def attempt(attempt_id: str, request: Request):
        with sessions().begin() as session:
            item, version = owned(session, attempt_id, request)
            return public_attempt(item, version, clock())

    @app.put("/api/attempts/{attempt_id}/answers")
    def answer(attempt_id: str, body: AnswerBody, request: Request):
        with sessions().begin() as session:
            item, version = owned(session, attempt_id, request)
            if item.result is not None:
                # Commit expiry before returning the conflict response.
                return JSONResponse({"message": "Lượt làm đã kết thúc."}, status_code=409)
            question = next((q for q in attempt_content(item, version)["questions"] if q["id"] == body.questionId), None)
            if not question or body.optionId not in {o["id"] for o in question["options"]}:
                raise HTTPException(400, "Câu hỏi hoặc lựa chọn không hợp lệ.")
            item.answers = {**item.answers, body.questionId: body.optionId}
            return {"saved": True}

    @app.post("/api/attempts/{attempt_id}/submit")
    def submit(attempt_id: str, request: Request):
        with sessions().begin() as session:
            item, version = owned(session, attempt_id, request)
            return grade(item, version, clock())

    @app.get("/api/attempts/{attempt_id}/result")
    def result(attempt_id: str, request: Request):
        with sessions().begin() as session:
            item, _ = owned(session, attempt_id, request)
            if item.result is None:
                raise HTTPException(409, "Bài chưa nộp. Đáp án chưa được mở.")
            return item.result

    @app.get("/api/me/attempts")
    def history(request: Request, offset: int = 0, limit: int = 20,
                period: str = "all", subject: str = "", search: str = ""):
        if offset < 0 or not 1 <= limit <= 100 or len(search) > 200 or len(subject) > 64:
            raise HTTPException(422, "Bộ lọc hoặc phân trang không hợp lệ.")
        with sessions()() as session:
            user = require_user(session, request, clock())
            query = account_results(user.id, clock(), period, subject, search)
            total = session.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
            rows = session.scalars(query.offset(offset).limit(limit)).all()
            return {"items": rows, "total": total,
                    "availableSubjects": sorted(set(session.scalars(select(
                        Attempt.result["exam"]["subject"].as_string()).where(
                            Attempt.user_id == user.id, Attempt.result.is_not(None)))))}

    @app.get("/api/me/statistics")
    def statistics(request: Request, period: str = "all", subject: str = ""):
        if len(subject) > 64:
            raise HTTPException(422, "Môn học không hợp lệ.")
        with sessions()() as session:
            user = require_user(session, request, clock())
            rows = session.scalars(account_results(user.id, clock(), period, subject)).all()
            result = summarize(rows)
            result["weakAreas"] = enrich_weak_area_recommendations(session, result["weakAreas"])
            result["availableSubjects"] = sorted(set(session.scalars(select(
                Attempt.result["exam"]["subject"].as_string()).where(
                    Attempt.user_id == user.id, Attempt.result.is_not(None)))))
            return result

    return app


app = create_app(secure_cookie=os.environ.get("COOKIE_SECURE", "true").lower() != "false")
