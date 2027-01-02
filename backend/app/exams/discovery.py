"""Public exam discovery and account-owned recent/ongoing summaries."""
from datetime import datetime, timedelta
import os
from typing import Literal

from fastapi import APIRouter, HTTPException, Path, Query, Request
from sqlalchemy import and_, delete, func, select, union_all
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.postgresql import insert as pg_insert

from ..core.auth import require_user
from .catalog import listed_exam
from ..db.database import ArchivedExamStarts, Attempt, ExamVersion, RecentExamView, User
from .service import iso, public_exam
from .quick_practice import public_practice
from ..learner.statistics import REPORT_TIMEZONE


def latest_versions():
    # Withdrawals apply to every version, including later reimports.
    return select(ExamVersion.exam_id, func.max(ExamVersion.version).label("version")).where(listed_exam()).group_by(
        ExamVersion.exam_id).subquery()


def period_bounds(now, period):
    today = datetime.fromtimestamp(now, REPORT_TIMEZONE).replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "all":
        return None, None
    if period == "day":
        return today, today + timedelta(days=1)
    if period == "week":
        start = today - timedelta(days=today.weekday())
        return start, start + timedelta(days=7)
    raise HTTPException(422, "Khoảng thống kê không hợp lệ.")


def popular_exams(session, now, period):
    start, end = period_bounds(now, period)
    retained = select(ExamVersion.exam_id.label("exam_id"), func.count().label("starts")).join(
        Attempt, Attempt.version_id == ExamVersion.id).where(Attempt.started_at <= now)
    archived = select(ArchivedExamStarts.exam_id, ArchivedExamStarts.starts).where(
        ArchivedExamStarts.day <= datetime.fromtimestamp(now, REPORT_TIMEZONE).date().isoformat())
    if start is not None:
        retained = retained.where(Attempt.started_at >= start.timestamp(), Attempt.started_at < end.timestamp())
        archived = archived.where(ArchivedExamStarts.day >= start.date().isoformat(),
                                  ArchivedExamStarts.day < end.date().isoformat())
    retained = retained.group_by(ExamVersion.exam_id)
    counts = union_all(retained, archived).subquery()
    totals = select(counts.c.exam_id, func.sum(counts.c.starts).label("starts")).group_by(counts.c.exam_id).subquery()
    latest = latest_versions()
    rows = session.execute(select(ExamVersion, totals.c.starts).join(latest, and_(
        ExamVersion.exam_id == latest.c.exam_id, ExamVersion.version == latest.c.version)).join(
            totals, totals.c.exam_id == ExamVersion.exam_id).where(totals.c.starts > 0).order_by(
                totals.c.starts.desc(), ExamVersion.exam_id.asc()).limit(5)).all()
    return {"period": period, "timezone": "Asia/Ho_Chi_Minh",
            "periodStart": iso(start.timestamp()) if start else None,
            "periodEnd": iso(end.timestamp()) if end else None, "generatedAt": iso(now),
            "items": [{"exam": public_exam(version), "attemptCount": int(count)} for version, count in rows]}


def archive_attempt_start(session, exam_id, started_at):
    """Call in the same transaction as deletion, after locking the attempt."""
    values = {"exam_id": exam_id, "day": datetime.fromtimestamp(started_at, REPORT_TIMEZONE).date().isoformat(), "starts": 1}
    table = ArchivedExamStarts.__table__
    if session.bind.dialect.name == "mysql":
        statement = mysql_insert(table).values(**values).on_duplicate_key_update(starts=table.c.starts + 1)
    elif session.bind.dialect.name == "postgresql":
        statement = pg_insert(table).values(**values).on_conflict_do_update(
            index_elements=[table.c.exam_id, table.c.day], set_={"starts": table.c.starts + 1})
    else:
        raise RuntimeError("Unsupported discovery database")
    session.execute(statement)


def record_view(session, user_id, exam_id, now):
    # A user row serializes first inserts, updates and pruning across tabs.
    # Locking reads see current rows even if auth opened a MySQL RR snapshot
    # before waiting for the user lock.
    session.scalar(select(User).where(User.id == user_id).with_for_update())
    if session.scalar(select(ExamVersion.id).where(ExamVersion.exam_id == exam_id, listed_exam()).limit(1)) is None:
        raise HTTPException(404, "Không tìm thấy đề.")
    view = session.scalar(select(RecentExamView).where(
        RecentExamView.user_id == user_id, RecentExamView.exam_id == exam_id).with_for_update())
    if view is None:
        session.add(RecentExamView(user_id=user_id, exam_id=exam_id, last_viewed_at=now))
    else:
        view.last_viewed_at = max(view.last_viewed_at, now)
    session.flush()
    keep = list(session.scalars(select(RecentExamView.exam_id).where(RecentExamView.user_id == user_id).order_by(
        RecentExamView.last_viewed_at.desc(), RecentExamView.exam_id.asc()).limit(20).with_for_update()))
    session.execute(delete(RecentExamView).where(RecentExamView.user_id == user_id, RecentExamView.exam_id.not_in(keep)))


def recent_exams(session, user_id, limit):
    latest = latest_versions()
    rows = session.execute(select(RecentExamView, ExamVersion).join(latest,
        RecentExamView.exam_id == latest.c.exam_id).join(ExamVersion, and_(
            ExamVersion.exam_id == latest.c.exam_id, ExamVersion.version == latest.c.version)).where(
                RecentExamView.user_id == user_id).order_by(
                    RecentExamView.last_viewed_at.desc(), RecentExamView.exam_id.asc()).limit(limit)).all()
    return {"items": [{"exam": public_exam(version), "lastViewedAt": iso(view.last_viewed_at)} for view, version in rows]}


def ongoing_attempts(session, user_id, now, limit):
    rows = session.execute(select(Attempt, ExamVersion).join(ExamVersion, Attempt.version_id == ExamVersion.id).where(
        Attempt.user_id == user_id, Attempt.result.is_(None), Attempt.ends_at > now).order_by(
            Attempt.ends_at.asc(), Attempt.id.asc()).limit(limit)).all()
    return {"serverNow": iso(now), "items": [{"id": attempt.id, "exam": public_exam(version),
        "answeredCount": len(attempt.answers), "questionCount": public_practice(attempt, version)["selectedQuestionCount"],
        "practice": public_practice(attempt, version),
        "endsAt": iso(attempt.ends_at)} for attempt, version in rows]}


def discovery_router(sessions, clock):
    router = APIRouter()

    @router.get("/api/exams/popular")
    def popular(period: Literal["day", "week", "all"] = "day"):
        with sessions()() as session:
            return popular_exams(session, clock(), period)

    @router.get("/api/me/recent-exams")
    def recent(request: Request, limit: int = Query(default=20, ge=1, le=20)):
        with sessions()() as session:
            user = require_user(session, request, clock())
            return recent_exams(session, user.id, limit)

    @router.post("/api/me/recent-exams/{exam_id}")
    def view(request: Request, exam_id: str = Path(min_length=1, max_length=128)):
        with sessions().begin() as session:
            user = require_user(session, request, clock())
            if request.headers.get("origin") != os.environ.get("APP_ORIGIN", "http://127.0.0.1:5173"):
                raise HTTPException(403, "Nguồn yêu cầu không hợp lệ.")
            record_view(session, user.id, exam_id, clock())
            return {"saved": True}

    @router.get("/api/me/in-progress-attempts")
    def ongoing(request: Request, limit: int = Query(default=20, ge=1, le=20)):
        with sessions()() as session:
            now = clock()
            user = require_user(session, request, now)
            return ongoing_attempts(session, user.id, now, limit)

    return router
