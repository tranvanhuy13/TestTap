import hashlib
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from app.db.database import Attempt, AuthSession, ExamFeedback, FeedbackPromptState, User, database
from app.exams.importer import publish
from app.main import create_app
from app.db.migrations import migrate
from app.db.retention import cleanup_guests
from test_api import fixture
DAY = 86400


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        db_path = Path(self.tmp.name) / "feedback.sqlite"
        self.engine, self.factory = database(f"sqlite:///{db_path.as_posix()}")
        migrate(self.engine)
        self.exam = fixture()
        publish(self.factory, self.exam)
        self.now = [1_767_000_000.0]
        self.app = create_app(factory=self.factory, clock=lambda: self.now[0], secure_cookie=False)
        self.client = TestClient(self.app)

    def tearDown(self):
        self.engine.dispose()
        self.tmp.cleanup()

    def _complete_attempt(self, client: TestClient) -> str:
        started = client.post("/api/attempts", json={"examId": self.exam["exam"]["id"]})
        self.assertEqual(started.status_code, 201, started.text)
        attempt_id = started.json()["id"]
        submitted = client.post(f"/api/attempts/{attempt_id}/submit")
        self.assertEqual(submitted.status_code, 200, submitted.text)
        return attempt_id

    def _eligibility(self, client: TestClient, attempt_id: str) -> dict:
        res = client.get("/api/feedback/eligibility", params={"attemptId": attempt_id})
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()

    def test_guest_first_submission_and_submit_cooldown_and_idempotency(self):
        attempt_id = self._complete_attempt(self.client)
        prompt = self._eligibility(self.client, attempt_id)
        self.assertTrue(prompt["eligible"])
        self.assertEqual(prompt["reason"], "first_submission_eligible")

        payload = {
            "attemptId": attempt_id,
            "rating": 4,
            "selectedTags": ["clean_ui", "clear_explanations"],
            "continueIntent": "definitely",
            "comment": "  Lời giải rất rõ ràng.  ",
            "promptVersion": "v1",
        }
        created = self.client.post("/api/feedback", json=payload)
        self.assertEqual(created.status_code, 201, created.text)
        body = created.json()
        self.assertTrue(body["saved"])
        self.assertFalse(body["alreadySubmitted"])
        self.assertEqual(body["cooldown"]["minAdditionalAttempts"], 5)

        # Reload same result -> already submitted
        prompt_after = self._eligibility(self.client, attempt_id)
        self.assertFalse(prompt_after["eligible"])
        self.assertEqual(prompt_after["reason"], "already_submitted_for_attempt")

        # Duplicate submit is idempotent (200, no extra row)
        dup = self.client.post("/api/feedback", json=payload)
        self.assertEqual(dup.status_code, 200)
        self.assertTrue(dup.json()["alreadySubmitted"])
        self.assertEqual(dup.json()["id"], body["id"])
        with self.factory() as session:
            self.assertEqual(session.scalar(select(func.count()).select_from(ExamFeedback)), 1)
            row = session.scalar(select(ExamFeedback))
            self.assertEqual(row.comment, "Lời giải rất rõ ràng.")
            self.assertIsNone(row.user_id)
            self.assertIsNotNone(row.guest_session_hash)

        # Next attempt right away -> cooldown active
        attempt_2 = self._complete_attempt(self.client)
        prompt_2 = self._eligibility(self.client, attempt_2)
        self.assertFalse(prompt_2["eligible"])
        self.assertEqual(prompt_2["reason"], "cooldown_after_submit")

        # Advance 31 days without 5 additional attempts -> still cooled down
        self.now[0] += 31 * DAY
        prompt_2_later = self._eligibility(self.client, attempt_2)
        self.assertFalse(prompt_2_later["eligible"])
        self.assertEqual(prompt_2_later["minAdditionalAttempts"], 4)

        # Complete 4 more attempts (total +5 since submit) -> eligible again
        last_id = attempt_2
        for _ in range(4):
            last_id = self._complete_attempt(self.client)
        prompt_ready = self._eligibility(self.client, last_id)
        self.assertTrue(prompt_ready["eligible"])

    def test_dismiss_escalating_cooldown_7_30_90_days(self):
        a1 = self._complete_attempt(self.client)
        d1 = self.client.post("/api/feedback/dismiss", json={"attemptId": a1})
        self.assertEqual(d1.status_code, 200)
        self.assertEqual(d1.json()["cooldown"]["cooldownDays"], 7)
        self.assertEqual(d1.json()["cooldown"]["dismissCount"], 1)

        # Hidden before 7 days
        self.now[0] += 6 * DAY
        self.assertFalse(self._eligibility(self.client, a1)["eligible"])

        # Eligible after 7 days
        self.now[0] += 2 * DAY
        self.assertTrue(self._eligibility(self.client, a1)["eligible"])

        # 2nd dismiss -> 30 days
        d2 = self.client.post("/api/feedback/dismiss", json={"attemptId": a1})
        self.assertEqual(d2.status_code, 200)
        self.assertEqual(d2.json()["cooldown"]["cooldownDays"], 30)
        self.assertEqual(d2.json()["cooldown"]["dismissCount"], 2)
        self.now[0] += 29 * DAY
        self.assertFalse(self._eligibility(self.client, a1)["eligible"])
        self.now[0] += 2 * DAY
        self.assertTrue(self._eligibility(self.client, a1)["eligible"])

        # 3rd dismiss -> 90 days
        d3 = self.client.post("/api/feedback/dismiss", json={"attemptId": a1})
        self.assertEqual(d3.status_code, 200)
        self.assertEqual(d3.json()["cooldown"]["cooldownDays"], 90)
        self.assertEqual(d3.json()["cooldown"]["dismissCount"], 3)
        self.now[0] += 89 * DAY
        self.assertFalse(self._eligibility(self.client, a1)["eligible"])
        self.now[0] += 2 * DAY
        self.assertTrue(self._eligibility(self.client, a1)["eligible"])

    def test_ownership_unsubmitted_and_validation_guards(self):
        started = self.client.post("/api/attempts", json={"examId": self.exam["exam"]["id"]})
        attempt_id = started.json()["id"]

        # Cannot submit feedback before submitting attempt
        early = self.client.post("/api/feedback", json={"attemptId": attempt_id, "rating": 5})
        self.assertEqual(early.status_code, 409)

        self.client.post(f"/api/attempts/{attempt_id}/submit")

        # Another guest cannot submit or dismiss
        other = TestClient(self.app)
        self.assertEqual(other.post("/api/feedback", json={"attemptId": attempt_id, "rating": 5}).status_code, 404)
        self.assertEqual(other.post("/api/feedback/dismiss", json={"attemptId": attempt_id}).status_code, 404)

        # Validation errors: invalid rating, wrong tag branch, too many tags, >300 comment
        self.assertEqual(self.client.post("/api/feedback", json={"attemptId": attempt_id, "rating": 0}).status_code, 422)
        self.assertEqual(self.client.post("/api/feedback", json={"attemptId": attempt_id, "rating": 6}).status_code, 422)
        self.assertEqual(
            self.client.post("/api/feedback", json={"attemptId": attempt_id, "rating": 2, "selectedTags": ["clean_ui"]}).status_code,
            422,
        )
        self.assertEqual(
            self.client.post("/api/feedback", json={"attemptId": attempt_id, "rating": 5, "selectedTags": ["content_or_key_issue"]}).status_code,
            422,
        )
        self.assertEqual(
            self.client.post(
                "/api/feedback",
                json={
                    "attemptId": attempt_id,
                    "rating": 5,
                    "selectedTags": ["clean_ui", "smooth_timer_nav", "clear_explanations", "thpt_aligned"],
                },
            ).status_code,
            422,
        )
        self.assertEqual(
            self.client.post("/api/feedback", json={"attemptId": attempt_id, "rating": 3, "comment": "x" * 301}).status_code,
            422,
        )

    def test_authenticated_user_feedback_and_guest_retention_preserves_feedback(self):
        # 1. Guest submits feedback, then retention deletes expired guest attempt after 7+ days
        guest_attempt = self._complete_attempt(self.client)
        self.assertEqual(
            self.client.post("/api/feedback", json={"attemptId": guest_attempt, "rating": 5, "selectedTags": ["guest_friendly"]}).status_code,
            201,
        )
        self.now[0] += 8 * DAY
        cleanup = cleanup_guests(self.factory, self.now[0], apply=True)
        self.assertEqual(cleanup["deleted"], 1)
        with self.factory() as session:
            fb = session.scalar(select(ExamFeedback))
            self.assertIsNotNone(fb)
            self.assertIsNone(fb.attempt_id)

        # 2. Authenticated user submits feedback -> stored under user_id and user:<id> state
        token = "user-session-token-123"
        user_id = str(uuid4())
        with self.factory.begin() as session:
            session.add(User(id=user_id, google_sub="sub-fb-1", name="Tester", email="tester@example.com"))
            session.flush()
            session.add(
                AuthSession(
                    token_hash=hashlib.sha256(token.encode()).hexdigest(),
                    user_id=user_id,
                    expires_at=self.now[0] + 7 * DAY,
                )
            )
        authed = TestClient(self.app)
        authed.cookies.set("testtap_auth", token)
        user_attempt = self._complete_attempt(authed)
        r = authed.post(
            "/api/feedback",
            json={"attemptId": user_attempt, "rating": 2, "selectedTags": ["brief_explanations"], "continueIntent": "maybe"},
        )
        self.assertEqual(r.status_code, 201)
        with self.factory() as session:
            state = session.get(FeedbackPromptState, f"user:{user_id}")
            self.assertIsNotNone(state)
            self.assertEqual(state.last_action, "submitted")

    def test_criteria_ratings_and_optional_email(self):
        attempt_id = self._complete_attempt(self.client)
        # Reject invalid email
        bad_email = self.client.post(
            "/api/feedback",
            json={
                "attemptId": attempt_id,
                "criteriaRatings": {"ui_experience": 5, "exam_quality": 4},
                "email": "not-an-email",
            },
        )
        self.assertEqual(bad_email.status_code, 422)

        # Reject unknown criterion key
        bad_criteria = self.client.post(
            "/api/feedback",
            json={
                "attemptId": attempt_id,
                "criteriaRatings": {"unknown_key": 5},
            },
        )
        self.assertEqual(bad_criteria.status_code, 422)

        # Accept criteriaRatings without explicit rating + valid optional email
        ok = self.client.post(
            "/api/feedback",
            json={
                "attemptId": attempt_id,
                "criteriaRatings": {
                    "ui_experience": 5,
                    "exam_quality": 4,
                    "explanation_clarity": 5,
                    "overall_satisfaction": 4,
                },
                "email": "  hocsinh@example.com  ",
            },
        )
        self.assertEqual(ok.status_code, 201)
        with self.factory() as session:
            fb = session.scalar(select(ExamFeedback).where(ExamFeedback.attempt_id == attempt_id))
            self.assertIsNotNone(fb)
            self.assertEqual(fb.rating, 5)
            self.assertEqual(
                fb.criteria_ratings,
                {
                    "ui_experience": 5,
                    "exam_quality": 4,
                    "explanation_clarity": 5,
                    "overall_satisfaction": 4,
                },
            )
            self.assertEqual(fb.contact_email, "hocsinh@example.com")

    def test_additive_migration_and_readiness_on_existing_sqlite(self):
        with self.engine.begin() as conn:
            conn.execute(text("DROP TABLE exam_feedback"))
            conn.execute(text("DROP TABLE feedback_prompt_states"))
        self.assertEqual(self.client.get("/api/health/ready").status_code, 503)
        migrate(self.engine)
        self.assertEqual(self.client.get("/api/health/ready").status_code, 200)


if __name__ == "__main__":
    unittest.main()
