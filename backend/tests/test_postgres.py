"""PostgreSQL (Neon) runtime, migration, concurrency, and SQLite->Postgres transfer tests."""
from concurrent.futures import ThreadPoolExecutor
import copy
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.db.database import (
    AuthSession,
    Base,
    ExamAsset,
    ExamVersion,
    User,
    database,
    is_neon_pooled_url,
    is_postgres_url,
    normalize_database_url,
)
from app.db.migrations import migrate
from app.db.postgres_transfer import copy_snapshot, transfer_sqlite_to_postgres
from app.main import create_app
from db_test_utils import clean_all_rows, float_sql_type, isolated_schema_database, test_database_url
import test_api
import test_auth


def _is_postgres_test_env() -> bool:
    return is_postgres_url(os.environ.get("TEST_DATABASE_URL", ""))


class DatabaseUrlPolicyTests(unittest.TestCase):
    def test_normalizes_neon_and_postgres_urls_and_rejects_sqlite(self):
        neon = "postgresql://owner:pw@ep-test-pooler.ap-southeast-1.aws.neon.tech/testtap?sslmode=require"
        normalized = normalize_database_url(neon)
        self.assertTrue(normalized.startswith("postgresql+psycopg://"))
        self.assertTrue(is_postgres_url(neon))
        self.assertTrue(is_neon_pooled_url(neon))

        legacy = "postgres://owner:pw@ep-test.ap-southeast-1.aws.neon.tech/testtap?sslmode=require"
        self.assertTrue(normalize_database_url(legacy).startswith("postgresql+psycopg://"))
        self.assertFalse(is_neon_pooled_url(legacy))

        mysql = "mysql+pymysql://testtap:pw@127.0.0.1:3306/testtap"
        self.assertEqual(normalize_database_url(mysql), mysql)
        self.assertFalse(is_postgres_url(mysql))

        for rejected in ("", "   ", "sqlite:///runtime.sqlite", "sqlite+pysqlite:///runtime.sqlite"):
            with self.subTest(rejected=rejected):
                with self.assertRaises(RuntimeError):
                    normalize_database_url(rejected)

    def test_pooled_neon_url_disables_prepared_statements(self):
        pooled = "postgresql://owner:pw@ep-cool-pooler.ap-southeast-1.aws.neon.tech/testtap?sslmode=require"
        direct = "postgresql://owner:pw@ep-cool.ap-southeast-1.aws.neon.tech/testtap?sslmode=require"
        with patch("app.db.database.create_engine") as mocked:
            database(pooled)
            self.assertEqual(mocked.call_args.kwargs["connect_args"], {"connect_timeout": 15, "prepare_threshold": None})
            self.assertEqual(mocked.call_args.kwargs["pool_recycle"], 300)
            mocked.reset_mock()
            database(direct)
            self.assertEqual(mocked.call_args.kwargs["connect_args"], {"connect_timeout": 15})


