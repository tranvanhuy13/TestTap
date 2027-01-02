"""Coverage of untimed per-question study mode, strict answer isolation, ownership and stats isolation."""
import copy
import json
import os
from pathlib import Path
import random
import tempfile
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, inspect, select, text

from app.core.auth import digest
from app.core.operations import RequestLimiter
from app.db.database import (
    Attempt,
    AuthSession,
    Base,
    ExamVersion,
    StudySession,
    User,
    WithdrawnExam,
    database,
)
from app.db.migrations import migrate
from app.exams.catalog import withdraw_exam
from app.exams.importer import content_hash, publish
from app.exams.quick_practice import groups
from app.exams.study_mode import configure_study
from app.main import create_app


def multi_question_fixture(count=6, *, passage_size=0, practice=None):
    package = json.loads(
        (Path(__file__).resolve().parents[2] / "contracts/examples/english-import.sample.json")
        .read_text(encoding="utf-8")
    )
    template = copy.deepcopy(package["questions"][0])
    package["passages"] = []
    package["questions"] = []
    if passage_size:
        for group_idx in range((count + passage_size - 1) // passage_size):
            package["passages"].append({
                "id": f"p{group_idx + 1}",
                "title": f"Passage {group_idx + 1}",
                "text": f"Synthetic study passage {group_idx + 1}.",
                "source_pages": [1],
            })
    for index in range(count):
        question = copy.deepcopy(template)
        options = copy.deepcopy(question["options"])
        correct_id = options[index % len(options)]["id"]
        question.update(
            id=f"q{index + 1}",
            passage_id=f"p{index // passage_size + 1}" if passage_size else None,
            stem=f"Synthetic study question {index + 1}",
            options=options,
            answer=correct_id,
        )
        question.pop("accepted_answers", None)
        question["explanation"] = {
            "status": "approved",
            "why_correct": f"SECRET_WHY_CORRECT_Q{index + 1}",
            "alternatives": {
                opt["id"]: f"SECRET_ALT_Q{index + 1}_{opt['id']}"
                for opt in options
                if opt["id"] != correct_id
            },
            "evidence": f"SECRET_EVIDENCE_Q{index + 1}",
        }
        package["questions"].append(question)
    package["exam"].update(
        id=f"study-{uuid4()}",
        title="Synthetic Study Mode Exam",
        duration_seconds=1800,
        scoring_policy="single-choice-equal-10-v1",
        practice=practice if practice is not None else {"shuffle_questions": True, "shuffle_options": True},
    )
    package["source"].update(rights_status="approved", original_sha256="a" * 64)
    package["review"].update(status="approved", reviewer="Synthetic study reviewer")
    package["review"]["reviewed_content_sha256"] = content_hash(package)
    return package


class StudyModeConfigureTests(unittest.TestCase):
    def test_passage_groups_are_not_split_when_subsetting_or_shuffling(self):
        package = multi_question_fixture(9, passage_size=3)
        cfg = configure_study(package, shuffle_questions=True, shuffle_options=True, question_count=6, rng=random.Random(7))
        self.assertEqual(len(cfg["questionIds"]), 6)
        ids = cfg["questionIds"]
        for group in groups(package):
            expected = [q["id"] for q in group]
            actual = [qid for qid in ids if qid in expected]
            if actual:
                self.assertEqual(actual, expected)
                self.assertEqual(ids.index(actual[-1]) - ids.index(actual[0]), len(actual) - 1)

        with self.assertRaises(ValueError):
            configure_study(package, question_count=2, rng=random.Random(7))

    def test_shuffle_capability_guards(self):
        package = multi_question_fixture(4, practice={"shuffle_questions": False, "shuffle_options": False})
        with self.assertRaises(ValueError):
            configure_study(package, shuffle_questions=True)
        with self.assertRaises(ValueError):
            configure_study(package, shuffle_options=True)
        cfg = configure_study(package, shuffle_questions=False, shuffle_options=False)
        self.assertEqual(cfg["questionIds"], ["q1", "q2", "q3", "q4"])


class StudyModeApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.engine, self.factory = database(
            os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{self.temp.name}/study.sqlite"
        )
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(self.engine.dispose)
        migrate(self.engine)
        self.package = multi_question_fixture(4)
        self.exam_id = self.package["exam"]["id"]
        self.version_id = publish(self.factory, self.package)
        self.now = 1_760_000_000.0
        self.app = create_app(self.factory, clock=lambda: self.now, secure_cookie=False)
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        self.user_ids = []
        self.extra_exam_ids = []

    def tearDown(self):
        all_exam_ids = [self.exam_id, *self.extra_exam_ids]
        with self.factory.begin() as session:
            versions = list(session.scalars(select(ExamVersion.id).where(ExamVersion.exam_id.in_(all_exam_ids))))
            if versions:
                session.execute(delete(StudySession).where(StudySession.version_id.in_(versions)))
                session.execute(delete(Attempt).where(Attempt.version_id.in_(versions)))
            session.execute(delete(WithdrawnExam).where(WithdrawnExam.exam_id.in_(all_exam_ids)))
            session.execute(delete(ExamVersion).where(ExamVersion.exam_id.in_(all_exam_ids)))
            if self.user_ids:
                session.execute(delete(AuthSession).where(AuthSession.user_id.in_(self.user_ids)))
                session.execute(delete(User).where(User.id.in_(self.user_ids)))

    def create_user_session(self):
        uid = str(uuid4())
        token = uuid4().hex
        self.user_ids.append(uid)
        with self.factory.begin() as session:
            session.add(User(id=uid, google_sub=uid, name="Study Learner", email=f"{uid}@example.test"))
            session.flush()
            session.add(AuthSession(token_hash=digest(token), user_id=uid, expires_at=self.now + 86400))
        return uid, token

    def test_guest_creation_zero_answer_leak_and_single_question_reveal(self):
        created = self.client.post("/api/study-sessions", json={"examId": self.exam_id})
        self.assertEqual(created.status_code, 201, created.text)
        body = created.json()
        sid = body["id"]
        self.assertFalse(body["accountOwned"])
        self.assertEqual(body["checks"], {})
        self.assertEqual(body["summary"], {"total": 4, "checked": 0, "correct": 0, "incorrect": 0, "remaining": 4})

        # Zero answer keys or explanations in POST or GET before checking.
        fetched = self.client.get(f"/api/study-sessions/{sid}")
        self.assertEqual(fetched.status_code, 200)
        for text_payload in (created.text, fetched.text):
            for forbidden in (
                "correctOption",
                "correctOptions",
                "explanation",
                "why_correct",
                "alternatives",
                "evidence",
                "SECRET_WHY_CORRECT_Q1",
                "SECRET_WHY_CORRECT_Q2",
                "SECRET_EVIDENCE_Q1",
                '"answer":',
            ):
                self.assertNotIn(forbidden, text_payload)

        # Check ONLY q1 (correct answer for q1 is 'A' since index 0 % 4 == 0).
        check_res = self.client.post(
            f"/api/study-sessions/{sid}/check",
            json={"questionId": "q1", "optionId": "A"},
        )
        self.assertEqual(check_res.status_code, 200, check_res.text)
        reveal = check_res.json()
        self.assertEqual(reveal["questionId"], "q1")
        self.assertEqual(reveal["chosenOption"], "A")
        self.assertEqual(reveal["correctOption"], "A")
        self.assertEqual(reveal["correctOptions"], ["A"])
        self.assertTrue(reveal["isCorrect"])
        self.assertEqual(reveal["explanation"], "SECRET_WHY_CORRECT_Q1")
        self.assertEqual(reveal["evidence"], "SECRET_EVIDENCE_Q1")
        self.assertIn("B", reveal["alternatives"])
        self.assertEqual(reveal["summary"], {"total": 4, "checked": 1, "correct": 1, "incorrect": 0, "remaining": 3})

        # Single-question check response must NEVER leak q2..q4 answers/explanations.
        for qnum in (2, 3, 4):
            self.assertNotIn(f"SECRET_WHY_CORRECT_Q{qnum}", check_res.text)
            self.assertNotIn(f"SECRET_EVIDENCE_Q{qnum}", check_res.text)

        # Reloading GET reveals ONLY q1 in checks, never q2..q4.
        reloaded = self.client.get(f"/api/study-sessions/{sid}")
        self.assertEqual(reloaded.status_code, 200)
        reloaded_body = reloaded.json()
        self.assertEqual(list(reloaded_body["checks"].keys()), ["q1"])
        self.assertEqual(reloaded_body["summary"], {"total": 4, "checked": 1, "correct": 1, "incorrect": 0, "remaining": 3})
        for q in reloaded_body["questions"]:
            self.assertNotIn("correctOption", q)
            self.assertNotIn("explanation", q)
        for qnum in (2, 3, 4):
            self.assertNotIn(f"SECRET_WHY_CORRECT_Q{qnum}", reloaded.text)
            self.assertNotIn(f"SECRET_EVIDENCE_Q{qnum}", reloaded.text)

        # Check q2 with a WRONG option ('A', while correct is 'B'), then retry with 'B' -> idempotent first-check!
        wrong = self.client.post(
            f"/api/study-sessions/{sid}/check",
            json={"questionId": "q2", "optionId": "A"},
        ).json()
        self.assertFalse(wrong["isCorrect"])
        self.assertEqual(wrong["chosenOption"], "A")
        self.assertEqual(wrong["correctOption"], "B")
        self.assertEqual(wrong["summary"], {"total": 4, "checked": 2, "correct": 1, "incorrect": 1, "remaining": 2})

        retry = self.client.post(
            f"/api/study-sessions/{sid}/check",
            json={"questionId": "q2", "optionId": "B"},
        ).json()
        self.assertEqual(retry, wrong)

    def test_cookie_security_defaults(self):
        with TestClient(create_app(self.factory)) as client:
            response = client.post("/api/study-sessions", json={"examId": self.exam_id})
            self.assertEqual(response.status_code, 201)
            cookie = response.headers["set-cookie"].lower()
            for flag in ("httponly", "secure", "samesite=strict"):
                self.assertIn(flag, cookie)

    def test_account_ownership_and_cross_user_isolation(self):
        _, token1 = self.create_user_session()
        _, token2 = self.create_user_session()

        # Account user 1 creates a study session.
        self.client.cookies.set("testtap_auth", token1)
        created = self.client.post("/api/study-sessions", json={"examId": self.exam_id})
        self.assertEqual(created.status_code, 201)
        account_sid = created.json()["id"]
        self.assertTrue(created.json()["accountOwned"])

        # Another browser with same user's auth cookie (no guest cookie) can access & check.
        with TestClient(self.app) as same_user:
            same_user.cookies.set("testtap_auth", token1)
            self.assertEqual(same_user.get(f"/api/study-sessions/{account_sid}").status_code, 200)
            self.assertEqual(
                same_user.post(
                    f"/api/study-sessions/{account_sid}/check",
                    json={"questionId": "q1", "optionId": "A"},
                ).status_code,
                200,
            )

        # Different user gets 404 on GET and check.
        with TestClient(self.app) as other_user:
            other_user.cookies.set("testtap_auth", token2)
            self.assertEqual(other_user.get(f"/api/study-sessions/{account_sid}").status_code, 404)
            self.assertEqual(
                other_user.post(
                    f"/api/study-sessions/{account_sid}/check",
                    json={"questionId": "q1", "optionId": "A"},
                ).status_code,
                404,
            )

        # Anonymous/other guest gets 404 on account session.
        with TestClient(self.app) as anon:
            self.assertEqual(anon.get(f"/api/study-sessions/{account_sid}").status_code, 404)
            self.assertEqual(
                anon.post(
                    f"/api/study-sessions/{account_sid}/check",
                    json={"questionId": "q1", "optionId": "A"},
                ).status_code,
                404,
            )

        # Guest session cannot be accessed by another guest or another account.
        with TestClient(self.app) as guest_owner:
            guest_sid = guest_owner.post("/api/study-sessions", json={"examId": self.exam_id}).json()["id"]
            with TestClient(self.app) as other_guest:
                self.assertEqual(other_guest.get(f"/api/study-sessions/{guest_sid}").status_code, 404)
                self.assertEqual(
                    other_guest.post(
                        f"/api/study-sessions/{guest_sid}/check",
                        json={"questionId": "q1", "optionId": "A"},
                    ).status_code,
                    404,
                )
            with TestClient(self.app) as user_other:
                user_other.cookies.set("testtap_auth", token2)
                self.assertEqual(user_other.get(f"/api/study-sessions/{guest_sid}").status_code, 404)

    def test_withdrawn_exam_rejected_and_existing_session_preserved(self):
        created = self.client.post("/api/study-sessions", json={"examId": self.exam_id})
        self.assertEqual(created.status_code, 201)
        existing_sid = created.json()["id"]

        with self.factory.begin() as session:
            withdraw_exam(session, self.exam_id)

        self.assertEqual(self.client.post("/api/study-sessions", json={"examId": self.exam_id}).status_code, 404)
        # Existing session keeps its immutable ExamVersion.
        self.assertEqual(self.client.get(f"/api/study-sessions/{existing_sid}").status_code, 200)
        self.assertEqual(
            self.client.post(
                f"/api/study-sessions/{existing_sid}/check",
                json={"questionId": "q1", "optionId": "A"},
            ).status_code,
            200,
        )

    def test_validation_and_subset_boundaries(self):
        created = self.client.post(
            "/api/study-sessions",
            json={"examId": self.exam_id, "questionCount": 2, "shuffleQuestions": True, "shuffleOptions": True},
        )
        self.assertEqual(created.status_code, 201, created.text)
        body = created.json()
        sid = body["id"]
        self.assertEqual(len(body["questions"]), 2)
        self.assertTrue(body["shuffleQuestions"])
        self.assertTrue(body["shuffleOptions"])

        # Reload preserves exact subset and option order.
        reloaded = self.client.get(f"/api/study-sessions/{sid}").json()
        self.assertEqual(reloaded["questions"], body["questions"])

        # Question outside selected subset or invalid option returns 400.
        selected_ids = {q["id"] for q in body["questions"]}
        excluded_id = next(qid for qid in ("q1", "q2", "q3", "q4") if qid not in selected_ids)
        self.assertEqual(
            self.client.post(f"/api/study-sessions/{sid}/check", json={"questionId": excluded_id, "optionId": "A"}).status_code,
            400,
        )
        first_id = body["questions"][0]["id"]
        self.assertEqual(
            self.client.post(f"/api/study-sessions/{sid}/check", json={"questionId": first_id, "optionId": "Z"}).status_code,
            400,
        )

        # Invalid questionCount / unknown fields / missing exam.
        self.assertEqual(self.client.post("/api/study-sessions", json={"examId": self.exam_id, "questionCount": 0}).status_code, 422)
        self.assertEqual(self.client.post("/api/study-sessions", json={"examId": self.exam_id, "questionCount": -1}).status_code, 422)
        self.assertEqual(self.client.post("/api/study-sessions", json={"examId": self.exam_id, "unknown": 1}).status_code, 422)
        self.assertEqual(self.client.post("/api/study-sessions", json={"examId": "missing"}).status_code, 404)
        self.assertEqual(
            self.client.post("/api/study-sessions", json={"examId": self.exam_id}, headers={"Origin": "https://evil.example"}).status_code,
            403,
        )

    def test_isolated_from_attempts_statistics_study_rhythm_and_popular(self):
        _, token = self.create_user_session()
        self.client.cookies.set("testtap_auth", token)
        created = self.client.post("/api/study-sessions", json={"examId": self.exam_id})
        self.assertEqual(created.status_code, 201)
        sid = created.json()["id"]

        for q in created.json()["questions"]:
            res = self.client.post(
                f"/api/study-sessions/{sid}/check",
                json={"questionId": q["id"], "optionId": q["options"][0]["id"]},
            )
            self.assertEqual(res.status_code, 200)

        attempts = self.client.get("/api/me/attempts").json()
        self.assertEqual(attempts["total"], 0)
        self.assertEqual(attempts["items"], [])

        stats = self.client.get("/api/me/statistics").json()
        self.assertEqual(stats["submittedCount"], 0)
        self.assertEqual(stats["totalQuestions"], 0)
        self.assertIsNone(stats["averageScore"])

        rhythm = self.client.get("/api/me/study-rhythm").json()
        self.assertEqual(rhythm["days"], [])
        self.assertEqual(rhythm["summary"]["streak"], 0)

        ongoing_res = self.client.get("/api/me/in-progress-attempts")
        self.assertEqual(ongoing_res.status_code, 200)
        self.assertEqual(ongoing_res.json()["items"], [])

        popular = self.client.get("/api/exams/popular?period=all").json()
        self.assertNotIn(self.exam_id, [item["exam"]["id"] for item in popular["items"]])

    def test_expired_auth_cookie_returns_401_and_accepted_answers_supported(self):
        with TestClient(self.app) as expired_client:
            expired_client.cookies.set("testtap_auth", "invalid-or-expired-token")
            res = expired_client.post("/api/study-sessions", json={"examId": self.exam_id})
            self.assertEqual(res.status_code, 401)

        pkg = multi_question_fixture(2)
        pkg["questions"][0]["accepted_answers"] = ["A", "C"]
        pkg["questions"][0]["explanation"]["alternatives"].pop("C", None)
        pkg["review"]["reviewed_content_sha256"] = content_hash(pkg)
        self.extra_exam_ids.append(pkg["exam"]["id"])
        publish(self.factory, pkg)
        created = self.client.post("/api/study-sessions", json={"examId": pkg["exam"]["id"]})
        self.assertEqual(created.status_code, 201)
        sid = created.json()["id"]
        checked = self.client.post(f"/api/study-sessions/{sid}/check", json={"questionId": "q1", "optionId": "C"}).json()
        self.assertTrue(checked["isCorrect"])
        self.assertEqual(checked["correctOptions"], ["A", "C"])

    def test_rate_limit_applies_to_create_but_not_check(self):
        limiter = RequestLimiter(limits={"study_sessions": 2}, clock=lambda: 0.0)
        with TestClient(create_app(self.factory, clock=lambda: self.now, secure_cookie=False, limiter=limiter)) as client:
            first = client.post("/api/study-sessions", json={"examId": self.exam_id})
            second = client.post("/api/study-sessions", json={"examId": self.exam_id})
            third = client.post("/api/study-sessions", json={"examId": self.exam_id})
            self.assertEqual(first.status_code, 201)
            self.assertEqual(second.status_code, 201)
            self.assertEqual(third.status_code, 429)
            self.assertIn("Retry-After", third.headers)

            # Checking questions on an existing session is never throttled by this gate.
            sid = first.json()["id"]
            for q in first.json()["questions"]:
                self.assertEqual(
                    client.post(
                        f"/api/study-sessions/{sid}/check",
                        json={"questionId": q["id"], "optionId": "A"},
                    ).status_code,
                    200,
                )

    def test_sqlite_migration_idempotency_for_study_sessions(self):
        with tempfile.TemporaryDirectory() as tmp:
            engine, factory = database(f"sqlite:///{Path(tmp, 'mig.sqlite').as_posix()}")
            try:
                migrate(engine)
                with engine.begin() as connection:
                    connection.execute(text("DROP TABLE study_sessions"))
                with TestClient(create_app(factory, secure_cookie=False)) as client:
                    self.assertEqual(client.get("/api/health/ready").status_code, 503)
                    migrate(engine)
                    migrate(engine)
                    self.assertEqual(client.get("/api/health/ready").status_code, 200)
                inspector = inspect(engine)
                self.assertIn("study_sessions", inspector.get_table_names())
                index_names = {idx["name"] for idx in inspector.get_indexes("study_sessions")}
                self.assertIn("ix_study_sessions_owner_hash", index_names)
                self.assertIn("ix_study_sessions_user_id", index_names)
                with engine.connect() as connection:
                    self.assertEqual(connection.execute(text("PRAGMA integrity_check")).scalar(), "ok")
                    self.assertEqual(connection.execute(text("PRAGMA foreign_key_check")).fetchall(), [])
            finally:
                engine.dispose()


if __name__ == "__main__":
    unittest.main()
