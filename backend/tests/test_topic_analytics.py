import copy
from datetime import datetime, timezone
import os
import tempfile
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.auth import digest
from app.db.database import Attempt, AuthSession, Base, ExamVersion, User, WithdrawnExam, database
from app.exams.catalog import withdraw_exam
from app.exams.importer import content_hash, publish
from app.learner.statistics import summarize
from app.main import create_app
import test_api


def _synthetic_row(
    *,
    subject="english",
    category="reading",
    questions=4,
    correct=2,
    incorrect=1,
    unanswered=1,
    score=5.0,
    elapsed_seconds=120,
    submitted_at="2026-12-18T05:00:00Z",
    title="Synthetic exam",
):
    exam = {"title": title}
    if subject is not None:
        exam["subject"] = subject
    if category is not None:
        exam["category"] = category
    return {
        "id": str(uuid4()),
        "exam": exam,
        "questions": [{"id": f"q{i + 1}"} for i in range(questions)],
        "correct": correct,
        "incorrect": incorrect,
        "unanswered": unanswered,
        "score": score,
        "elapsedSeconds": elapsed_seconds,
        "submittedAt": submitted_at,
    }


def _build_package(
    exam_id: str,
    *,
    version: int = 1,
    subject: str = "english",
    category: str = "reading",
    title: str = "Exam",
    duration_seconds: int = 600,
    topics: list[str] | None = None,
    question_count: int = 1,
):
    package = test_api.fixture()
    package["exam"].update(
        id=exam_id,
        version=version,
        subject=subject,
        category=category,
        title=title,
        duration_seconds=duration_seconds,
    )
    if topics is not None:
        package["exam"]["topics"] = topics
    base_q = package["questions"][0]
    package["questions"] = []
    for idx in range(question_count):
        q = copy.deepcopy(base_q)
        q["id"] = f"q{idx + 1}"
        package["questions"].append(q)
    package["review"]["reviewed_content_sha256"] = content_hash(package)
    return package


