"""Topic/category weakness analytics, pace metrics, and exam recommendations."""
from sqlalchemy import and_, func, select

from ..core.subjects import normalize_subject
from ..db.database import ExamVersion
from ..exams.catalog import listed_exam
from ..exams.service import public_exam

WEAK_ACCURACY_THRESHOLD = 80.0
MAX_WEAK_AREAS = 3
DEFAULT_RECOMMENDATIONS_PER_AREA = 2


def _avg_pace(total_seconds: int | float, total_questions: int) -> float | None:
    if total_questions <= 0:
        return None
    return round(max(0, total_seconds) / total_questions, 1)


def analyze_topics(rows: list[dict]) -> dict:
    """Compute overall pace, per-(subject, category) performance, and top weak areas.

    Pure function over immutable Attempt.result rows so callers (including unit tests
    calling statistics.summarize directly) do not require a database session.
    """
    total_seconds = sum(max(0, row.get("elapsedSeconds", 0)) for row in rows)
    total_questions = sum(len(row.get("questions") or []) for row in rows)

    groups: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        exam = row.get("exam") or {}
        subject = (exam.get("subject") or "").strip() or "english"
        category = (exam.get("category") or "").strip() or "general"
        groups.setdefault((subject, category), []).append(row)

    by_category: list[dict] = []
    for (subject, category), group_rows in groups.items():
        submitted_count = len(group_rows)
        group_questions = sum(len(r.get("questions") or []) for r in group_rows)
        group_correct = sum(r.get("correct", 0) for r in group_rows)
        group_incorrect = sum(r.get("incorrect", 0) for r in group_rows)
        group_unanswered = sum(r.get("unanswered", 0) for r in group_rows)
        group_seconds = sum(max(0, r.get("elapsedSeconds", 0)) for r in group_rows)
        accuracy_percent = (
            round(100.0 * group_correct / group_questions, 1)
            if group_questions > 0
            else 0.0
        )
        average_score = round(sum(r.get("score", 0) for r in group_rows) / submitted_count, 2)
        by_category.append({
            "subject": subject,
            "category": category,
            "submittedCount": submitted_count,
            "totalQuestions": group_questions,
            "correctCount": group_correct,
            "incorrectCount": group_incorrect,
            "unansweredCount": group_unanswered,
            "accuracyPercent": accuracy_percent,
            "averageScore": average_score,
            "avgSecondsPerQuestion": _avg_pace(group_seconds, group_questions),
        })

    by_category.sort(
        key=lambda item: (
            item["accuracyPercent"],
            -item["totalQuestions"],
            item["subject"],
            item["category"],
        )
    )

    weak_areas = [
        {**item, "recommendedExams": []}
        for item in by_category
        if item["totalQuestions"] > 0 and item["accuracyPercent"] < WEAK_ACCURACY_THRESHOLD
    ][:MAX_WEAK_AREAS]

    return {
        "avgSecondsPerQuestion": _avg_pace(total_seconds, total_questions),
        "byCategory": by_category,
        "weakAreas": weak_areas,
    }


def _to_recommendation(info: dict) -> dict:
    return {
        "id": info["id"],
        "title": info["title"],
        "subject": info["subject"],
        "category": info["category"],
        "questionCount": info["questionCount"],
        "durationSeconds": info["durationSeconds"],
    }


def enrich_weak_area_recommendations(
    session,
    weak_areas: list[dict],
    limit_per_area: int = DEFAULT_RECOMMENDATIONS_PER_AREA,
) -> list[dict]:
    """Attach up to `limit_per_area` latest published, non-withdrawn exams per weak area."""
    if not weak_areas or limit_per_area <= 0:
        return [{**area, "recommendedExams": []} for area in weak_areas]

    target_subjects = sorted({normalize_subject(area.get("subject")) for area in weak_areas})
    latest_sub = (
        select(ExamVersion.exam_id, func.max(ExamVersion.version).label("version"))
        .where(listed_exam())
        .group_by(ExamVersion.exam_id)
        .subquery()
    )
    query = (
        select(ExamVersion)
        .join(
            latest_sub,
            and_(
                ExamVersion.exam_id == latest_sub.c.exam_id,
                ExamVersion.version == latest_sub.c.version,
            ),
        )
        .where(ExamVersion.subject.in_(target_subjects))
        .order_by(ExamVersion.exam_id.asc())
    )

    by_subject: dict[str, list[dict]] = {}
    for version in session.scalars(query).all():
        info = public_exam(version)
        by_subject.setdefault(info["subject"], []).append(info)

    enriched: list[dict] = []
    for area in weak_areas:
        subject = normalize_subject(area.get("subject"))
        category = (area.get("category") or "").strip() or "general"
        candidates = by_subject.get(subject, [])
        exact = [item for item in candidates if item["category"] == category]
        if exact:
            selected = exact[:limit_per_area]
        else:
            topic_matches = [item for item in candidates if category in (item.get("topics") or [])]
            others = [item for item in candidates if category not in (item.get("topics") or [])]
            selected = (topic_matches + others)[:limit_per_area]
        enriched.append({
            **area,
            "recommendedExams": [_to_recommendation(item) for item in selected],
        })
    return enriched
