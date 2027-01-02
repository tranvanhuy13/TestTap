"""Untimed per-question instant study mode, isolated from timed attempts and statistics."""
import hashlib
import random
import secrets
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, or_, select

from ..core.auth import current_user
from ..db.database import ExamVersion, StudySession
from .catalog import listed_exam
from .quick_practice import (
    attempt_content,
    can_shuffle_question_options,
    capabilities,
    choose_groups,
    groups,
)
from .service import iso, public_exam, questions as public_questions


class CreateStudySessionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    examId: str = Field(min_length=1, max_length=128)
    shuffleQuestions: bool | None = Field(default=None, strict=True)
    shuffleOptions: bool | None = Field(default=None, strict=True)
    questionCount: int | None = Field(default=None, ge=1, strict=True)


class StudyCheckBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    questionId: str = Field(min_length=1, max_length=128)
    optionId: str = Field(min_length=1, max_length=128)


def configure_study(
    content,
    shuffle_questions=None,
    shuffle_options=None,
    question_count=None,
    rng=None,
):
    """Build an immutable display order for a study session without storing answer keys."""
    rng = rng or random.SystemRandom()
    available = capabilities(content)
    question_shuffle = bool(shuffle_questions) if shuffle_questions is not None else False
    option_shuffle = bool(shuffle_options) if shuffle_options is not None else False

    if question_shuffle and not available["shuffleQuestionsAvailable"]:
        raise ValueError("Đề chưa được duyệt để trộn thứ tự câu hỏi.")
    if option_shuffle and not available["shuffleOptionsAvailable"]:
        raise ValueError("Đề chưa được duyệt để đảo thứ tự đáp án.")

    all_units = groups(content)
    total = len(content["questions"])
    if question_count is not None:
        if question_count < 1:
            raise ValueError("Số câu luyện tập phải lớn hơn hoặc bằng 1.")
        if question_count < total:
            units = choose_groups(all_units, question_count, rng)
            if not units:
                raise ValueError("Số câu đã chọn nhỏ hơn nhóm câu dùng chung đoạn đọc nhỏ nhất.")
        else:
            units = list(all_units)
    else:
        units = list(all_units)

    if question_shuffle:
        rng.shuffle(units)
        selected = [q for unit in units for q in unit]
    else:
        selected_ids = {q["id"] for unit in units for q in unit}
        selected = [q for q in content["questions"] if q["id"] in selected_ids]

    orders = {}
    for question in selected:
        opt_ids = [option["id"] for option in question["options"]]
        if option_shuffle and can_shuffle_question_options(question):
            rng.shuffle(opt_ids)
        orders[question["id"]] = opt_ids

    return {
        "algorithm": "study-grouped-v1",
        "originalQuestionCount": total,
        "questionIds": [q["id"] for q in selected],
        "optionIds": orders,
        "shuffleQuestions": question_shuffle,
        "shuffleOptions": option_shuffle,
    }


def _owner_hash(request: Request) -> str | None:
    token = request.cookies.get("testtap_session", "")
    return hashlib.sha256(token.encode()).hexdigest() if token else None


def _revealed_check(question: dict, record: dict) -> dict:
    explanation = question["explanation"]
    accepted = question.get("accepted_answers", [question["answer"]])
    return {
        "questionId": question["id"],
        "chosenOption": record["chosenOption"],
        "correctOption": question["answer"],
        "correctOptions": accepted,
        "isCorrect": bool(record["isCorrect"]),
        "explanation": explanation["why_correct"],
        "alternatives": explanation["alternatives"],
        "evidence": explanation["evidence"],
        "checkedAt": record["checkedAt"],
    }


def _summary(total_questions: int, checks: dict) -> dict:
    checked = len(checks)
    correct = sum(1 for item in checks.values() if item.get("isCorrect"))
    incorrect = checked - correct
    return {
        "total": total_questions,
        "checked": checked,
        "correct": correct,
        "incorrect": incorrect,
        "remaining": max(0, total_questions - checked),
    }


