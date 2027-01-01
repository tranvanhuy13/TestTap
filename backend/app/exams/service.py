from datetime import datetime, timezone

from sqlalchemy import select

from ..db.database import Attempt, ExamVersion
from .quick_practice import attempt_content, public_practice
from ..core.subjects import default_category, normalize_subject


def iso(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat().replace("+00:00", "Z")


def _public_asset(asset):
    item = {
        "id": asset["id"],
        "kind": asset.get("kind", "figure"),
        "mime": asset["mime"],
        "url": asset.get("url") or f"/api/assets/{asset['sha256']}",
        "alt": asset["alt"],
    }
    if asset.get("width") is not None:
        item["width"] = asset["width"]
    if asset.get("height") is not None:
        item["height"] = asset["height"]
    if asset.get("caption"):
        item["caption"] = asset["caption"]
    return item


def _content_format(content):
    return content["exam"].get("content_format", "plain")


def public_exam(version):
    content = version.content
    exam = content["exam"]
    subject = normalize_subject(version.subject or exam.get("subject"))
    category = exam.get("category") or default_category(subject)
    exam_format = exam.get("exam_format") or ("full_exam" if exam["duration_seconds"] >= 2400 else "quick_drill")
    topics = exam.get("topics") or []
    return {
        "id": version.exam_id,
        "title": exam["title"],
        "category": category,
        "description": exam.get("description") or exam["title"],
        "questionCount": len(content["questions"]),
        "durationSeconds": exam["duration_seconds"],
        "source": content["source"]["reference"],
        "subject": subject,
        "version": version.version,
        "examFormat": exam_format,
        "topics": topics,
        "contentFormat": _content_format(content),
        "hasReferenceSheet": bool(exam.get("reference_sheet")),
        "hasFigures": bool(content.get("assets")),
    }


def questions(content):
    assets_by_id = {asset["id"]: _public_asset(asset) for asset in content.get("assets", [])}
    passages = {p["id"]: p for p in content["passages"]}
    items = []
    for q in content["questions"]:
        passage = passages.get(q["passage_id"]) if q.get("passage_id") is not None else None
        public_options = []
        for option in q["options"]:
            opt = {"id": option["id"], "text": option["text"]}
            if option.get("asset_id") and option["asset_id"] in assets_by_id:
                opt["asset"] = assets_by_id[option["asset_id"]]
            public_options.append(opt)
        question_assets = [assets_by_id[aid] for aid in q.get("asset_ids", []) if aid in assets_by_id]
        passage_assets = (
            [assets_by_id[aid] for aid in passage.get("asset_ids", []) if aid in assets_by_id]
            if passage else []
        )
        entry = {
            "id": q["id"],
            "stem": q["stem"],
            "options": public_options,
            "passage": passage["text"] if passage else "",
            "formatting": q.get("formatting", {}),
        }
        if passage and passage.get("title"):
            entry["passageTitle"] = passage["title"]
        if passage and passage.get("kind"):
            entry["passageKind"] = passage["kind"]
        if passage_assets:
            entry["passageAssets"] = passage_assets
        if question_assets:
            entry["assets"] = question_assets
        items.append(entry)
    return items


def public_attempt(attempt, version, now):
    content = attempt_content(attempt, version)
    return {"id": attempt.id, "exam": public_exam(version),
            "passage": "\n\n".join(p["text"] for p in content["passages"]),
            "contentFormat": _content_format(content),
            "referenceSheet": content["exam"].get("reference_sheet"),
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
                      "contentFormat": _content_format(content),
                      "referenceSheet": content["exam"].get("reference_sheet"),
                      "practice": public_practice(attempt, version),
                      "gradingStatus": "graded", "maxScore": 10,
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