class DatabaseMigrationAndReadinessTests(unittest.TestCase):
    def test_readiness_requires_schema_and_enforces_foreign_keys(self):
        with isolated_schema_database() as (engine, factory):
            with TestClient(create_app(factory)) as client:
                self.assertEqual(client.get("/api/health/ready").status_code, 503)
                migrate(engine)
                self.assertEqual(client.get("/api/health/ready").status_code, 200)
            with factory.begin() as session:
                session.add(User(id="u", google_sub="u", name="Synthetic", email="qa@example.test"))
            with factory() as session:
                self.assertIsNotNone(session.get(User, "u"))
            with self.assertRaises(IntegrityError), factory.begin() as session:
                session.add(AuthSession(token_hash="a" * 64, user_id="missing", expires_at=1))

    def test_upgrade_adds_admin_tables_and_attempt_configuration_safely(self):
        with isolated_schema_database() as (engine, factory):
            migrate(engine)
            ftype = float_sql_type(engine)
            with engine.begin() as connection:
                connection.execute(text("DROP TABLE question_reports"))
                connection.execute(text("DROP TABLE exam_feedback"))
                connection.execute(text("DROP TABLE study_times"))
                connection.execute(text("DROP TABLE admin_audit"))
                connection.execute(text("DROP TABLE user_controls"))
                connection.execute(text("DROP TABLE attempts"))
                connection.execute(text(
                    "CREATE TABLE attempts ("
                    "id VARCHAR(36) PRIMARY KEY, owner_hash VARCHAR(64) NOT NULL, "
                    "user_id VARCHAR(36) REFERENCES users(id), version_id VARCHAR(36) NOT NULL REFERENCES exam_versions(id), "
                    f"started_at {ftype} NOT NULL, ends_at {ftype} NOT NULL, answers JSON NOT NULL, "
                    f"result JSON, rhythm_completed_at {ftype}, rhythm_eligible_since {ftype})"
                ))
                connection.execute(text(
                    "INSERT INTO users (id, google_sub, name, email) VALUES ('u1', 'sub1', 'Legacy', 'legacy@example.test')"
                ))
                connection.execute(text(
                    "INSERT INTO exam_versions (id, exam_id, version, subject, content) "
                    "VALUES ('v1', 'e1', 1, 'math', '{}')"
                ))
                connection.execute(text(
                    "INSERT INTO attempts (id, owner_hash, user_id, version_id, started_at, ends_at, answers) "
                    "VALUES ('a1', 'h1', 'u1', 'v1', 1.0, 2.0, '{}')"
                ))

            with TestClient(create_app(factory)) as client:
                with self.assertLogs(level="WARNING") as logs:
                    self.assertEqual(client.get("/api/health/ready").status_code, 503)
                self.assertTrue(any('"event": "readiness_unavailable"' in line and '"table":' in line for line in logs.output))
                migrate(engine)
                migrate(engine)
                self.assertEqual(client.get("/api/health/ready").status_code, 200)

            tables = set(inspect(engine).get_table_names())
            self.assertTrue({"user_controls", "admin_audit", "question_reports"}.issubset(tables))
            with engine.connect() as connection:
                row = connection.execute(text(
                    "SELECT user_id, version_id, configuration FROM attempts WHERE id='a1'"
                )).fetchone()
                self.assertEqual(tuple(row), ("u1", "v1", None))

    def test_upgrade_adds_exam_feedback_v2_columns_safely(self):
        with isolated_schema_database() as (engine, factory):
            migrate(engine)
            ftype = float_sql_type(engine)
            with engine.begin() as connection:
                connection.execute(text("DROP TABLE exam_feedback"))
                connection.execute(text(
                    "CREATE TABLE exam_feedback ("
                    "id VARCHAR(36) PRIMARY KEY, "
                    "attempt_id VARCHAR(36) UNIQUE REFERENCES attempts(id) ON DELETE SET NULL, "
                    "exam_version_id VARCHAR(36) NOT NULL, "
                    "user_id VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL, "
                    "guest_session_hash VARCHAR(64), "
                    "rating INTEGER NOT NULL, "
                    "selected_tags JSON NOT NULL, "
                    "continue_intent VARCHAR(16), "
                    "comment VARCHAR(300), "
                    "prompt_version VARCHAR(16) NOT NULL, "
                    f"created_at {ftype} NOT NULL)"
                ))
                connection.execute(text(
                    "INSERT INTO exam_feedback (id, exam_version_id, rating, selected_tags, prompt_version, created_at) "
                    "VALUES ('fb1', 'v1', 5, '[]', 'v1', 100.0)"
                ))

            with TestClient(create_app(factory)) as client:
                self.assertEqual(client.get("/api/health/ready").status_code, 503)
                migrate(engine)
                migrate(engine)
                self.assertEqual(client.get("/api/health/ready").status_code, 200)

            with engine.connect() as connection:
                row = connection.execute(text(
                    "SELECT rating, criteria_ratings, criteria_comments, contact_email "
                    "FROM exam_feedback WHERE id='fb1'"
                )).fetchone()
                self.assertEqual(tuple(row), (5, None, None, None))


