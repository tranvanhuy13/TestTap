from datetime import datetime, timezone

from sqlalchemy import select

from .database import Attempt, ExamVersion
from .quick_practice import attempt_content, public_practice


def iso(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat().replace("+00:00", "Z")


def public_exam(version):
    content = version.content
    exam = content["exam"]
    return {"id": version.exam_id, "title": exam["title"], "category": "reading",
            "description": exam["title"], "questionCount": len(content["questions"]),
            "durationSeconds": exam["duration_seconds"], "source": content["source"]["reference"],
            "subject": version.subject, "version": version.version}


def questions(content):
    passages = {p["id"]: p["text"] for p in content["passages"]}
    return [{**{key: q[key] for key in ("id", "stem", "options")},
             "passage": passages.get(q["passage_id"], ""),
             "formatting": q.get("formatting", {})} for q in content["questions"]]


def public_attempt(attempt, version, now):
    content = attempt_content(attempt, version)
    return {"id": attempt.id, "exam": public_exam(version),
            "passage": "\n\n".join(p["text"] for p in content["passages"]),
            "questions": questions(content), "answers": attempt.answers,
            "practice": public_practice(attempt, version),
            "startedAt": iso(attempt.started_at), "endsAt": iso(attempt.ends_at), "serverNow": iso(now),
            "submitted": attempt.result is not None, "accountOwned": attempt.user_id is not None}


def grade(attempt, version, now):
    if attempt.result is not None:
        return attempt.result
    reviewed = []
    content = attempt_content(attempt, version)
    public_questions = {q["id"]: q for q in questions(content)}
    for q in content["questions"]:
        explanation = q["explanation"]
        accepted = q.get("accepted_answers", [q["answer"]])
        reviewed.append({**public_questions[q["id"]],
                         "correctOption": q["answer"], "chosenOption": attempt.answers.get(q["id"]),
                         "correctOptions": accepted,
                         "isCorrect": attempt.answers.get(q["id"]) in accepted,
                         "explanation": explanation["why_correct"],
                         "alternatives": explanation["alternatives"], "evidence": explanation["evidence"]})
    correct = sum(q["isCorrect"] for q in reviewed)
    unanswered = sum(q["chosenOption"] is None for q in reviewed)
    end = min(now, attempt.ends_at)
    # Only newly graded, account-owned, non-empty valid answers certify a day.
    # Existing result snapshots return above and are deliberately not backfilled.
    if (attempt.user_id and attempt.rhythm_eligible_since is not None and end >= attempt.rhythm_eligible_since
            and any(q["chosenOption"] in {o["id"] for o in q["options"]} for q in reviewed)):
        attempt.rhythm_completed_at = end
    attempt.result = {"id": attempt.id, "exam": public_exam(version), "questions": reviewed,
                      "passage": "\n\n".join(p["text"] for p in content["passages"]),
                      "practice": public_practice(attempt, version),
                      "correct": correct, "incorrect": len(reviewed) - correct - unanswered,
                      "unanswered": unanswered, "score": round(10 * correct / len(reviewed), 2),
                      "elapsedSeconds": max(0, int(end - attempt.started_at)), "submittedAt": iso(end),
                      "accountOwned": attempt.user_id is not None}
    return attempt.result


def expire_attempts(factory, now):
    # Same row lock as answer/submit; safe to run from multiple MySQL workers.
    count = 0
    with factory.begin() as session:
        attempts = session.scalars(select(Attempt).where(
            Attempt.ends_at <= now, Attempt.result.is_(None)).order_by(
                Attempt.ends_at, Attempt.id).limit(100).with_for_update()).all()
        for attempt in attempts:
            grade(attempt, session.get(ExamVersion, attempt.version_id), now)
            count += 1
    return count
