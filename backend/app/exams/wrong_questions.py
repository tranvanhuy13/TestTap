"""Retry wrong/unanswered questions and account Wrong-Question Notebook."""
import hashlib
import secrets
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, func, or_, select

from ..core.auth import current_user, require_user
from ..db.database import Attempt, ExamVersion, WithdrawnExam
from .catalog import listed_exam
from .service import grade, public_attempt


class RetryNotebookBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    examId: str = Field(min_length=1, max_length=128)


def retry_duration_seconds(original_duration: int, wrong_count: int, original_count: int) -> int:
    if original_count <= 0:
        return max(120, original_duration)
    raw = original_duration * wrong_count / original_count
    rounded = int(round(raw / 60.0)) * 60
    bounded = max(120, rounded)
    if original_duration < 120:
        return max(60, original_duration)
    return min(original_duration, bounded)


def is_question_correct(question: dict) -> bool:
    if "isCorrect" in question:
        return bool(question["isCorrect"])
    accepted = question.get("correctOptions")
    if accepted is None:
        correct = question.get("correctOption")
        accepted = [correct] if correct is not None else []
    chosen = question.get("chosenOption")
    return chosen is not None and chosen in accepted


def extract_wrong_question_ids(result: dict) -> list[str]:
    wrong_ids: list[str] = []
    seen: set[str] = set()
    for question in result.get("questions") or []:
        if not is_question_correct(question):
            qid = question.get("id")
            if isinstance(qid, str) and qid and qid not in seen:
                wrong_ids.append(qid)
                seen.add(qid)
    return wrong_ids


def build_retry_configuration(
    version: ExamVersion,
    wrong_ids: list[str],
    source_attempt_id: str | None = None,
) -> dict:
    content = version.content
    questions_by_id = {q["id"]: q for q in content["questions"]}
    selected_ids: list[str] = []
    seen: set[str] = set()
    for qid in wrong_ids:
        if qid in questions_by_id and qid not in seen:
            selected_ids.append(qid)
            seen.add(qid)
    if not selected_ids:
        raise ValueError("Không còn câu sai hợp lệ trong đề này.")
    original_duration = int(content["exam"]["duration_seconds"])
    original_count = len(content["questions"])
    duration = retry_duration_seconds(original_duration, len(selected_ids), original_count)
    option_ids = {
        qid: [opt["id"] for opt in questions_by_id[qid]["options"]]
        for qid in selected_ids
    }
    config = {
        "algorithm": "retry-wrong-v1",
        "mode": "retry_wrong",
        "durationSeconds": duration,
        "originalQuestionCount": original_count,
        "questionIds": selected_ids,
        "optionIds": option_ids,
        "shuffleQuestions": False,
        "shuffleOptions": False,
    }
    if source_attempt_id is not None:
        config["sourceAttemptId"] = source_attempt_id
    return config


def _iso_sort_key(value: str) -> str:
    return (value or "").replace("Z", "")


def collect_unmastered_wrong_questions(session, user_id: str):
    """Scan all submitted attempts oldest->newest; mastering a question later clears it."""
    rows = session.execute(
        select(Attempt.id, Attempt.version_id, Attempt.result)
        .where(Attempt.user_id == user_id, Attempt.result.is_not(None))
        .order_by(
            func.replace(Attempt.result["submittedAt"].as_string(), "Z", "").asc(),
            Attempt.started_at.asc(),
            Attempt.id.asc(),
        )
    ).all()

    active: dict[tuple[str, str], dict] = {}
    miss_counts: dict[tuple[str, str], int] = {}
    exam_last_version: dict[str, str] = {}

    for attempt_id, version_id, result in rows:
        if not isinstance(result, dict):
            continue
        exam = result.get("exam") or {}
        exam_id = exam.get("id")
        if not isinstance(exam_id, str) or not exam_id:
            continue
        exam_last_version[exam_id] = version_id
        submitted_at = result.get("submittedAt") or ""
        exam_title = exam.get("title") or ""
        exam_subject = exam.get("subject") or "english"
        exam_category = exam.get("category") or ""
        content_format = result.get("contentFormat") or exam.get("contentFormat") or "plain"

        for question in result.get("questions") or []:
            qid = question.get("id")
            if not isinstance(qid, str) or not qid:
                continue
            key = (exam_id, qid)
            if is_question_correct(question):
                active.pop(key, None)
            else:
                miss_counts[key] = miss_counts.get(key, 0) + 1
                active[key] = {
                    "examId": exam_id,
                    "examTitle": exam_title,
                    "subject": exam_subject,
                    "category": exam_category,
                    "contentFormat": content_format,
                    "questionId": qid,
                    "stem": question.get("stem") or "",
                    "timesMissed": miss_counts[key],
                    "wasUnanswered": question.get("chosenOption") is None,
                    "lastAttemptId": attempt_id,
                    "lastSubmittedAt": submitted_at,
                    "versionId": version_id,
                }

    return active, exam_last_version


