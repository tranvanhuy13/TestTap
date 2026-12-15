import hashlib
import json
import logging
import os
import secrets
import time
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, and_, or_, func, text

from .auth import register_auth, current_user, require_user

from .database import Attempt, ExamVersion, database
from .service import grade, public_attempt, public_exam
from .admin import admin_router
from .operations import RequestLimiter

LOG = logging.getLogger('uvicorn.error.testtap')


class StartBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    examId: str = Field(min_length=1, max_length=128)


class AnswerBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    questionId: str = Field(min_length=1, max_length=128)
    optionId: str = Field(min_length=1, max_length=128)


def create_app(factory=None, clock=time.time, secure_cookie=True, limiter=None):
    app = FastAPI(title="TestTap API")
    limiter = limiter or RequestLimiter()
    app.include_router(admin_router())

    def sessions():
        # Lazy connection: importing the app does not connect or modify schema.
        nonlocal factory
        if factory is None:
            _, factory = database()
        return factory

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
        try:
            with sessions()() as session:
                session.execute(text('SELECT 1'))
        except Exception:
            LOG.warning('readiness_unavailable')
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

    @app.get("/api/exams")
    def exams(subject: str | None = None):
        with sessions()() as session:
            query = select(ExamVersion).order_by(ExamVersion.version.desc())
            if subject:
                query = query.where(ExamVersion.subject == subject)
            latest = {}
            for version in session.scalars(query):
                latest.setdefault(version.exam_id, public_exam(version))
            return list(latest.values())

    @app.get("/api/exams/{exam_id}")
    def exam(exam_id: str):
        with sessions()() as session:
            version = session.scalar(select(ExamVersion).where(
                ExamVersion.exam_id == exam_id).order_by(ExamVersion.version.desc()))
            if not version:
                raise HTTPException(404, "Không tìm thấy đề.")
            return public_exam(version)

    @app.post("/api/attempts", status_code=201)
    def start(body: StartBody, request: Request, response: Response):
        token = request.cookies.get("testtap_session")
        if not token or len(token) != 64:
            token = secrets.token_hex(32)
            response.set_cookie("testtap_session", token, httponly=True,
                                secure=secure_cookie, samesite="strict", path="/")
        with sessions().begin() as session:
            version = session.scalar(select(ExamVersion).where(
                ExamVersion.exam_id == body.examId).order_by(ExamVersion.version.desc()))
            if version is None:
                raise HTTPException(404, "Không tìm thấy đề.")
            user = current_user(session, request, clock())
            if request.cookies.get("testtap_auth") and user is None:
                raise HTTPException(401, "Phiên đã hết hạn. Vui lòng đăng nhập lại.")
            now = clock()
            attempt = Attempt(id=str(uuid4()), owner_hash=hashlib.sha256(token.encode()).hexdigest(),
                              user_id=user.id if user else None, version_id=version.id, started_at=now,
                              ends_at=now + version.content["exam"]["duration_seconds"], answers={})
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
            question = next((q for q in version.content["questions"] if q["id"] == body.questionId), None)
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
    def history(request: Request, offset: int = 0, limit: int = 20):
        if offset < 0 or not 1 <= limit <= 100:
            raise HTTPException(422, "Phân trang không hợp lệ.")
        with sessions()() as session:
            user = require_user(session, request, clock())
            query = select(Attempt).where(Attempt.user_id == user.id, Attempt.result.is_not(None))
            total = session.scalar(select(func.count()).select_from(query.subquery()))
            rows = session.scalars(query.order_by(Attempt.started_at.desc(), Attempt.id).offset(offset).limit(limit))
            return {"items": [row.result for row in rows], "total": total}

    @app.get("/api/me/statistics")
    def statistics(request: Request):
        with sessions()() as session:
            user = require_user(session, request, clock())
            scores = session.scalars(select(Attempt.result).where(
                Attempt.user_id == user.id, Attempt.result.is_not(None))).all()
            subjects = {}
            for result in scores:
                subjects.setdefault(result["exam"]["subject"], []).append(result["score"])
            recent = sorted(scores, key=lambda result: (result["submittedAt"], result["id"]))[-8:]
            return {"submittedCount": len(scores),
                    "averageScore": round(sum(r["score"] for r in scores) / len(scores), 2) if scores else None,
                    "totalSeconds": sum(r["elapsedSeconds"] for r in scores),
                    "totalQuestions": sum(len(r["questions"]) for r in scores),
                    "correctCount": sum(r["correct"] for r in scores),
                    "bySubject": [{"subject": subject, "submittedCount": len(values),
                                   "averageScore": round(sum(values) / len(values), 2)}
                                  for subject, values in sorted(subjects.items())],
                    "recentAttempts": [{"id": r["id"], "title": r["exam"]["title"],
                                        "score": r["score"], "submittedAt": r["submittedAt"]} for r in recent]}

    return app


app = create_app(secure_cookie=os.environ.get("COOKIE_SECURE", "true").lower() != "false")
