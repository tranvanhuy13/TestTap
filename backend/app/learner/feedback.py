"""Post-submission rating, structured feedback, and cooldown state."""
from datetime import datetime, timezone
import hashlib
import re
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, desc, func, or_, select

from ..core.auth import current_user, require_admin
from ..db.database import Attempt, ExamFeedback, ExamVersion, FeedbackPromptState, User

PROMPT_VERSION = "v2"
CRITERIA_KEYS = frozenset({
    "ui_experience",
    "exam_quality",
    "explanation_clarity",
    "overall_satisfaction",
})
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_EMAIL_LENGTH = 254
POSITIVE_TAGS = frozenset({
    "clean_ui",
    "smooth_timer_nav",
    "clear_explanations",
    "thpt_aligned",
    "guest_friendly",
})
NEGATIVE_TAGS = frozenset({
    "content_or_key_issue",
    "brief_explanations",
    "ui_interaction_issue",
    "slow_or_network_error",
    "hard_to_find_exam",
})
MAX_TAGS = 3
MAX_COMMENT_LENGTH = 300
SUBMIT_COOLDOWN_SECONDS = 30 * 86400
SUBMIT_MIN_ADDITIONAL_ATTEMPTS = 5
DISMISS_COOLDOWN_DAYS = (7, 30, 90)


def _iso(value: float) -> str:
    return datetime.fromtimestamp(value, timezone.utc).isoformat().replace("+00:00", "Z")


def _owner_hash(request: Request) -> str | None:
    token = request.cookies.get("testtap_session", "")
    return hashlib.sha256(token.encode()).hexdigest() if token else None


def _subject_key(attempt: Attempt, user) -> str:
    if user is not None:
        return f"user:{user.id}"
    return f"guest:{attempt.owner_hash}"


def _completed_attempt_count(session, attempt: Attempt, user) -> int:
    if user is not None:
        condition = and_(Attempt.user_id == user.id, Attempt.result.is_not(None))
    else:
        condition = and_(
            Attempt.user_id.is_(None),
            Attempt.owner_hash == attempt.owner_hash,
            Attempt.result.is_not(None),
        )
    return int(session.scalar(select(func.count()).select_from(Attempt).where(condition)) or 0)


def _owned_submitted_attempt(session, attempt_id: str, request: Request, now: float):
    user = current_user(session, request, now)
    guest_hash = _owner_hash(request)
    guest = and_(Attempt.user_id.is_(None), Attempt.owner_hash == guest_hash)
    permission = or_(guest, Attempt.user_id == user.id) if user else guest
    attempt = session.scalar(
        select(Attempt).where(Attempt.id == attempt_id, permission).with_for_update()
    )
    if attempt is None:
        raise HTTPException(404, "Không tìm thấy lượt làm bài.")
    if attempt.result is None:
        raise HTTPException(409, "Bài chưa nộp. Chưa thể gửi đánh giá.")
    return attempt, user


def prompt_eligibility(session, attempt: Attempt, user, now: float) -> dict:
    if attempt.result is None:
        return {
            "eligible": False,
            "promptVersion": PROMPT_VERSION,
            "reason": "attempt_not_submitted",
            "nextEligibleAt": None,
        }
    existing = session.scalar(
        select(ExamFeedback.id).where(ExamFeedback.attempt_id == attempt.id)
    )
    if existing is not None:
        return {
            "eligible": False,
            "promptVersion": PROMPT_VERSION,
            "reason": "already_submitted_for_attempt",
            "nextEligibleAt": None,
        }
    completed = _completed_attempt_count(session, attempt, user)
    if completed < 1:
        return {
            "eligible": False,
            "promptVersion": PROMPT_VERSION,
            "reason": "no_completed_attempt",
            "nextEligibleAt": None,
        }
    state = session.get(FeedbackPromptState, _subject_key(attempt, user))
    if state is not None:
        if state.last_action == "submitted":
            remaining_attempts = max(
                0, state.attempts_at_last_action + SUBMIT_MIN_ADDITIONAL_ATTEMPTS - completed
            )
            if now < state.next_eligible_at or remaining_attempts > 0:
                return {
                    "eligible": False,
                    "promptVersion": PROMPT_VERSION,
                    "reason": "cooldown_after_submit",
                    "nextEligibleAt": _iso(state.next_eligible_at),
                    "minAdditionalAttempts": remaining_attempts,
                }
        elif state.last_action == "dismissed" and now < state.next_eligible_at:
            return {
                "eligible": False,
                "promptVersion": PROMPT_VERSION,
                "reason": "cooldown_after_dismiss",
                "nextEligibleAt": _iso(state.next_eligible_at),
            }
    return {
        "eligible": True,
        "promptVersion": PROMPT_VERSION,
        "reason": "first_submission_eligible" if completed == 1 else "eligible",
        "nextEligibleAt": None,
    }


class FeedbackBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attemptId: str = Field(min_length=1, max_length=36)
    rating: int | None = Field(default=None, ge=1, le=5, strict=True)
    criteriaRatings: dict[str, int] | None = None
    criteriaComments: dict[str, str] | None = None
    selectedTags: list[str] = Field(default_factory=list, max_length=MAX_TAGS)
    continueIntent: Literal["definitely", "maybe", "unsure", "no"] | None = None
    comment: str | None = Field(default=None, max_length=600)
    email: str | None = Field(default=None, max_length=320)
    promptVersion: str = Field(default=PROMPT_VERSION, min_length=1, max_length=16)


class DismissBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attemptId: str = Field(min_length=1, max_length=36)
    promptVersion: str = Field(default=PROMPT_VERSION, min_length=1, max_length=16)


def _validate_criteria_and_rating(
    rating: int | None, criteria_ratings: dict[str, int] | None
) -> tuple[int, dict[str, int] | None]:
    cleaned_criteria: dict[str, int] | None = None
    if criteria_ratings is not None:
        cleaned_criteria = {}
        for key, value in criteria_ratings.items():
            if key not in CRITERIA_KEYS:
                raise HTTPException(422, "Tiêu chí đánh giá không hợp lệ.")
            if isinstance(value, bool) or not isinstance(value, int) or value < 1 or value > 5:
                raise HTTPException(422, "Điểm đánh giá cho từng tiêu chí phải từ 1 đến 5 sao.")
            cleaned_criteria[key] = value
        if not cleaned_criteria:
            cleaned_criteria = None

    if rating is not None:
        resolved_rating = rating
    elif cleaned_criteria:
        avg = sum(cleaned_criteria.values()) / len(cleaned_criteria)
        resolved_rating = max(1, min(5, int(avg + 0.5)))
    else:
        raise HTTPException(422, "Vui lòng chọn ít nhất một mức sao đánh giá.")

    return resolved_rating, cleaned_criteria


def _validate_criteria_comments(criteria_comments: dict[str, str] | None) -> dict[str, str] | None:
    if criteria_comments is None:
        return None
    cleaned: dict[str, str] = {}
    for key, value in criteria_comments.items():
        if key not in CRITERIA_KEYS:
            raise HTTPException(422, "Tiêu chí góp ý không hợp lệ.")
        if not isinstance(value, str):
            raise HTTPException(422, "Nội dung góp ý cho từng tiêu chí phải là chuỗi ký tự.")
        trimmed = value.strip()
        if not trimmed:
            continue
        if len(trimmed) > MAX_COMMENT_LENGTH:
            raise HTTPException(422, f"Góp ý cho mỗi tiêu chí không được vượt quá {MAX_COMMENT_LENGTH} ký tự.")
        cleaned[key] = trimmed
    return cleaned or None


def _validate_email(email: str | None) -> str | None:
    if email is None:
        return None
    trimmed = email.strip()
    if not trimmed:
        return None
    if len(trimmed) > MAX_EMAIL_LENGTH or not EMAIL_PATTERN.match(trimmed):
        raise HTTPException(422, "Địa chỉ email không hợp lệ.")
    return trimmed