def resolve_retry_target(session, exam_id: str, wrong_ids: list[str], last_version_id: str | None = None):
    """Resolve latest non-withdrawn ExamVersion matching wrong_ids, or fallback to last attempted version."""
    if session.get(WithdrawnExam, exam_id) is not None:
        return None, []
    latest = session.scalar(
        select(ExamVersion)
        .where(ExamVersion.exam_id == exam_id, listed_exam())
        .order_by(ExamVersion.version.desc())
        .limit(1)
    )
    if latest is None:
        return None, []

    wrong_set = set(wrong_ids)
    latest_matched = [q["id"] for q in latest.content["questions"] if q["id"] in wrong_set]
    if latest_matched and len(latest_matched) == len(wrong_set):
        return latest, latest_matched

    if last_version_id and last_version_id != latest.id:
        last_version = session.get(ExamVersion, last_version_id)
        if last_version is not None and last_version.exam_id == exam_id:
            last_matched = [q["id"] for q in last_version.content["questions"] if q["id"] in wrong_set]
            if len(last_matched) > len(latest_matched):
                return last_version, last_matched

    if latest_matched:
        return latest, latest_matched
    return None, []


def wrong_questions_notebook(session, user_id: str, subject: str = "") -> dict:
    active, exam_last_version = collect_unmastered_wrong_questions(session, user_id)
    available_subjects = sorted({entry["subject"] for entry in active.values() if entry["subject"]})

    grouped: dict[str, list[dict]] = {}
    for entry in active.values():
        if subject and entry["subject"] != subject:
            continue
        grouped.setdefault(entry["examId"], []).append(entry)

    exam_ids = list(grouped.keys())
    withdrawn_ids = (
        set(session.scalars(select(WithdrawnExam.exam_id).where(WithdrawnExam.exam_id.in_(exam_ids))))
        if exam_ids
        else set()
    )

    items = []
    for exam_id, entries in grouped.items():
        newest = max(entries, key=lambda e: (_iso_sort_key(e["lastSubmittedAt"]), e["lastAttemptId"]))
        wrong_ids = [entry["questionId"] for entry in entries]
        if exam_id in withdrawn_ids:
            target_version, matched_ids = None, []
        else:
            target_version, matched_ids = resolve_retry_target(
                session, exam_id, wrong_ids, exam_last_version.get(exam_id)
            )
        can_retry = target_version is not None and len(matched_ids) > 0

        if target_version is not None:
            order_map = {q["id"]: idx for idx, q in enumerate(target_version.content["questions"])}
            ordered_entries = sorted(entries, key=lambda e: order_map.get(e["questionId"], len(order_map)))
        else:
            ordered_entries = entries

        items.append({
            "examId": exam_id,
            "examTitle": newest["examTitle"],
            "subject": newest["subject"],
            "category": newest["category"],
            "contentFormat": newest["contentFormat"],
            "wrongCount": len(ordered_entries),
            "lastAttemptId": newest["lastAttemptId"],
            "lastSubmittedAt": newest["lastSubmittedAt"],
            "canRetry": can_retry,
            "questions": [
                {
                    "questionId": entry["questionId"],
                    "stem": entry["stem"],
                    "timesMissed": entry["timesMissed"],
                    "wasUnanswered": entry["wasUnanswered"],
                }
                for entry in ordered_entries
            ],
        })

    # Tie-break deterministically by examId ascending for identical timestamps.
    items.sort(key=lambda item: item["examId"])
    items.sort(key=lambda item: _iso_sort_key(item["lastSubmittedAt"]), reverse=True)

    return {
        "totalWrongQuestions": sum(item["wrongCount"] for item in items),
        "totalExams": len(items),
        "availableSubjects": available_subjects,
        "items": items,
    }


