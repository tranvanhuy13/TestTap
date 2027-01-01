"""Bounded cleanup for completed guest attempts; dry-run is the default."""
from datetime import datetime, timezone
import math

from sqlalchemy import select

from .database import Attempt, ExamVersion
from ..exams.discovery import archive_attempt_start

GUEST_RETENTION_SECONDS = 7 * 86400


def completed_at(attempt):
    """Use the server's final submission time, never start/deadline alone."""
    result = attempt.result
    if not isinstance(result, dict) or result.get('accountOwned') is True:
        return None
    value = result.get('submittedAt')
    if not isinstance(value, str) or len(value) > 64:
        return None
    try:
        date = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if date.tzinfo is None:
            return None
        stamp = date.timestamp()
        # ISO serialization rounds float seconds to microseconds.
        if not math.isfinite(stamp) or not attempt.started_at - 1e-6 <= stamp <= attempt.ends_at + 1e-6:
            return None
        return stamp
    except (ValueError, OverflowError, OSError):
        return None


def cleanup_guests(factory, now, *, apply=False, batch_size=100, after=None):
    if not math.isfinite(now) or not 1 <= batch_size <= 1000:
        raise ValueError('Invalid clock or batch size (1–1000).')
    if after is not None and (not isinstance(after, str) or not 1 <= len(after) <= 36):
        raise ValueError('Invalid pagination cursor.')
    cutoff = now - GUEST_RETENTION_SECONDS
    query = select(Attempt).where(Attempt.user_id.is_(None), Attempt.result.is_not(None),
                                  Attempt.started_at <= cutoff)
    if after is not None:
        query = query.where(Attempt.id > after)
    query = query.order_by(Attempt.id).limit(batch_size)
    if apply:
        # Same MySQL row locks as answer/submit; two cleanup processes cannot delete twice.
        query = query.with_for_update()
    with factory.begin() as session:
        rows = list(session.scalars(query))
        version_exams = dict(session.execute(select(ExamVersion.id, ExamVersion.exam_id).where(
            ExamVersion.id.in_({row.version_id for row in rows}))).all()) if apply and rows else {}
        eligible, invalid = 0, 0
        for row in rows:
            finished = completed_at(row)
            if finished is None:
                invalid += 1
                continue
            if finished <= cutoff:
                eligible += 1
                if apply:
                    archive_attempt_start(session, version_exams[row.version_id], row.started_at)
                    session.delete(row)
        return {'mode': 'apply' if apply else 'dry-run', 'retention_seconds': GUEST_RETENTION_SECONDS,
                'cutoff': datetime.fromtimestamp(cutoff, timezone.utc).isoformat(),
                'scanned': len(rows), 'eligible': eligible, 'invalid_skipped': invalid,
                'deleted': eligible if apply else 0,
                'next_cursor': rows[-1].id if len(rows) == batch_size else None}
