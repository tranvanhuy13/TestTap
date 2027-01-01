"""Account-only active practice ledger. All dates use Asia/Ho_Chi_Minh (UTC+7)."""
from datetime import datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from ..core.auth import require_user
from ..db.database import Attempt, ExamVersion, StudyLease, StudyStream, StudyTime, User
from .statistics import REPORT_TIMEZONE

HEARTBEAT_SECONDS = 5
MAX_GAP_SECONDS = 15
LEASE_SECONDS = 30
IDLE_SECONDS = 60


def day_key(stamp):
    return datetime.fromtimestamp(stamp, REPORT_TIMEZONE).date().isoformat()


def split_days(start, end):
    while start < end:
        local = datetime.fromtimestamp(start, REPORT_TIMEZONE)
        midnight = (local.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).timestamp()
        stop = min(end, midnight)
        yield local.date().isoformat(), stop - start
        start = stop


class Heartbeat(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stream: str = Field(min_length=36, max_length=36)
    sequence: int = Field(ge=0, le=2_000_000_000, strict=True)
    activeSeconds: float = Field(ge=0, le=MAX_GAP_SECONDS, allow_inf_nan=False)
    inactiveSeconds: float = Field(default=0, ge=0, le=MAX_GAP_SECONDS, allow_inf_nan=False)
    release: bool = False

    @field_validator("stream")
    @classmethod
    def uuid_stream(cls, value):
        if str(UUID(value)) != value:
            raise ValueError("Canonical UUID required")
        return value


def record_heartbeat(session, user_id, attempt_id, body, now):
    # A permanent parent row serializes lease creation and all tabs, including
    # first heartbeats on distinct attempts. No in-process lock is relied on.
    session.scalar(select(User).where(User.id == user_id).with_for_update())
    attempt = session.scalar(select(Attempt).where(
        Attempt.id == attempt_id, Attempt.user_id == user_id).with_for_update())
    if attempt is None:
        raise HTTPException(404, "Không tìm thấy lượt làm bài.")
    if attempt.result is not None or now >= attempt.ends_at:
        return {"accepted": False, "creditedSeconds": 0, "reason": "ended"}
    if attempt.rhythm_eligible_since is None:
        attempt.rhythm_eligible_since = now
    # Current reads are required under MySQL REPEATABLE READ: authentication has
    # already opened a snapshot before waiting on the parent row lock.
    lease = session.scalar(select(StudyLease).where(StudyLease.user_id == user_id).with_for_update())
    if lease is not None and lease.stream == body.stream:
        if lease.attempt_id != attempt_id:
            raise HTTPException(409, "Luồng đo thuộc lượt làm khác.")
        if body.sequence <= lease.sequence or lease.released:
            return {"accepted": False, "creditedSeconds": 0, "reason": "duplicate"}
    elif session.scalar(select(StudyStream).where(
            StudyStream.user_id == user_id, StudyStream.stream == body.stream).with_for_update()) is not None:
        return {"accepted": False, "creditedSeconds": 0, "reason": "duplicate"}
    elif lease is not None and not lease.released and now - lease.received_at < LEASE_SECONDS:
        return {"accepted": False, "creditedSeconds": 0, "reason": "busy"}
    else:
        # Every acquisition establishes a baseline; first packets cannot claim time.
        if lease is None:
            lease = StudyLease(user_id=user_id)
            session.add(lease)
        lease.stream, lease.attempt_id = body.stream, attempt_id
        session.add(StudyStream(user_id=user_id, stream=body.stream))
        lease.sequence, lease.received_at, lease.released = body.sequence, now, int(body.release)
        return {"accepted": True, "creditedSeconds": 0}
    gap = now - lease.received_at
    credit = min(body.activeSeconds, gap) if 0 < gap <= MAX_GAP_SECONDS else 0
    # The right-aligned interval is bounded by server receipt time and deadline.
    end = now - body.inactiveSeconds
    start = max(end - credit, attempt.started_at, lease.received_at)
    for day, seconds in split_days(start, end):
        row = session.scalar(select(StudyTime).where(
            StudyTime.attempt_id == attempt_id, StudyTime.day == day).with_for_update())
        if row is None:
            session.add(StudyTime(attempt_id=attempt_id, day=day, seconds=seconds))
        else:
            row.seconds += seconds
    lease.sequence, lease.received_at, lease.released = body.sequence, now, int(body.release)
    return {"accepted": True, "creditedSeconds": max(0, end - start)}


def streak_summary(dates, today):
    valid = sorted(set(date for date in dates if date <= today))
    best = run = 0
    previous = None
    for date in valid:
        run = run + 1 if previous and (date - previous).days == 1 else 1
        best = max(best, run)
        previous = date
    current = 0
    cursor = today if today in valid else today - timedelta(days=1)
    valid_set = set(valid)
    while cursor in valid_set:
        current += 1
        cursor -= timedelta(days=1)
    week = today - timedelta(days=today.weekday())
    return {"streak": current, "best": best,
            "learned": sum(week <= date <= today for date in valid),
            "weekStart": week.isoformat(),
            "weekDays": [(week + timedelta(days=i)).isoformat() for i in range(7)]}


def report(session, user_id, now, year):
    today = datetime.fromtimestamp(now, REPORT_TIMEZONE).date()
    year = today.year if year is None else year
    if not 1970 <= year <= today.year:
        raise HTTPException(422, "Năm không hợp lệ.")
    completions = list(session.execute(select(Attempt, ExamVersion).join(
        ExamVersion, Attempt.version_id == ExamVersion.id).where(
            Attempt.user_id == user_id, Attempt.rhythm_completed_at.is_not(None),
            Attempt.rhythm_completed_at <= now)))
    completion_dates = [datetime.fromtimestamp(a.rhythm_completed_at, REPORT_TIMEZONE).date() for a, _ in completions]
    summary = streak_summary(completion_dates, today)
    by_day = {}

    def activity(day, attempt, version, seconds=0):
        end = min(attempt.ends_at, now) if attempt.result is None else datetime.fromisoformat(
            attempt.result["submittedAt"].replace("Z", "+00:00")).timestamp()
        certified = attempt.rhythm_completed_at is not None and day_key(attempt.rhythm_completed_at) == day
        ended = (attempt.result is not None or now >= attempt.ends_at) and day_key(end) <= day
        by_day.setdefault(day, {})[attempt.id] = {
            "id": attempt.id, "title": version.content["exam"]["title"],
            "activeSeconds": round(seconds, 3), "validCompletion": certified,
            "status": "completed" if certified else "ended" if ended else "in-progress"}

    for attempt, version in completions:
        day = day_key(attempt.rhythm_completed_at)
        if day.startswith(str(year)) or day >= summary["weekStart"]:
            activity(day, attempt, version)
    # An open attempt is visible with zero measured seconds even before the
    # first interaction. Opening it still contributes no time or completion.
    for attempt, version in session.execute(select(Attempt, ExamVersion).join(
            ExamVersion, Attempt.version_id == ExamVersion.id).where(
                Attempt.user_id == user_id, Attempt.result.is_(None), Attempt.ends_at > now)):
        day = day_key(attempt.started_at)
        if day.startswith(str(year)) or day >= summary["weekStart"]:
            activity(day, attempt, version)
    time_rows = session.execute(select(StudyTime, Attempt, ExamVersion).join(
        Attempt, StudyTime.attempt_id == Attempt.id).join(ExamVersion, Attempt.version_id == ExamVersion.id).where(
            Attempt.user_id == user_id, StudyTime.day <= today.isoformat()))
    years = {today.year, *(date.year for date in completion_dates)}
    for time, attempt, version in time_rows:
        years.add(int(time.day[:4]))
        if time.day.startswith(str(year)) or time.day >= summary["weekStart"]:
            activity(time.day, attempt, version, time.seconds)
    return {"source": "server", "today": today.isoformat(), "year": year,
            "availableYears": sorted(years, reverse=True), "summary": summary,
            "policy": {"idleSeconds": IDLE_SECONDS, "heartbeatSeconds": HEARTBEAT_SECONDS,
                       "maxGapSeconds": MAX_GAP_SECONDS, "leaseSeconds": LEASE_SECONDS},
            "days": [{"date": date, "activities": list(items.values())} for date, items in sorted(by_day.items())]}


def rhythm_router(sessions, clock):
    router = APIRouter()

    @router.get("/api/me/study-rhythm")
    def get_report(request: Request, year: int | None = None):
        with sessions()() as session:
            user = require_user(session, request, clock())
            return report(session, user.id, clock(), year)

    @router.post("/api/attempts/{attempt_id}/study-heartbeat")
    def heartbeat(attempt_id: str, body: Heartbeat, request: Request):
        with sessions().begin() as session:
            user = require_user(session, request, clock())
            return record_heartbeat(session, user.id, attempt_id, body, clock())

    return router