def wrong_questions_router(sessions, clock, secure_cookie: bool = True):
    router = APIRouter()

    def ensure_guest_hash(request: Request, response: Response) -> str:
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
        return hashlib.sha256(token.encode()).hexdigest()

    @router.post("/api/attempts/{attempt_id}/retry-wrong", status_code=201)
    def retry_wrong_from_attempt(attempt_id: str, request: Request, response: Response):
        now = clock()
        with sessions().begin() as session:
            user = current_user(session, request, now)
            if request.cookies.get("testtap_auth") and user is None:
                raise HTTPException(401, "Phiên đã hết hạn. Vui lòng đăng nhập lại.")
            token = request.cookies.get("testtap_session", "")
            token_hash = hashlib.sha256(token.encode()).hexdigest() if token else None
            if user and token_hash:
                permission = or_(
                    Attempt.user_id == user.id,
                    and_(Attempt.user_id.is_(None), Attempt.owner_hash == token_hash),
                )
            elif user:
                permission = Attempt.user_id == user.id
            elif token_hash:
                permission = and_(Attempt.user_id.is_(None), Attempt.owner_hash == token_hash)
            else:
                raise HTTPException(404, "Không tìm thấy lượt làm bài.")

            attempt = session.scalar(
                select(Attempt).where(Attempt.id == attempt_id, permission).with_for_update()
            )
            if attempt is None:
                raise HTTPException(404, "Không tìm thấy lượt làm bài.")

            version = session.get(ExamVersion, attempt.version_id)
            if version is None:
                raise HTTPException(404, "Không tìm thấy đề.")

            if now >= attempt.ends_at and attempt.result is None:
                grade(attempt, version, now)
            if attempt.result is None:
                raise HTTPException(409, "Bài chưa nộp. Hãy nộp bài trước khi làm lại câu sai.")

            if session.get(WithdrawnExam, version.exam_id) is not None:
                raise HTTPException(404, "Đề thi này đã được gỡ khỏi thư viện.")

            wrong_ids = extract_wrong_question_ids(attempt.result)
            questions_by_id = {q["id"]: q for q in version.content["questions"]}
            wrong_ids = [qid for qid in wrong_ids if qid in questions_by_id]
            if not wrong_ids:
                raise HTTPException(422, "Bạn đã trả lời đúng tất cả câu trong lượt này.")

            configuration = build_retry_configuration(version, wrong_ids, source_attempt_id=attempt.id)
            new_user_id = user.id if user else attempt.user_id
            new_owner_hash = attempt.owner_hash if attempt.user_id is None else ensure_guest_hash(request, response)

            new_attempt = Attempt(
                id=str(uuid4()),
                owner_hash=new_owner_hash,
                user_id=new_user_id,
                version_id=version.id,
                started_at=now,
                ends_at=now + configuration["durationSeconds"],
                answers={},
                configuration=configuration,
                rhythm_eligible_since=now if new_user_id else None,
            )
            session.add(new_attempt)
            return public_attempt(new_attempt, version, now)

    @router.get("/api/me/wrong-questions")
    def get_wrong_questions(request: Request, subject: str = ""):
        if len(subject) > 64:
            raise HTTPException(422, "Môn học không hợp lệ.")
        with sessions()() as session:
            user = require_user(session, request, clock())
            return wrong_questions_notebook(session, user.id, subject)

    @router.post("/api/me/wrong-questions/retry", status_code=201)
    def retry_wrong_from_notebook(body: RetryNotebookBody, request: Request, response: Response):
        now = clock()
        with sessions().begin() as session:
            user = require_user(session, request, now)
            if session.get(WithdrawnExam, body.examId) is not None:
                raise HTTPException(404, "Đề thi này đã được gỡ khỏi thư viện.")
            has_version = session.scalar(
                select(ExamVersion.id)
                .where(ExamVersion.exam_id == body.examId, listed_exam())
                .limit(1)
            )
            if has_version is None:
                raise HTTPException(404, "Không tìm thấy đề.")

            active, exam_last_version = collect_unmastered_wrong_questions(session, user.id)
            exam_wrong = [entry for (eid, _), entry in active.items() if eid == body.examId]
            if not exam_wrong:
                raise HTTPException(422, "Bạn không còn câu sai nào cần ôn trong đề này.")

            wrong_ids = [entry["questionId"] for entry in exam_wrong]
            target_version, matched_ids = resolve_retry_target(
                session, body.examId, wrong_ids, exam_last_version.get(body.examId)
            )
            if target_version is None or not matched_ids:
                raise HTTPException(422, "Không tìm thấy câu sai phù hợp trong phiên bản hiện tại của đề.")

            configuration = build_retry_configuration(target_version, matched_ids)
            owner_hash = ensure_guest_hash(request, response)
            new_attempt = Attempt(
                id=str(uuid4()),
                owner_hash=owner_hash,
                user_id=user.id,
                version_id=target_version.id,
                started_at=now,
                ends_at=now + configuration["durationSeconds"],
                answers={},
                configuration=configuration,
                rhythm_eligible_since=now,
            )
            session.add(new_attempt)
            return public_attempt(new_attempt, target_version, now)

    return router