def public_study_session(study_session: StudySession, version: ExamVersion) -> dict:
    """Serialize a study session, revealing answers ONLY for questions already checked."""
    content = attempt_content(study_session, version)
    questions_by_id = {q["id"]: q for q in content["questions"]}
    stored_checks = study_session.checks or {}
    revealed = {
        qid: _revealed_check(questions_by_id[qid], record)
        for qid, record in stored_checks.items()
        if qid in questions_by_id
    }
    cfg = study_session.configuration or {}
    return {
        "id": study_session.id,
        "exam": public_exam(version),
        "passage": "\n\n".join(p["text"] for p in content["passages"]),
        "contentFormat": content["exam"].get("content_format", "plain"),
        "referenceSheet": content["exam"].get("reference_sheet"),
        "questions": public_questions(content),
        "checks": revealed,
        "summary": _summary(len(content["questions"]), revealed),
        "shuffleQuestions": bool(cfg.get("shuffleQuestions", False)),
        "shuffleOptions": bool(cfg.get("shuffleOptions", False)),
        "createdAt": iso(study_session.created_at),
        "accountOwned": study_session.user_id is not None,
    }


def _owned_session(session, session_id: str, request: Request, now: float):
    user = current_user(session, request, now)
    guest_hash = _owner_hash(request)
    clauses = []
    if guest_hash is not None:
        clauses.append(and_(StudySession.user_id.is_(None), StudySession.owner_hash == guest_hash))
    if user is not None:
        clauses.append(StudySession.user_id == user.id)
    if not clauses:
        raise HTTPException(404, "Không tìm thấy phiên luyện tập.")
    permission = or_(*clauses) if len(clauses) > 1 else clauses[0]
    item = session.scalar(
        select(StudySession).where(StudySession.id == session_id, permission).with_for_update()
    )
    if item is None:
        raise HTTPException(404, "Không tìm thấy phiên luyện tập.")
    version = session.get(ExamVersion, item.version_id)
    return item, version


def study_mode_router(sessions, clock, secure_cookie: bool = True) -> APIRouter:
    router = APIRouter()

    @router.post("/api/study-sessions", status_code=201)
    def create_study_session(body: CreateStudySessionBody, request: Request, response: Response):
        token = request.cookies.get("testtap_session")
        if not token or len(token) != 64:
            token = secrets.token_hex(32)
            response.set_cookie(
                "testtap_session",
                token,
                httponly=True,
                secure=secure_cookie,
                samesite="strict",
                path="/",
            )
        with sessions().begin() as session:
            version = session.scalar(
                select(ExamVersion)
                .where(ExamVersion.exam_id == body.examId, listed_exam())
                .order_by(ExamVersion.version.desc())
            )
            if version is None:
                raise HTTPException(404, "Không tìm thấy đề.")
            try:
                configuration = configure_study(
                    version.content,
                    shuffle_questions=body.shuffleQuestions,
                    shuffle_options=body.shuffleOptions,
                    question_count=body.questionCount,
                )
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
            now = clock()
            user = current_user(session, request, now)
            if request.cookies.get("testtap_auth") and user is None:
                raise HTTPException(401, "Phiên đã hết hạn. Vui lòng đăng nhập lại.")
            item = StudySession(
                id=str(uuid4()),
                owner_hash=hashlib.sha256(token.encode()).hexdigest(),
                user_id=user.id if user else None,
                version_id=version.id,
                created_at=now,
                updated_at=now,
                configuration=configuration,
                checks={},
            )
            session.add(item)
            return public_study_session(item, version)

    @router.get("/api/study-sessions/{session_id}")
    def get_study_session(session_id: str, request: Request):
        with sessions().begin() as session:
            item, version = _owned_session(session, session_id, request, clock())
            return public_study_session(item, version)

    @router.post("/api/study-sessions/{session_id}/check")
    def check_study_question(session_id: str, body: StudyCheckBody, request: Request):
        with sessions().begin() as session:
            now = clock()
            item, version = _owned_session(session, session_id, request, now)
            content = attempt_content(item, version)
            questions_by_id = {q["id"]: q for q in content["questions"]}
            question = questions_by_id.get(body.questionId)
            if question is None or body.optionId not in {o["id"] for o in question["options"]}:
                raise HTTPException(400, "Câu hỏi hoặc lựa chọn không hợp lệ.")
            existing = (item.checks or {}).get(body.questionId)
            if existing is None:
                accepted = question.get("accepted_answers", [question["answer"]])
                record = {
                    "chosenOption": body.optionId,
                    "isCorrect": body.optionId in accepted,
                    "checkedAt": iso(now),
                }
                item.checks = {**(item.checks or {}), body.questionId: record}
                item.updated_at = now
            else:
                record = existing
            revealed = _revealed_check(question, record)
            summary = _summary(len(content["questions"]), item.checks or {})
            return {**revealed, "summary": summary}

    return router