@unittest.skipUnless(_is_postgres_test_env(), "SQLite -> PostgreSQL transfer tests run against PostgreSQL CI")
class SqliteToPostgresTransferTests(unittest.TestCase):
    def _create_legacy_sqlite(self, path: Path) -> None:
        engine = create_engine("sqlite:///" + path.as_posix())
        try:
            Base.metadata.create_all(engine)
            with engine.begin() as conn:
                conn.execute(
                    User.__table__.insert(),
                    [{"id": "u1", "google_sub": "sub1", "name": "Học sinh A", "email": "a@example.test"}],
                )
                conn.execute(
                    ExamVersion.__table__.insert(),
                    [{
                        "id": "v1",
                        "exam_id": "math-2026-01",
                        "version": 1,
                        "subject": "math",
                        "content": {"exam": {"id": "math-2026-01", "title": "Đề Toán 1"}, "questions": []},
                    }],
                )
                conn.execute(
                    ExamAsset.__table__.insert(),
                    [{
                        "sha256": "a" * 64,
                        "mime_type": "image/png",
                        "content": b"\x89PNG\r\n\x1a\n\x00\x01\x02",
                        "size_bytes": 11,
                        "width": 100,
                        "height": 80,
                        "created_at": 1700000000.0,
                    }],
                )
        finally:
            engine.dispose()

    def test_verified_sqlite_to_postgres_transfer_preserves_json_and_binary_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            sqlite_path = Path(tmp) / "vps-legacy.sqlite"
            self._create_legacy_sqlite(sqlite_path)
            target_url = test_database_url()
            with isolated_schema_database() as (engine, factory):
                report = transfer_sqlite_to_postgres(sqlite_path, target_url)
                self.assertEqual(set(report), set(Base.metadata.tables))
                self.assertEqual(report["users"]["rows"], 1)
                self.assertEqual(report["exam_versions"]["rows"], 1)
                self.assertEqual(report["exam_assets"]["rows"], 1)
                with factory() as session:
                    self.assertEqual(session.get(User, "u1").name, "Học sinh A")
                    self.assertEqual(session.get(ExamVersion, "v1").content["exam"]["title"], "Đề Toán 1")
                    self.assertEqual(session.get(ExamAsset, "a" * 64).content, b"\x89PNG\r\n\x1a\n\x00\x01\x02")
                # Refuses to overwrite non-empty target PostgreSQL database.
                with self.assertRaisesRegex(RuntimeError, "not empty"):
                    transfer_sqlite_to_postgres(sqlite_path, target_url)

    def test_unmapped_sqlite_table_stops_transfer_and_rolls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            sqlite_path = Path(tmp) / "extra.sqlite"
            self._create_legacy_sqlite(sqlite_path)
            conn = sqlite3.connect(str(sqlite_path))
            conn.execute("CREATE TABLE unknown_data (id INTEGER PRIMARY KEY)")
            conn.commit()
            conn.close()
            target_url = test_database_url()
            with isolated_schema_database() as (engine, factory):
                with self.assertRaisesRegex(ValueError, "unmapped"):
                    transfer_sqlite_to_postgres(sqlite_path, target_url)
                with factory() as session:
                    self.assertIsNone(session.get(User, "u1"))

    def test_rejects_non_postgres_target_and_missing_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "PostgreSQL"):
                transfer_sqlite_to_postgres(Path(tmp) / "missing.sqlite", "mysql+pymysql://u:p@127.0.0.1/db")
            with self.assertRaises(FileNotFoundError):
                transfer_sqlite_to_postgres(Path(tmp) / "missing.sqlite", test_database_url())


class PostgresConcurrencyTests(test_api.ApiTests):
    def test_parallel_answer_updates_preserve_both_answers(self):
        with self.factory.begin() as session:
            version = session.get(ExamVersion, self.version_id)
            content = copy.deepcopy(version.content)
            question = copy.deepcopy(content["questions"][0])
            question["id"] = "q2"
            content["questions"].append(question)
            version.content = content
        aid = self.start()
        cookies = dict(self.client.cookies)

        def save(question_id):
            with TestClient(self.app) as client:
                client.cookies.update(cookies)
                return client.put(
                    f"/api/attempts/{aid}/answers",
                    json={"questionId": question_id, "optionId": "B"},
                ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(save, ["q1", "q2"])), [200, 200])
        self.assertEqual(self.client.get(f"/api/attempts/{aid}").json()["answers"], {"q1": "B", "q2": "B"})

    def test_parallel_submissions_have_one_result(self):
        aid = self.start()
        cookies = dict(self.client.cookies)

        def submit(_):
            with TestClient(self.app) as client:
                client.cookies.update(cookies)
                result = client.post(f"/api/attempts/{aid}/submit")
                self.assertEqual(result.status_code, 200)
                return result.json()

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(submit, range(4)))
        self.assertTrue(all(result == results[0] for result in results))


class PostgresAuthConcurrencyTests(test_auth.AuthTests):
    def test_concurrent_oauth_callback_is_consumed_once(self):
        params = self.flow()
        cookies = dict(self.client.cookies)

        def callback(_):
            with TestClient(self.app) as client:
                client.cookies.update(cookies)
                return client.get(
                    "/api/auth/google/callback",
                    params={"state": params["state"][0], "code": "synthetic"},
                    follow_redirects=False,
                ).headers["location"]

        with patch(
            "app.core.auth.verify_google",
            return_value={"sub": self.subject, "email": "qa@example.test", "name": "Synthetic"},
        ) as verify:
            with ThreadPoolExecutor(max_workers=2) as pool:
                locations = list(pool.map(callback, range(2)))
            self.assertEqual(verify.call_count, 1)
            self.assertCountEqual(locations, ["/history", "/?auth=failed"])


if __name__ == "__main__":
    unittest.main()