def _validate_tags_and_comment(rating: int, tags: list[str], comment: str | None) -> tuple[list[str], str | None]:
    if len(tags) > MAX_TAGS or len(set(tags)) != len(tags):
        raise HTTPException(422, "Lựa chọn góp ý không hợp lệ hoặc bị trùng lặp.")
    allowed = POSITIVE_TAGS if rating >= 4 else NEGATIVE_TAGS
    if any(tag not in allowed for tag in tags):
        raise HTTPException(422, "Lựa chọn góp ý không phù hợp với mức sao đã chọn.")
    cleaned_comment: str | None = None
    if comment is not None:
        trimmed = comment.strip()
        if len(trimmed) > MAX_COMMENT_LENGTH:
            raise HTTPException(422, f"Nhận xét không được vượt quá {MAX_COMMENT_LENGTH} ký tự.")
        cleaned_comment = trimmed or None
    return tags, cleaned_comment


def feedback_router(sessions, clock) -> APIRouter:
    router = APIRouter()

    @router.get("/api/feedback/eligibility")
    def feedback_eligibility(attemptId: str, request: Request):
        if not attemptId or len(attemptId) > 36:
            raise HTTPException(422, "Mã lượt làm bài không hợp lệ.")
        now = clock()
        with sessions()() as session:
            attempt, user = _owned_submitted_attempt(session, attemptId, request, now)
            return prompt_eligibility(session, attempt, user, now)

    @router.post("/api/feedback", status_code=201)
    def submit_feedback(body: FeedbackBody, request: Request):
        resolved_rating, cleaned_criteria = _validate_criteria_and_rating(body.rating, body.criteriaRatings)
        cleaned_criteria_comments = _validate_criteria_comments(body.criteriaComments)
        tags, cleaned_comment = _validate_tags_and_comment(resolved_rating, body.selectedTags, body.comment)
        cleaned_email = _validate_email(body.email)
        now = clock()
        with sessions().begin() as session:
            attempt, user = _owned_submitted_attempt(session, body.attemptId, request, now)
            subject = _subject_key(attempt, user)
            existing = session.scalar(
                select(ExamFeedback).where(ExamFeedback.attempt_id == attempt.id)
            )
            if existing is not None:
                state = session.get(FeedbackPromptState, subject)
                next_at = state.next_eligible_at if state else existing.created_at + SUBMIT_COOLDOWN_SECONDS
                return JSONResponse(
                    {
                        "id": existing.id,
                        "saved": True,
                        "alreadySubmitted": True,
                        "cooldown": {
                            "nextEligibleAt": _iso(next_at),
                            "minAdditionalAttempts": SUBMIT_MIN_ADDITIONAL_ATTEMPTS,
                        },
                    },
                    status_code=200,
                )

            completed = _completed_attempt_count(session, attempt, user)
            record = ExamFeedback(
                id=str(uuid4()),
                attempt_id=attempt.id,
                exam_version_id=attempt.version_id,
                user_id=user.id if user else None,
                guest_session_hash=None if user else attempt.owner_hash,
                rating=resolved_rating,
                criteria_ratings=cleaned_criteria,
                criteria_comments=cleaned_criteria_comments,
                selected_tags=tags,
                continue_intent=body.continueIntent,
                comment=cleaned_comment,
                contact_email=cleaned_email,
                prompt_version=body.promptVersion,
                created_at=now,
            )
            session.add(record)

            next_at = now + SUBMIT_COOLDOWN_SECONDS
            state = session.get(FeedbackPromptState, subject)
            if state is None:
                state = FeedbackPromptState(
                    subject_key=subject,
                    last_action="submitted",
                    dismiss_count=0,
                    attempts_at_last_action=completed,
                    next_eligible_at=next_at,
                    updated_at=now,
                )
                session.add(state)
            else:
                state.last_action = "submitted"
                state.dismiss_count = 0
                state.attempts_at_last_action = completed
                state.next_eligible_at = next_at
                state.updated_at = now

            return {
                "id": record.id,
                "saved": True,
                "alreadySubmitted": False,
                "cooldown": {
                    "nextEligibleAt": _iso(next_at),
                    "minAdditionalAttempts": SUBMIT_MIN_ADDITIONAL_ATTEMPTS,
                },
            }

    @router.post("/api/feedback/dismiss")
    def dismiss_feedback(body: DismissBody, request: Request):
        now = clock()
        with sessions().begin() as session:
            attempt, user = _owned_submitted_attempt(session, body.attemptId, request, now)
            subject = _subject_key(attempt, user)
            completed = _completed_attempt_count(session, attempt, user)
            state = session.get(FeedbackPromptState, subject)
            if state is not None and state.last_action == "dismissed":
                dismiss_count = state.dismiss_count + 1
            else:
                dismiss_count = 1
            cooldown_days = DISMISS_COOLDOWN_DAYS[min(dismiss_count, len(DISMISS_COOLDOWN_DAYS)) - 1]
            next_at = now + cooldown_days * 86400

            if state is None:
                state = FeedbackPromptState(
                    subject_key=subject,
                    last_action="dismissed",
                    dismiss_count=dismiss_count,
                    attempts_at_last_action=completed,
                    next_eligible_at=next_at,
                    updated_at=now,
                )
                session.add(state)
            else:
                state.last_action = "dismissed"
                state.dismiss_count = dismiss_count
                state.attempts_at_last_action = completed
                state.next_eligible_at = next_at
                state.updated_at = now

            return {
                "dismissed": True,
                "cooldown": {
                    "nextEligibleAt": _iso(next_at),
                    "cooldownDays": cooldown_days,
                    "dismissCount": dismiss_count,
                },
            }

    @router.get("/api/admin/feedback")
    def admin_feedback_list(
        request: Request,
        offset: int = Query(default=0, ge=0, le=1_000_000),
        limit: int = Query(default=8, ge=1, le=50),
        rating: int | None = Query(default=None, ge=1, le=5),
    ):
        now = clock()
        with sessions()() as session:
            require_admin(session, request, now)
            all_count = int(session.scalar(select(func.count()).select_from(ExamFeedback)) or 0)
            avg_rating_raw = session.scalar(select(func.avg(ExamFeedback.rating)))
            avg_rating = round(float(avg_rating_raw), 2) if avg_rating_raw is not None else None
            with_email = int(
                session.scalar(
                    select(func.count()).select_from(ExamFeedback).where(ExamFeedback.contact_email.is_not(None))
                )
                or 0
            )
            low_rating = int(
                session.scalar(
                    select(func.count()).select_from(ExamFeedback).where(ExamFeedback.rating <= 3)
                )
                or 0
            )

            where = [ExamFeedback.rating == rating] if rating is not None else []
            total = int(
                session.scalar(select(func.count()).select_from(ExamFeedback).where(*where)) or 0
            )
            rows = session.execute(
                select(ExamFeedback, User, ExamVersion)
                .outerjoin(User, User.id == ExamFeedback.user_id)
                .outerjoin(ExamVersion, ExamVersion.id == ExamFeedback.exam_version_id)
                .where(*where)
                .order_by(desc(ExamFeedback.created_at), desc(ExamFeedback.id))
                .offset(offset)
                .limit(limit)
            ).all()

            items = []
            for fb, user_row, version_row in rows:
                items.append({
                    "id": fb.id,
                    "attemptId": fb.attempt_id,
                    "examTitle": version_row.title if version_row else fb.exam_version_id,
                    "rating": fb.rating,
                    "criteriaComments": fb.criteria_comments or {},
                    "comment": fb.comment,
                    "email": fb.contact_email,
                    "user": (
                        {"id": user_row.id, "name": user_row.name, "email": user_row.email}
                        if user_row is not None
                        else None
                    ),
                    "isGuest": user_row is None,
                    "createdAt": _iso(fb.created_at),
                })

            return {
                "items": items,
                "total": total,
                "offset": offset,
                "limit": limit,
                "summary": {
                    "total": all_count,
                    "averageRating": avg_rating,
                    "withEmail": with_email,
                    "lowRating": low_rating,
                },
            }

    return router
