"""Publication visibility independent of historical attempt versions."""
from sqlalchemy import select

from ..db.database import ExamVersion, WithdrawnExam


def listed_exam():
    return ExamVersion.exam_id.not_in(select(WithdrawnExam.exam_id))


def withdraw_exam(session, exam_id):
    # Lock all versions of this logical exam to serialize repeated withdrawals.
    versions = list(session.scalars(select(ExamVersion.id).where(
        ExamVersion.exam_id == exam_id).with_for_update()))
    if not versions:
        raise ValueError("Không tìm thấy đề để gỡ.")
    if session.get(WithdrawnExam, exam_id, with_for_update=True) is None:
        session.add(WithdrawnExam(exam_id=exam_id))
