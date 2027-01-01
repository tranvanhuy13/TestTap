"""Discovery contract/persistence tests; TEST_DATABASE_URL must be disposable."""
import copy
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, event, inspect, select, text
from sqlalchemy.orm import Session, sessionmaker, with_loader_criteria

from app.core.auth import digest
from app.db.database import ArchivedExamStarts, Attempt, AuthSession, ExamVersion, RecentExamView, User, WithdrawnExam, database
from app.exams.catalog import withdraw_exam
from app.exams.discovery import period_bounds
from app.exams.importer import content_hash, publish
from app.main import create_app
from app.db.migrations import migrate
from app.db.retention import cleanup_guests
from app.exams.service import grade
from test_api import fixture


def stamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.engine, self.factory = database(os.environ.get("TEST_DATABASE_URL") or
            "sqlite:///" + Path(self.temp.name, "discovery.sqlite").as_posix())
        self.addCleanup(self.engine.dispose)
        migrate(self.engine)
        self.prefix = "discovery-" + uuid4().hex[:16]
        self.now = stamp("2027-01-04T05:00:00Z")
        self.users = [str(uuid4()), str(uuid4())]
        self.tokens = [uuid4().hex + uuid4().hex for _ in self.users]
        with self.factory.begin() as session:
            for user in self.users:
                session.add(User(id=user, google_sub=user, name="Synthetic learner", email="qa@example.invalid"))
            session.flush()
            for user, token in zip(self.users, self.tokens):
                session.add(AuthSession(token_hash=digest(token), user_id=user, expires_at=self.now + 30 * 86400))
        self.exam_ids = []
        self.version_ids = []
        self.main_id, self.main_version = self.publish("main")
        self.app = create_app(self.factory, clock=lambda: self.now, secure_cookie=False)
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)

    def tearDown(self):
        with self.factory.begin() as session:
            session.execute(delete(WithdrawnExam).where(WithdrawnExam.exam_id.in_(self.exam_ids)))
            session.execute(delete(RecentExamView).where(RecentExamView.user_id.in_(self.users)))
            session.execute(delete(ArchivedExamStarts).where(ArchivedExamStarts.exam_id.in_(self.exam_ids)))
            session.execute(delete(Attempt).where(Attempt.version_id.in_(self.version_ids)))
            session.execute(delete(ExamVersion).where(ExamVersion.id.in_(self.version_ids)))
            session.execute(delete(AuthSession).where(AuthSession.user_id.in_(self.users)))
            session.execute(delete(User).where(User.id.in_(self.users)))

    def publish(self, suffix, version=1):
        package = copy.deepcopy(fixture())
        exam_id = self.prefix + "-" + suffix
        package["exam"].update(id=exam_id, version=version, title=f"Synthetic {suffix} v{version}")
        package["review"]["reviewed_content_sha256"] = content_hash(package)
        version_id = publish(self.factory, package)
        if exam_id not in self.exam_ids:
            self.exam_ids.append(exam_id)
        self.version_ids.append(version_id)
        return exam_id, version_id

    def login(self, client=None, user=0):
        (client or self.client).cookies.set("testtap_auth", self.tokens[user])

    def view(self, exam_id=None, client=None, **kwargs):
        return (client or self.client).post(f"/api/me/recent-exams/{exam_id or self.main_id}",
            headers={"Origin": os.environ.get("APP_ORIGIN", "http://127.0.0.1:5173")}, **kwargs)

    def attempt(self, *, started=None, user=None, version=None, ends=None, submitted=False):
        aid = str(uuid4())
        with self.factory.begin() as session:
            row = Attempt(id=aid, owner_hash="a" * 64, user_id=user, version_id=version or self.main_version,
                started_at=self.now if started is None else started, ends_at=self.now + 1000 if ends is None else ends, answers={})
            session.add(row)
            if submitted:
                grade(row, session.get(ExamVersion, row.version_id), row.ends_at)
        return aid

    def total(self, exam_id=None):
        data = self.client.get("/api/exams/popular?period=all").json()
        return next((row["attemptCount"] for row in data["items"] if row["exam"]["id"] == (exam_id or self.main_id)), 0)

    def cleanup_factory(self):
        # Limit maintenance to this test's rows even on the shared MySQL QA schema.
        class ScopedSession(Session):
            pass
        def scoped(state):
            if state.is_select:
                state.statement = state.statement.options(with_loader_criteria(Attempt, Attempt.version_id.in_(self.version_ids)))
        event.listen(ScopedSession, "do_orm_execute", scoped)
        return sessionmaker(self.engine, class_=ScopedSession)

    def assert_summary_private(self, data):
        forbidden = {"answers", "questions", "correctOption", "answer", "explanation", "content", "owner_hash", "user_id", "email", "token"}
        if isinstance(data, dict):
            self.assertFalse(forbidden.intersection(data))
            for value in data.values():
                self.assert_summary_private(value)
        elif isinstance(data, list):
            for value in data:
                self.assert_summary_private(value)

    def test_public_route_precedes_exam_id_and_does_not_require_account(self):
        response = self.client.get("/api/exams/popular")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.json()["period"], "day")
        self.assertEqual(response.json()["timezone"], "Asia/Ho_Chi_Minh")
        self.assertNotIn("set-cookie", response.headers)
        self.assert_summary_private(response.json())

    def test_only_real_starts_count_not_views_saves_submits_or_failed_starts(self):
        self.login()
        for _ in range(2):
            self.assertEqual(self.view().status_code, 200)
        self.assertEqual(self.total(), 0)
        self.assertEqual(self.client.post("/api/attempts", json={"examId": "missing"}).status_code, 404)
        response = self.client.post("/api/attempts", json={"examId": self.main_id})
        self.assertEqual(response.status_code, 201)
        aid = response.json()["id"]
        for _ in range(2):
            self.client.get(f"/api/attempts/{aid}")
            self.client.put(f"/api/attempts/{aid}/answers", json={"questionId": "q1", "optionId": "B"})
            self.client.post(f"/api/attempts/{aid}/submit")
        self.assertEqual(self.total(), 1)
        with TestClient(self.app) as guest:
            self.assertEqual(guest.post("/api/attempts", json={"examId": self.main_id}).status_code, 201)
        self.assertEqual(self.total(), 2)

    def test_day_week_boundaries_and_future_attempts(self):
        for value in ["2027-01-03T16:59:59.999999Z", "2027-01-03T17:00:00Z", "2027-01-04T05:00:00Z", "2027-01-04T05:00:01Z"]:
            self.attempt(started=stamp(value))
        for period in ["day", "week"]:
            data = self.client.get(f"/api/exams/popular?period={period}").json()
            row = next(row for row in data["items"] if row["exam"]["id"] == self.main_id)
            self.assertEqual(row["attemptCount"], 2)
            self.assertEqual(data["periodStart"], "2027-01-03T17:00:00Z")
        self.assertEqual(self.total(), 3)
        self.assertEqual(self.client.get("/api/exams/popular?period=all").json()["periodStart"], None)

    def test_calendar_sunday_year_boundary_and_leap_day(self):
        start, end = period_bounds(stamp("2027-01-03T16:59:59Z"), "week")
        self.assertEqual(start.date().isoformat(), "2026-12-28")
        self.assertEqual(end.date().isoformat(), "2027-01-04")
        start, end = period_bounds(stamp("2028-02-28T17:00:00Z"), "day")
        self.assertEqual(start.date().isoformat(), "2028-02-29")
        self.assertEqual(end.date().isoformat(), "2028-03-01")

    def test_top_five_stable_ties_and_versions_grouped_using_latest_summary(self):
        ids = [self.publish(f"rank-{i:02}") for i in range(6)]
        for exam_id, version in ids:
            for _ in range(2):
                self.attempt(version=version)
        self.publish("rank-00", version=2)
        data = self.client.get("/api/exams/popular?period=day").json()
        self.assertEqual([row["exam"]["id"] for row in data["items"]], [item[0] for item in ids[:5]])
        self.assertEqual(data["items"][0]["exam"]["version"], 2)
        self.assertEqual(data["items"][0]["attemptCount"], 2)

    def test_private_lists_and_writes_require_unexpired_login(self):
        for path in ["/api/me/recent-exams", "/api/me/in-progress-attempts"]:
            self.assertEqual(self.client.get(path).status_code, 401)
        self.assertEqual(self.view().status_code, 401)
        self.login()
        self.now += 31 * 86400
        self.assertEqual(self.client.get("/api/me/recent-exams").status_code, 401)
        self.assertEqual(self.view().status_code, 401)

    def test_view_checks_origin_and_ignores_client_timestamp(self):
        self.login()
        path = f"/api/me/recent-exams/{self.main_id}"
        self.assertEqual(self.client.post(path).status_code, 403)
        self.assertEqual(self.client.post(path, headers={"origin": "https://evil.invalid"}).status_code, 403)
        self.assertEqual(self.client.post(path, headers={"sec-fetch-site": "cross-site"}).status_code, 403)
        self.assertEqual(self.view(json={"lastViewedAt": "2099-01-01T00:00:00Z"}).status_code, 200)
        row = self.client.get("/api/me/recent-exams").json()["items"][0]
        self.assertEqual(row["lastViewedAt"], "2027-01-04T05:00:00Z")
        self.assertEqual(self.view("missing").status_code, 404)

    def test_views_upsert_prune_twenty_isolate_accounts_and_refresh_version(self):
        self.login()
        ids = []
        for i in range(22):
            exam_id, _ = self.publish(f"view-{i:02}")
            ids.append(exam_id)
            self.now += 1
            self.assertEqual(self.view(exam_id).status_code, 200)
        rows = self.client.get("/api/me/recent-exams").json()["items"]
        self.assertEqual([r["exam"]["id"] for r in rows], list(reversed(ids[2:])))
        with self.factory() as session:
            self.assertEqual(len(list(session.scalars(select(RecentExamView).where(RecentExamView.user_id == self.users[0])))), 20)
        self.now += 1
        self.view(ids[2])
        self.publish("view-02", version=2)
        row = self.client.get("/api/me/recent-exams?limit=1").json()["items"][0]
        self.assertEqual(row["exam"]["id"], ids[2])
        self.assertEqual(row["exam"]["version"], 2)
        with TestClient(self.app) as other:
            self.login(other, 1)
            self.assertEqual(other.get("/api/me/recent-exams").json(), {"items": []})
            self.view(client=other)
        self.assertNotIn(self.main_id, [r["exam"]["id"] for r in self.client.get("/api/me/recent-exams").json()["items"]])
        self.assert_summary_private(rows)

    def test_view_clock_rollback_does_not_move_timestamp_back(self):
        self.login()
        self.view()
        self.now -= 1
        self.view()
        self.assertEqual(self.client.get("/api/me/recent-exams").json()["items"][0]["lastViewedAt"], "2027-01-04T05:00:00Z")

    def test_withdrawal_hides_all_versions_but_preserves_owned_attempt(self):
        self.login()
        aid = self.attempt(user=self.users[0], ends=self.now + 300)
        self.view()
        with self.factory.begin() as session:
            original = copy.deepcopy(session.get(ExamVersion, self.main_version).content)
            withdraw_exam(session, self.main_id)
        with self.factory.begin() as session:
            withdraw_exam(session, self.main_id)
        self.publish("main", version=2)
        migrate(self.engine)
        self.assertNotIn(self.main_id, [e["id"] for e in self.client.get('/api/exams').json()])
        self.assertEqual(self.client.get('/api/exams/' + self.main_id).status_code, 404)
        self.assertEqual(self.client.post('/api/attempts', json={'examId': self.main_id}).status_code, 404)
        self.assertEqual(self.view().status_code, 404)
        self.assertEqual(self.client.get('/api/me/recent-exams').json()['items'], [])
        for period in ('day', 'week', 'all'):
            self.assertNotIn(self.main_id, [r['exam']['id'] for r in self.client.get(
                '/api/exams/popular', params={'period': period}).json()['items']])
        self.assertEqual(self.client.get('/api/attempts/' + aid).status_code, 200)
        result = self.client.post('/api/attempts/' + aid + '/submit')
        self.assertEqual(result.status_code, 200)
        with self.factory() as session:
            self.assertEqual(session.get(ExamVersion, self.main_version).content, original)
            self.assertIsNotNone(session.get(Attempt, aid).result)

    def test_withdrawal_unknown_exam_does_not_create_marker(self):
        with self.assertRaises(ValueError), self.factory.begin() as session:
            withdraw_exam(session, self.prefix + '-missing')
        with self.factory() as session:
            self.assertIsNone(session.get(WithdrawnExam, self.prefix + '-missing'))

    def test_concurrent_recent_inserts_and_pruning_remain_unique(self):
        ids = [self.publish(f"parallel-{i:02}")[0] for i in range(22)]
        def view(exam_id):
            with TestClient(self.app) as client:
                self.login(client)
                return self.view(exam_id, client=client).status_code
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertTrue(all(status == 200 for status in pool.map(view, ids + [ids[-1]] * 4)))
        self.login()
        rows = self.client.get("/api/me/recent-exams").json()["items"]
        self.assertEqual(len(rows), 20)
        self.assertEqual(len({row["exam"]["id"] for row in rows}), 20)

    def test_ongoing_filters_owner_submission_and_deadline_and_keeps_version(self):
        self.login()
        aid = self.attempt(user=self.users[0], ends=self.now + 10)
        later = self.attempt(user=self.users[0], ends=self.now + 20)
        self.attempt(user=self.users[0], ends=self.now)
        self.attempt(user=self.users[0], ends=self.now - 1)
        self.attempt(user=self.users[0], submitted=True)
        self.attempt(user=self.users[1])
        self.attempt()
        self.publish("main", version=2)
        with self.factory.begin() as session:
            session.get(Attempt, aid).answers = {"q1": "B"}
        data = self.client.get("/api/me/in-progress-attempts").json()
        self.assertEqual([r["id"] for r in data["items"]], [aid, later])
        self.assertEqual(data["items"][0]["answeredCount"], 1)
        self.assertEqual(data["items"][0]["exam"]["version"], 1)
        self.assertEqual(data["serverNow"], "2027-01-04T05:00:00Z")
        self.assert_summary_private(data)
        self.now += 10
        self.assertEqual([r["id"] for r in self.client.get("/api/me/in-progress-attempts").json()["items"]], [later])

    def test_invalid_periods_and_limits_rejected(self):
        self.login()
        for period in ["7d", "DAY", "", "unknown"]:
            self.assertEqual(self.client.get("/api/exams/popular", params={"period": period}).status_code, 422)
        for path in ["/api/me/recent-exams", "/api/me/in-progress-attempts"]:
            for limit in [0, -1, 21, "abc", "1.5"]:
                self.assertEqual(self.client.get(path, params={"limit": limit}).status_code, 422)

    def test_retention_keeps_total_exactly_once_and_dry_run_does_not_archive(self):
        self.attempt(started=self.now - 10 * 86400, ends=self.now - 9 * 86400, submitted=True)
        self.assertEqual(self.total(), 1)
        factory = self.cleanup_factory()
        self.assertEqual(cleanup_guests(factory, self.now)["deleted"], 0)
        with self.factory() as session:
            self.assertIsNone(session.scalar(select(ArchivedExamStarts).where(ArchivedExamStarts.exam_id == self.main_id)))
        self.assertEqual(cleanup_guests(factory, self.now, apply=True)["deleted"], 1)
        self.assertEqual(self.total(), 1)
        self.assertEqual(cleanup_guests(factory, self.now, apply=True)["deleted"], 0)
        self.assertEqual(self.total(), 1)
        self.assertEqual(self.client.get("/api/exams/popular?period=day").json()["items"], [])

    def test_archive_and_delete_rollback_together(self):
        aid = self.attempt(started=self.now - 10 * 86400, ends=self.now - 9 * 86400, submitted=True)
        with patch.object(Session, "delete", side_effect=RuntimeError("synthetic delete failure")):
            with self.assertRaises(RuntimeError):
                cleanup_guests(self.cleanup_factory(), self.now, apply=True)
        with self.factory() as session:
            self.assertIsNotNone(session.get(Attempt, aid))
            self.assertIsNone(session.scalar(select(ArchivedExamStarts).where(ArchivedExamStarts.exam_id == self.main_id)))
        self.assertEqual(self.total(), 1)

    def test_archived_counts_keep_original_vietnam_day_and_period_filters(self):
        for value in ["2026-12-25T16:59:59Z", "2026-12-25T17:00:00Z"]:
            started = stamp(value)
            self.attempt(started=started, ends=started + 100, submitted=True)
        self.assertEqual(cleanup_guests(self.cleanup_factory(), self.now, apply=True)["deleted"], 2)
        with self.factory() as session:
            days = list(session.scalars(select(ArchivedExamStarts.day).where(
                ArchivedExamStarts.exam_id == self.main_id).order_by(ArchivedExamStarts.day)))
        self.assertEqual(days, ["2026-12-25", "2026-12-26"])
        self.now = stamp("2026-12-26T05:00:00Z")
        day = self.client.get("/api/exams/popular?period=day").json()["items"]
        week = self.client.get("/api/exams/popular?period=week").json()["items"]
        self.assertEqual(day[0]["attemptCount"], 1)
        self.assertEqual(week[0]["attemptCount"], 2)

    def test_concurrent_cleanups_keep_shared_archive_bucket_exact(self):
        for _ in range(8):
            self.attempt(started=self.now - 10 * 86400, ends=self.now - 9 * 86400, submitted=True)
        factory = self.cleanup_factory()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: cleanup_guests(factory, self.now, apply=True), range(2)))
        self.assertEqual(sum(r["deleted"] for r in results), 8)
        self.assertEqual(self.total(), 8)
        with self.factory() as session:
            self.assertEqual(session.scalar(select(ArchivedExamStarts.starts).where(ArchivedExamStarts.exam_id == self.main_id)), 8)

    def test_migration_repeatable_and_new_indexes_present(self):
        self.attempt()
        self.login()
        self.view()
        migrate(self.engine)
        migrate(self.engine)
        indexes = {i["name"] for i in inspect(self.engine).get_indexes("attempts")}
        self.assertTrue({"ix_attempts_user_deadline", "ix_attempts_started_version"}.issubset(indexes))
        self.assertEqual(self.total(), 1)
        self.assertEqual(len(self.client.get("/api/me/recent-exams").json()["items"]), 1)


class LegacyDiscoveryMigrationTests(unittest.TestCase):
    def test_pre_auth_schema_gets_columns_before_new_indexes_without_losing_attempt(self):
        with tempfile.TemporaryDirectory() as temp:
            engine, factory = database("sqlite:///" + Path(temp, "legacy.sqlite").as_posix())
            try:
                with engine.begin() as connection:
                    connection.execute(text("CREATE TABLE attempts (id VARCHAR(36) PRIMARY KEY, owner_hash VARCHAR(64), version_id VARCHAR(36), started_at DOUBLE, ends_at DOUBLE, answers JSON, result JSON)"))
                    connection.execute(text("INSERT INTO attempts (id, owner_hash, version_id, started_at, ends_at, answers) VALUES ('legacy', 'synthetic', 'legacy-version', 0, 1, '{}')"))
                migrate(engine)
                migrate(engine)
                with factory() as session:
                    self.assertIsNotNone(session.get(Attempt, "legacy"))
                self.assertTrue({"recent_exam_views", "archived_exam_starts"}.issubset(inspect(engine).get_table_names()))
            finally:
                engine.dispose()
