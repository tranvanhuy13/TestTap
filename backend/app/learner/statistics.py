"""Account-only reporting over immutable results, filtered before pagination."""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select, func

from ..db.database import Attempt
from .topic_analytics import analyze_topics


REPORT_TIMEZONE = timezone(timedelta(hours=7))


def account_results(user_id, now, period, subject, search=""):
    if period not in {"all", "7d", "30d"}:
        raise HTTPException(422, "Khoảng thời gian không hợp lệ.")
    # The JSON snapshot preserves the exam metadata used when grading.
    query = select(Attempt.result).where(Attempt.user_id == user_id, Attempt.result.is_not(None))
    if subject:
        query = query.where(Attempt.result["exam"]["subject"].as_string() == subject)
    if search.strip():
        query = query.where(Attempt.result["exam"]["title"].as_string().icontains(search.strip(), autoescape=True))
    if period != "all":
        today = datetime.fromtimestamp(now, REPORT_TIMEZONE).replace(hour=0, minute=0, second=0, microsecond=0)
        start = today - timedelta(days=int(period[:-1]) - 1)
        # grade() stores canonical UTC ISO strings. Omit Z from the boundaries so
        # fractional timestamps at midnight are included consistently by MySQL.
        lower = start.astimezone(timezone.utc).isoformat().replace("+00:00", "")
        upper = (today + timedelta(days=1)).astimezone(timezone.utc).isoformat().replace("+00:00", "")
        submitted = Attempt.result["submittedAt"].as_string()
        query = query.where(submitted >= lower, submitted < upper)
    # Removing Z makes a whole second sort before its fractional timestamps.
    return query.order_by(func.replace(Attempt.result["submittedAt"].as_string(), "Z", "").desc(), Attempt.id.desc())


def summarize(rows):
    subjects = {}
    for row in rows:
        subjects.setdefault(row["exam"]["subject"], []).append(row["score"])
    analytics = analyze_topics(rows)
    return {
        "submittedCount": len(rows),
        "averageScore": round(sum(r["score"] for r in rows) / len(rows), 2) if rows else None,
        "totalSeconds": sum(r["elapsedSeconds"] for r in rows),
        "totalQuestions": sum(len(r["questions"]) for r in rows),
        "correctCount": sum(r["correct"] for r in rows),
        "incorrectCount": sum(r["incorrect"] for r in rows),
        "unansweredCount": sum(r["unanswered"] for r in rows),
        "avgSecondsPerQuestion": analytics["avgSecondsPerQuestion"],
        "bySubject": [{"subject": subject, "submittedCount": len(values),
                       "averageScore": round(sum(values) / len(values), 2)}
                      for subject, values in sorted(subjects.items())],
        "byCategory": analytics["byCategory"],
        "weakAreas": analytics["weakAreas"],
        "recentAttempts": [{"id": r["id"], "title": r["exam"]["title"], "score": r["score"],
                            "submittedAt": r["submittedAt"]} for r in reversed(rows[:8])],
    }