class TopicAnalyticsUnitTests(unittest.TestCase):
    def test_empty_rows_backwards_compatible(self):
        result = summarize([])
        self.assertEqual(result["submittedCount"], 0)
        self.assertIsNone(result["averageScore"])
        self.assertIsNone(result["avgSecondsPerQuestion"])
        self.assertEqual(result["byCategory"], [])
        self.assertEqual(result["weakAreas"], [])
        self.assertEqual(result["bySubject"], [])
        self.assertEqual(result["recentAttempts"], [])

    def test_accuracy_pace_math_and_defaults(self):
        rows = [
            _synthetic_row(
                subject="english",
                category="grammar",
                questions=5,
                correct=3,
                incorrect=2,
                unanswered=0,
                score=6.0,
                elapsed_seconds=150,
            ),
            _synthetic_row(
                subject="english",
                category="grammar",
                questions=5,
                correct=4,
                incorrect=0,
                unanswered=1,
                score=8.0,
                elapsed_seconds=200,
            ),
            # Missing category falls back to "general"; empty subject falls back to "english"
            _synthetic_row(
                subject="",
                category=None,
                questions=4,
                correct=2,
                incorrect=2,
                unanswered=0,
                score=5.0,
                elapsed_seconds=90,
            ),
        ]
        result = summarize(rows)
        # Overall: (150 + 200 + 90) / (5 + 5 + 4) = 440 / 14 = 31.428... -> 31.4
        self.assertEqual(result["avgSecondsPerQuestion"], 31.4)
        self.assertEqual(len(result["byCategory"]), 2)

        first, second = result["byCategory"]
        # 50.0% comes before 70.0%
        self.assertEqual((first["subject"], first["category"]), ("english", "general"))
        self.assertEqual(first["submittedCount"], 1)
        self.assertEqual(first["totalQuestions"], 4)
        self.assertEqual(first["correctCount"], 2)
        self.assertEqual(first["incorrectCount"], 2)
        self.assertEqual(first["unansweredCount"], 0)
        self.assertEqual(first["accuracyPercent"], 50.0)
        self.assertEqual(first["averageScore"], 5.0)
        self.assertEqual(first["avgSecondsPerQuestion"], 22.5)

        self.assertEqual((second["subject"], second["category"]), ("english", "grammar"))
        self.assertEqual(second["submittedCount"], 2)
        self.assertEqual(second["totalQuestions"], 10)
        self.assertEqual(second["correctCount"], 7)
        self.assertEqual(second["incorrectCount"], 2)
        self.assertEqual(second["unansweredCount"], 1)
        self.assertEqual(second["accuracyPercent"], 70.0)
        self.assertEqual(second["averageScore"], 7.0)
        self.assertEqual(second["avgSecondsPerQuestion"], 35.0)

        # Direct summarize() attaches empty recommendedExams without mutating byCategory
        self.assertNotIn("recommendedExams", result["byCategory"][0])
        self.assertEqual(len(result["weakAreas"]), 2)
        self.assertEqual(result["weakAreas"][0]["recommendedExams"], [])

    def test_weakest_first_tie_breakers_and_threshold(self):
        rows = [
            # Strong (>= 80%): excluded from weakAreas
            _synthetic_row(subject="math", category="algebra", questions=5, correct=4, incorrect=1, unanswered=0, score=8.0),
            _synthetic_row(subject="english", category="vocabulary", questions=10, correct=9, incorrect=1, unanswered=0, score=9.0),
            # Weak (< 80%): tied at 50% -> higher totalQuestions first, then (subject, category) asc
            _synthetic_row(subject="physics", category="optics", questions=4, correct=2, incorrect=2, unanswered=0, score=5.0),
            _synthetic_row(subject="math", category="calculus", questions=8, correct=4, incorrect=4, unanswered=0, score=5.0),
            _synthetic_row(subject="english", category="reading", questions=4, correct=2, incorrect=2, unanswered=0, score=5.0),
            # Even weaker at 40%
            _synthetic_row(subject="chemistry", category="organic", questions=5, correct=2, incorrect=3, unanswered=0, score=4.0),
            # Borderline 79.9% (799/1000 -> 79.9) -> still weak, but 5th weakest so capped out of top 3
            _synthetic_row(subject="english", category="grammar", questions=1000, correct=799, incorrect=201, unanswered=0, score=7.99),
        ]
        result = summarize(rows)
        ordered_keys = [(c["subject"], c["category"]) for c in result["byCategory"]]
        self.assertEqual(
            ordered_keys,
            [
                ("chemistry", "organic"),   # 40.0%
                ("math", "calculus"),       # 50.0%, 8 questions
                ("english", "reading"),     # 50.0%, 4 questions, "english" < "physics"
                ("physics", "optics"),      # 50.0%, 4 questions
                ("english", "grammar"),     # 79.9%
                ("math", "algebra"),        # 80.0%
                ("english", "vocabulary"),  # 90.0%
            ],
        )
        # Top 3 weak areas only (< 80%)
        self.assertEqual(
            [(w["subject"], w["category"]) for w in result["weakAreas"]],
            [
                ("chemistry", "organic"),
                ("math", "calculus"),
                ("english", "reading"),
            ],
        )

    def test_all_strong_returns_empty_weak_areas(self):
        rows = [
            _synthetic_row(subject="english", category="reading", questions=5, correct=4, incorrect=1, unanswered=0, score=8.0),
            _synthetic_row(subject="math", category="calculus", questions=10, correct=10, incorrect=0, unanswered=0, score=10.0),
        ]
        result = summarize(rows)
        self.assertEqual(len(result["byCategory"]), 2)
        self.assertEqual(result["weakAreas"], [])

    def test_zero_question_row_safe(self):
        rows = [_synthetic_row(questions=0, correct=0, incorrect=0, unanswered=0, score=0.0, elapsed_seconds=10)]
        result = summarize(rows)
        self.assertIsNone(result["avgSecondsPerQuestion"])
        self.assertEqual(len(result["byCategory"]), 1)
        self.assertIsNone(result["byCategory"][0]["avgSecondsPerQuestion"])
        self.assertEqual(result["weakAreas"], [])


class TopicAnalyticsApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.engine, self.factory = database(
            os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{self.temp.name}/topic.sqlite"
        )
        Base.metadata.create_all(self.engine)
        self.now = datetime(2026, 12, 18, 5, tzinfo=timezone.utc).timestamp()
        self.app = create_app(self.factory, clock=lambda: self.now, secure_cookie=False)
        self.client = TestClient(self.app)
        self.uid, self.other_uid = str(uuid4()), str(uuid4())
        self.owner_hash = digest("synthetic-owner-" + self.uid)
        self.token, self.other_token = uuid4().hex, uuid4().hex
        self.exam_ids: list[str] = []
        self.version_ids: list[str] = []
        with self.factory.begin() as session:
            for uid, token in [(self.uid, self.token), (self.other_uid, self.other_token)]:
                session.add(User(id=uid, google_sub=uid, email=f"{uid[:8]}@example.test", name="Topic QA"))
                session.flush()
                session.add(AuthSession(token_hash=digest(token), user_id=uid, expires_at=self.now + 86400))
        self.client.cookies.set("testtap_auth", self.token)

    def tearDown(self):
        with self.factory.begin() as session:
            session.execute(delete(Attempt).where(Attempt.user_id.in_([self.uid, self.other_uid])))
            if self.exam_ids:
                session.execute(delete(WithdrawnExam).where(WithdrawnExam.exam_id.in_(self.exam_ids)))
                session.execute(delete(ExamVersion).where(ExamVersion.exam_id.in_(self.exam_ids)))
            session.execute(delete(AuthSession).where(AuthSession.user_id.in_([self.uid, self.other_uid])))
            session.execute(delete(User).where(User.id.in_([self.uid, self.other_uid])))
        self.client.close()
        self.engine.dispose()
        self.temp.cleanup()

    def _publish_exam(self, **kwargs):
        exam_id = kwargs.pop("exam_id", f"topic-test-{uuid4().hex[:8]}")
        pkg = _build_package(exam_id, **kwargs)
        version_id = publish(self.factory, pkg)
        if exam_id not in self.exam_ids:
            self.exam_ids.append(exam_id)
        self.version_ids.append(version_id)
        return exam_id, version_id

    def _insert_attempt(self, version_id, result, user_id=None):
        with self.factory.begin() as session:
            session.add(
                Attempt(
                    id=result["id"],
                    owner_hash=self.owner_hash,
                    user_id=user_id or self.uid,
                    version_id=version_id,
                    started_at=self.now - 200,
                    ends_at=self.now + 200,
                    answers={},
                    result=result,
                )
            )

    def test_zero_attempts_statistics_backwards_compatible(self):
        response = self.client.get("/api/me/statistics")
        self.assertEqual(response.status_code, 200)
        stats = response.json()
        self.assertEqual(stats["submittedCount"], 0)
        self.assertIsNone(stats["averageScore"])
        self.assertIsNone(stats["avgSecondsPerQuestion"])
        self.assertEqual(stats["byCategory"], [])
        self.assertEqual(stats["weakAreas"], [])

    def test_recommendations_latest_version_fallback_filters_and_exclude_withdrawn(self):
        # Publish 4 grammar exams: withdraw the 1st, upgrade the 2nd to v2, keep 3rd & 4th
        e_gram_withdrawn, _ = self._publish_exam(
            exam_id="a-eng-grammar-withdrawn", subject="english", category="grammar", title="Withdrawn Grammar"
        )
        e_gram_v2, v_gram_v1 = self._publish_exam(
            exam_id="b-eng-grammar-upgraded", version=1, subject="english", category="grammar",
            title="Grammar Old v1", duration_seconds=600, question_count=1
        )
        self._publish_exam(
            exam_id=e_gram_v2, version=2, subject="english", category="grammar",
            title="Grammar Latest v2", duration_seconds=900, question_count=2
        )
        e_gram_keep, _ = self._publish_exam(
            exam_id="c-eng-grammar-keep", subject="english", category="grammar",
            title="Grammar Active 2", duration_seconds=1200, question_count=3
        )
        self._publish_exam(
            exam_id="d-eng-grammar-extra", subject="english", category="grammar",
            title="Grammar Active 3", duration_seconds=1200, question_count=1
        )
        with self.factory.begin() as session:
            withdraw_exam(session, e_gram_withdrawn)

        # Publish math exams ONLY in algebra/calculus (no exact "geometry" category -> fallback to same subject)
        e_math_topic, _ = self._publish_exam(
            exam_id="a-math-topic-match", subject="math", category="algebra",
            topics=["geometry"], title="Math Algebra with Geometry Topic", duration_seconds=1800, question_count=2
        )
        e_math_other, _ = self._publish_exam(
            exam_id="b-math-fallback", subject="math", category="calculus",
            title="Math Calculus Fallback", duration_seconds=2400, question_count=2
        )

        # Insert weak english/grammar (40%), weak math/geometry (60%), strong physics/mechanics (90%, older than 7d)
        self._insert_attempt(
            v_gram_v1,
            _synthetic_row(
                subject="english", category="grammar", questions=5, correct=2, incorrect=3, unanswered=0,
                score=4.0, elapsed_seconds=225, submitted_at="2026-12-18T04:00:00Z",
            ),
        )
        self._insert_attempt(
            v_gram_v1,
            _synthetic_row(
                subject="math", category="geometry", questions=5, correct=3, incorrect=2, unanswered=0,
                score=6.0, elapsed_seconds=300, submitted_at="2026-12-17T04:00:00Z",
            ),
        )
        self._insert_attempt(
            v_gram_v1,
            _synthetic_row(
                subject="physics", category="mechanics", questions=10, correct=9, incorrect=1, unanswered=0,
                score=9.0, elapsed_seconds=400, submitted_at="2026-12-10T04:00:00Z",
            ),
        )

        stats = self.client.get("/api/me/statistics").json()
        self.assertEqual(stats["avgSecondsPerQuestion"], round(925 / 20, 1))
        self.assertEqual(
            [(c["subject"], c["category"]) for c in stats["byCategory"]],
            [("english", "grammar"), ("math", "geometry"), ("physics", "mechanics")],
        )
        self.assertEqual(len(stats["weakAreas"]), 2)

        eng_weak = stats["weakAreas"][0]
        self.assertEqual((eng_weak["subject"], eng_weak["category"]), ("english", "grammar"))
        eng_recs = eng_weak["recommendedExams"]
        self.assertEqual(len(eng_recs), 2)
        self.assertEqual([r["id"] for r in eng_recs], [e_gram_v2, e_gram_keep])
        self.assertEqual(
            eng_recs[0],
            {
                "id": e_gram_v2,
                "title": "Grammar Latest v2",
                "subject": "english",
                "category": "grammar",
                "questionCount": 2,
                "durationSeconds": 900,
            },
        )
        self.assertNotIn(e_gram_withdrawn, [r["id"] for r in eng_recs])

        # Fallback: no exact math/geometry exam exists, so same-subject math exams are returned
        math_weak = stats["weakAreas"][1]
        self.assertEqual((math_weak["subject"], math_weak["category"]), ("math", "geometry"))
        self.assertEqual([r["id"] for r in math_weak["recommendedExams"]], [e_math_topic, e_math_other])

        # Respects period=7d filter (excludes physics attempt from Dec 10)
        stats_7d = self.client.get("/api/me/statistics?period=7d").json()
        self.assertEqual(stats_7d["submittedCount"], 2)
        self.assertEqual(stats_7d["avgSecondsPerQuestion"], 52.5)
        self.assertEqual(
            [(c["subject"], c["category"]) for c in stats_7d["byCategory"]],
            [("english", "grammar"), ("math", "geometry")],
        )

        # Respects subject=math filter
        stats_math = self.client.get("/api/me/statistics?subject=math").json()
        self.assertEqual(stats_math["submittedCount"], 1)
        self.assertEqual(stats_math["avgSecondsPerQuestion"], 60.0)
        self.assertEqual([(c["subject"], c["category"]) for c in stats_math["byCategory"]], [("math", "geometry")])
        self.assertEqual(len(stats_math["weakAreas"]), 1)

        # Respects subject=physics filter where all categories >= 80% -> weakAreas == []
        stats_phys = self.client.get("/api/me/statistics?subject=physics").json()
        self.assertEqual(stats_phys["submittedCount"], 1)
        self.assertEqual(stats_phys["byCategory"][0]["accuracyPercent"], 90.0)
        self.assertEqual(stats_phys["weakAreas"], [])

        # Empty filter result
        stats_empty = self.client.get("/api/me/statistics?subject=chemistry").json()
        self.assertEqual(stats_empty["submittedCount"], 0)
        self.assertIsNone(stats_empty["avgSecondsPerQuestion"])
        self.assertEqual(stats_empty["byCategory"], [])
        self.assertEqual(stats_empty["weakAreas"], [])

        # Cross-account isolation
        with TestClient(self.app) as other:
            other.cookies.set("testtap_auth", self.other_token)
            other_stats = other.get("/api/me/statistics").json()
            self.assertIsNone(other_stats["avgSecondsPerQuestion"])
            self.assertEqual(other_stats["byCategory"], [])
            self.assertEqual(other_stats["weakAreas"], [])


if __name__ == "__main__":
    unittest.main()
