import copy
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import IntegrityError

from app.core.operations import RequestLimiter
from app.db.database import AuthSession, QuestionReport, User, database
from app.db.migrations import migrate
from app.db.retention import cleanup_guests
from app.exams.importer import content_hash, publish
from app.main import create_app
from test_api import fixture

DAY = 86400


def two_question_exam():
    pkg = fixture()
    q2 = copy.deepcopy(pkg["questions"][0])
    q2["id"] = f"{q2['id']}-second"
    q2["stem"] = "Synthetic second question for reporting tests?"
    pkg["questions"].append(q2)
    pkg["review"]["reviewed_content_sha256"] = content_hash(pkg)
    return pkg


class QuestionReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        db_path = Path(self.tmp.name) / "question-reports.sqlite"
        self.engine, self.factory = database(f"sqlite:///{db_path.as_posix()}")
        migrate(self.engine)
        self.exam = two_question_exam()
        publish(self.factory, self.exam)
        self.now = [1_767_000_000.0]
        self.app = create_app(factory=self.factory, clock=lambda: self.now[0], secure_cookie=False)
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.engine.dispose()
        self.tmp.cleanup()

    def _create_user_client(self, *, email: str, name: str) -> tuple[str, TestClient]:
        user_id = str(uuid4())
        token = f"token-{uuid4()}"
        with self.factory.begin() as session:
            session.add(User(id=user_id, google_sub=f"sub-{user_id}", name=name, email=email))
            session.flush()
            session.add(
                AuthSession(
                    token_hash=hashlib.sha256(token.encode()).hexdigest(),
                    user_id=user_id,
                    expires_at=self.now[0] + 7 * DAY,
                )
            )
        client = TestClient(self.app)
        client.cookies.set("testtap_auth", token)
        self.addCleanup(client.close)
        return user_id, client

    def _start_and_submit(self, client: TestClient, start_options: dict | None = None) -> tuple[str, list[dict]]:
        payload = {"examId": self.exam["exam"]["id"], **(start_options or {})}
        started = client.post("/api/attempts", json=payload)
        self.assertEqual(started.status_code, 201, started.text)
        attempt_data = started.json()
        attempt_id = attempt_data["id"]
        submitted = client.post(f"/api/attempts/{attempt_id}/submit")
        self.assertEqual(submitted.status_code, 200, submitted.text)
        return attempt_id, attempt_data["questions"]

    def test_guest_report_creation_idempotency_and_retention(self):
        attempt_id, questions = self._start_and_submit(self.client)
        q1 = questions[0]
        q2 = questions[1]

        created = self.client.post(
            "/api/question-reports",
            json={
                "attemptId": attempt_id,
                "questionId": q1["id"],
                "questionNumber": 99,  # Server derives canonical 1-based number from attempt_content.
                "reason": "wrong_answer",
                "detail": "  Đáp án đúng phải là B thay vì A.  ",
            },
        )
        self.assertEqual(created.status_code, 201, created.text)
        body = created.json()
        self.assertTrue(body["saved"])
        self.assertFalse(body["alreadyReported"])
        self.assertEqual(body["status"], "open")

        # Duplicate report for same (attemptId, questionId) is idempotent (200, no extra row).
        dup = self.client.post(
            "/api/question-reports",
            json={
                "attemptId": attempt_id,
                "questionId": q1["id"],
                "reason": "other",
                "detail": "Gửi lại lần 2",
            },
        )
        self.assertEqual(dup.status_code, 200, dup.text)
        self.assertTrue(dup.json()["alreadyReported"])
        self.assertEqual(dup.json()["id"], body["id"])

        # Reporting a different question in the same attempt succeeds with 201 and blank detail -> None.
        second = self.client.post(
            "/api/question-reports",
            json={
                "attemptId": attempt_id,
                "questionId": q2["id"],
                "reason": "typo_or_formula",
                "detail": "    ",
            },
        )
        self.assertEqual(second.status_code, 201, second.text)
        self.assertFalse(second.json()["alreadyReported"])

        with self.factory() as session:
            self.assertEqual(session.scalar(select(func.count()).select_from(QuestionReport)), 2)
            first_row = session.get(QuestionReport, body["id"])
            second_row = session.get(QuestionReport, second.json()["id"])
            self.assertIsNotNone(first_row)
            self.assertEqual(first_row.question_number, 1)
            self.assertEqual(first_row.detail, "Đáp án đúng phải là B thay vì A.")
            self.assertIsNone(first_row.user_id)
            self.assertIsNotNone(first_row.guest_session_hash)
            self.assertEqual(second_row.question_number, 2)
            self.assertIsNone(second_row.detail)

        # Guest retention deletes attempt after 7+ days, preserving reports with attempt_id=NULL.
        self.now[0] += 8 * DAY
        cleanup = cleanup_guests(self.factory, self.now[0], apply=True)
        self.assertEqual(cleanup["deleted"], 1)
        with self.factory() as session:
            rows = list(session.scalars(select(QuestionReport)))
            self.assertEqual(len(rows), 2)
            self.assertTrue(all(row.attempt_id is None for row in rows))

    def test_account_ownership_and_cross_user_isolation(self):
        user_id, owner_client = self._create_user_client(email="student@example.test", name="Học sinh A")
        _, other_user_client = self._create_user_client(email="other@example.test", name="Học sinh B")
        other_guest = TestClient(self.app)
        self.addCleanup(other_guest.close)

        attempt_id, questions = self._start_and_submit(owner_client)
        q_id = questions[0]["id"]

        # Unrelated guest and unrelated logged-in user cannot report on owner's attempt.
        self.assertEqual(
            other_guest.post(
                "/api/question-reports",
                json={"attemptId": attempt_id, "questionId": q_id, "reason": "broken_image"},
            ).status_code,
            404,
        )
        self.assertEqual(
            other_user_client.post(
                "/api/question-reports",
                json={"attemptId": attempt_id, "questionId": q_id, "reason": "broken_image"},
            ).status_code,
            404,
        )

        # Owner succeeds and links user_id without guest_session_hash.
        created = owner_client.post(
            "/api/question-reports",
            json={"attemptId": attempt_id, "questionId": q_id, "reason": "unclear_explanation"},
        )
        self.assertEqual(created.status_code, 201, created.text)
        with self.factory() as session:
            row = session.get(QuestionReport, created.json()["id"])
            self.assertEqual(row.user_id, user_id)
            self.assertIsNone(row.guest_session_hash)

    def test_unsubmitted_409_invalid_question_400_and_validation_422(self):
        started = self.client.post("/api/attempts", json={"examId": self.exam["exam"]["id"]})
        self.assertEqual(started.status_code, 201)
        attempt_data = started.json()
        attempt_id = attempt_data["id"]
        valid_q_id = attempt_data["questions"][0]["id"]

        # Before submission -> 409
        early = self.client.post(
            "/api/question-reports",
            json={"attemptId": attempt_id, "questionId": valid_q_id, "reason": "wrong_answer"},
        )
        self.assertEqual(early.status_code, 409)

        # Submit attempt
        self.assertEqual(self.client.post(f"/api/attempts/{attempt_id}/submit").status_code, 200)

        # Invalid questionId -> 400
        bad_q = self.client.post(
            "/api/question-reports",
            json={"attemptId": attempt_id, "questionId": "nonexistent-q-999", "reason": "wrong_answer"},
        )
        self.assertEqual(bad_q.status_code, 400)

        # Invalid reason -> 422
        bad_reason = self.client.post(
            "/api/question-reports",
            json={"attemptId": attempt_id, "questionId": valid_q_id, "reason": "not_a_reason"},
        )
        self.assertEqual(bad_reason.status_code, 422)

        # Detail > 500 chars after trim -> 422
        long_detail = self.client.post(
            "/api/question-reports",
            json={
                "attemptId": attempt_id,
                "questionId": valid_q_id,
                "reason": "other",
                "detail": "x" * 501,
            },
        )
        self.assertEqual(long_detail.status_code, 422)

        # Extra unexpected field -> 422
        extra = self.client.post(
            "/api/question-reports",
            json={
                "attemptId": attempt_id,
                "questionId": valid_q_id,
                "reason": "other",
                "unexpected": True,
            },
        )
        self.assertEqual(extra.status_code, 422)

        # Exactly 500 trimmed chars with surrounding whitespace -> accepted (201)
        exact = self.client.post(
            "/api/question-reports",
            json={
                "attemptId": attempt_id,
                "questionId": valid_q_id,
                "reason": "other",
                "detail": "  " + ("a" * 500) + "  ",
            },
        )
        self.assertEqual(exact.status_code, 201, exact.text)

    def test_quick_practice_rejects_question_outside_attempt_subset(self):
        # Publish a 4-question, 40-minute exam so a 10-minute quick attempt picks a strict subset.
        pkg = fixture()
        pkg["exam"]["id"] = "quick-report-exam"
        pkg["exam"]["duration_seconds"] = 2400
        base_q = pkg["questions"][0]
        base_q["passage_id"] = None
        pkg["questions"] = []
        for idx in range(1, 5):
            q = copy.deepcopy(base_q)
            q["id"] = f"qr-q{idx}"
            q["stem"] = f"Question {idx}?"
            pkg["questions"].append(q)
        pkg["review"]["reviewed_content_sha256"] = content_hash(pkg)
        publish(self.factory, pkg)

        started = self.client.post(
            "/api/attempts",
            json={
                "examId": "quick-report-exam",
                "mode": "quick",
                "durationMinutes": 10,
                "shuffleQuestions": False,
                "shuffleOptions": False,
            },
        )
        self.assertEqual(started.status_code, 201, started.text)
        attempt_data = started.json()
        attempt_id = attempt_data["id"]
        included_ids = {q["id"] for q in attempt_data["questions"]}
        excluded_ids = {q["id"] for q in pkg["questions"]} - included_ids
        self.assertTrue(excluded_ids, "Expected at least one question excluded by quick practice")
        self.assertEqual(self.client.post(f"/api/attempts/{attempt_id}/submit").status_code, 200)

        excluded_q = next(iter(excluded_ids))
        rejected = self.client.post(
            "/api/question-reports",
            json={"attemptId": attempt_id, "questionId": excluded_q, "reason": "wrong_answer"},
        )
        self.assertEqual(rejected.status_code, 400)

    def test_rate_limit_on_question_reports(self):
        limiter_now = [0.0]
        limiter = RequestLimiter(
            limits={"attempts": 20, "oauth": 10, "admin": 60, "feedback": 20, "question_reports": 2},
            clock=lambda: limiter_now[0],
        )
        limited_app = create_app(
            factory=self.factory,
            clock=lambda: self.now[0],
            secure_cookie=False,
            limiter=limiter,
        )
        client = TestClient(limited_app)
        self.addCleanup(client.close)

        attempt_id, questions = self._start_and_submit(client)
        for index in range(2):
            res = client.post(
                "/api/question-reports",
                json={"attemptId": attempt_id, "questionId": questions[index]["id"], "reason": "other"},
            )
            self.assertEqual(res.status_code, 201, res.text)

        blocked = client.post(
            "/api/question-reports",
            json={"attemptId": attempt_id, "questionId": questions[0]["id"], "reason": "other"},
        )
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(blocked.headers["Retry-After"], "60")
        self.assertEqual(blocked.headers["Cache-Control"], "no-store")

        limiter_now[0] = 60.0
        recovered = client.post(
            "/api/question-reports",
            json={"attemptId": attempt_id, "questionId": questions[0]["id"], "reason": "other"},
        )
        self.assertEqual(recovered.status_code, 200)
        self.assertTrue(recovered.json()["alreadyReported"])

    def test_admin_list_filter_summary_and_patch_authz(self):
        with patch.dict(os.environ, ADMIN_GOOGLE_EMAILS="admin-qr@gmail.com"):
            _, admin_client = self._create_user_client(email="admin-qr@gmail.com", name="Admin QR")
            _, member_client = self._create_user_client(email="member-qr@example.test", name="Member QR")
            anon_client = TestClient(self.app)
            self.addCleanup(anon_client.close)

            # Seed reports: 1 guest + 1 authenticated user
            guest_attempt, g_questions = self._start_and_submit(self.client)
            r1 = self.client.post(
                "/api/question-reports",
                json={
                    "attemptId": guest_attempt,
                    "questionId": g_questions[0]["id"],
                    "reason": "wrong_answer",
                    "detail": "Guest report",
                },
            ).json()["id"]

            self.now[0] += 10
            member_attempt, m_questions = self._start_and_submit(member_client)
            r2 = member_client.post(
                "/api/question-reports",
                json={
                    "attemptId": member_attempt,
                    "questionId": m_questions[1]["id"],
                    "reason": "broken_image",
                    "detail": "Member report",
                },
            ).json()["id"]

            # Authz checks: anonymous -> 401, non-admin member -> 403
            for client_under_test, expected in [(anon_client, 401), (member_client, 403)]:
                self.assertEqual(client_under_test.get("/api/admin/question-reports").status_code, expected)
                self.assertEqual(
                    client_under_test.patch(
                        f"/api/admin/question-reports/{r1}", json={"status": "resolved"}
                    ).status_code,
                    expected,
                )

            # Admin list all
            listing = admin_client.get("/api/admin/question-reports")
            self.assertEqual(listing.status_code, 200, listing.text)
            payload = listing.json()
            self.assertEqual(payload["total"], 2)
            self.assertEqual(payload["summary"], {"total": 2, "open": 2, "resolved": 0, "dismissed": 0})
            self.assertEqual([item["id"] for item in payload["items"]], [r2, r1])
            self.assertFalse(payload["items"][0]["isGuest"])
            self.assertEqual(payload["items"][0]["user"]["email"], "member-qr@example.test")
            self.assertEqual(payload["items"][0]["examId"], self.exam["exam"]["id"])
            self.assertEqual(payload["items"][0]["examTitle"], self.exam["exam"]["title"])
            self.assertTrue(payload["items"][1]["isGuest"])
            self.assertIsNone(payload["items"][1]["user"])
            self.assertNotIn("guest_session_hash", payload["items"][1])

            # Pagination
            page1 = admin_client.get("/api/admin/question-reports", params={"offset": 0, "limit": 1}).json()
            page2 = admin_client.get("/api/admin/question-reports", params={"offset": 1, "limit": 1}).json()
            self.assertEqual([i["id"] for i in page1["items"]], [r2])
            self.assertEqual([i["id"] for i in page2["items"]], [r1])

            # Update status: r1 -> resolved, r2 -> dismissed
            patch_ok = admin_client.patch(f"/api/admin/question-reports/{r1}", json={"status": "resolved"})
            self.assertEqual(patch_ok.status_code, 200, patch_ok.text)
            self.assertEqual(patch_ok.json(), {"id": r1, "status": "resolved", "updated": True})

            patch_dismiss = admin_client.patch(f"/api/admin/question-reports/{r2}", json={"status": "dismissed"})
            self.assertEqual(patch_dismiss.status_code, 200, patch_dismiss.text)

            # Status filtering & summary counts
            resolved_list = admin_client.get("/api/admin/question-reports", params={"status": "resolved"}).json()
            self.assertEqual(resolved_list["total"], 1)
            self.assertEqual(resolved_list["items"][0]["id"], r1)
            self.assertEqual(
                resolved_list["summary"], {"total": 2, "open": 0, "resolved": 1, "dismissed": 1}
            )
            open_list = admin_client.get("/api/admin/question-reports", params={"status": "open"}).json()
            self.assertEqual(open_list["total"], 0)
            self.assertEqual(open_list["items"], [])

            # Invalid filter / invalid status / missing report -> 422 / 404
            self.assertEqual(
                admin_client.get("/api/admin/question-reports", params={"status": "invalid"}).status_code, 422
            )
            self.assertEqual(
                admin_client.patch(f"/api/admin/question-reports/{r1}", json={"status": "bad"}).status_code, 422
            )
            self.assertEqual(
                admin_client.patch("/api/admin/question-reports/does-not-exist", json={"status": "resolved"}).status_code,
                404,
            )

    def test_sqlite_migration_idempotency_readiness_and_check_constraint(self):
        with self.engine.begin() as conn:
            conn.execute(text("DROP TABLE question_reports"))
        self.assertEqual(self.client.get("/api/health/ready").status_code, 503)

        # Idempotent repeatable migration restores table and readiness.
        migrate(self.engine)
        migrate(self.engine)
        self.assertEqual(self.client.get("/api/health/ready").status_code, 200)

        index_names = {idx["name"] for idx in inspect(self.engine).get_indexes("question_reports")}
        self.assertTrue(
            {"ix_question_reports_status_created", "ix_question_reports_exam_question"}.issubset(index_names)
        )
        with self.engine.connect() as conn:
            self.assertEqual(conn.execute(text("PRAGMA integrity_check")).scalar(), "ok")
            self.assertEqual(conn.execute(text("PRAGMA foreign_key_check")).fetchall(), [])

        # CheckConstraint rejects invalid status at DB layer.
        with self.assertRaises(IntegrityError), self.factory.begin() as session:
            session.add(
                QuestionReport(
                    id=str(uuid4()),
                    attempt_id=None,
                    exam_version_id="v1",
                    question_id="q1",
                    question_number=1,
                    reason="other",
                    detail=None,
                    user_id=None,
                    guest_session_hash="h" * 64,
                    status="invalid_status",
                    created_at=self.now[0],
                )
            )


if __name__ == "__main__":
    unittest.main()
