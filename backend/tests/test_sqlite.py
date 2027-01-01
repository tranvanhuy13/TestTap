import os
from pathlib import Path
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db.database import Base, User, AuthSession, database
from app.main import create_app
from app.db.migrations import migrate
from app.db.sqlite_transfer import copy_snapshot, transfer
import test_api
import test_auth


class SQLiteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.url = 'sqlite:///' + Path(self.temp.name, 'runtime.sqlite').as_posix()
        with patch.dict(os.environ, DATABASE_URL=self.url):
            self.engine, self.factory = database()
        self.addCleanup(self.engine.dispose)

    def test_readiness_requires_schema_and_persists_after_reopen(self):
        with TestClient(create_app(self.factory)) as client:
            self.assertEqual(client.get('/api/health/ready').status_code, 503)
            migrate(self.engine)
            self.assertEqual(client.get('/api/health/ready').status_code, 200)
        with self.factory.begin() as session:
            session.add(User(id='u', google_sub='u', name='Synthetic', email='qa@example.test'))
        self.engine.dispose()
        with self.factory() as session:
            self.assertIsNotNone(session.get(User, 'u'))
        with self.assertRaises(IntegrityError), self.factory.begin() as session:
            session.add(AuthSession(token_hash='a'*64, user_id='missing', expires_at=1))

    def test_upgrade_adds_admin_tables_and_attempt_configuration_safely(self):
        migrate(self.engine)
        with self.engine.begin() as connection:
            connection.execute(text('DROP TABLE admin_audit'))
            connection.execute(text('DROP TABLE user_controls'))
            # Simulate an attempts table created before PR #53 (without configuration column).
            connection.execute(text(
                'CREATE TABLE attempts_legacy ('
                'id VARCHAR(36) PRIMARY KEY, owner_hash VARCHAR(64) NOT NULL, '
                'user_id VARCHAR(36) REFERENCES users(id), version_id VARCHAR(36) NOT NULL REFERENCES exam_versions(id), '
                'started_at FLOAT NOT NULL, ends_at FLOAT NOT NULL, answers JSON NOT NULL, '
                'result JSON, rhythm_completed_at FLOAT, rhythm_eligible_since FLOAT)'
            ))
            connection.execute(text(
                "INSERT INTO users (id, google_sub, name, email) VALUES ('u1', 'sub1', 'Legacy', 'legacy@example.test')"
            ))
            connection.execute(text(
                "INSERT INTO exam_versions (id, exam_id, version, subject, content) "
                "VALUES ('v1', 'e1', 1, 'math', '{}')"
            ))
            connection.execute(text(
                "INSERT INTO attempts_legacy (id, owner_hash, user_id, version_id, started_at, ends_at, answers) "
                "VALUES ('a1', 'h1', 'u1', 'v1', 1.0, 2.0, '{}')"
            ))
            connection.execute(text('DROP TABLE attempts'))
            connection.execute(text('ALTER TABLE attempts_legacy RENAME TO attempts'))

        with TestClient(create_app(self.factory)) as client:
            with self.assertLogs(level='WARNING') as logs:
                self.assertEqual(client.get('/api/health/ready').status_code, 503)
            self.assertTrue(any('"event": "readiness_unavailable"' in line and '"table":' in line for line in logs.output))
            # Repeatable/idempotent additive upgrade.
            migrate(self.engine)
            migrate(self.engine)
            self.assertEqual(client.get('/api/health/ready').status_code, 200)

        with self.engine.connect() as connection:
            tables = {row[0] for row in connection.execute(
                text("SELECT name FROM sqlite_master WHERE type='table'")
            )}
            self.assertTrue({'user_controls', 'admin_audit'}.issubset(tables))
            self.assertEqual(connection.execute(text('PRAGMA integrity_check')).scalar(), 'ok')
            self.assertEqual(connection.execute(text('PRAGMA foreign_key_check')).fetchall(), [])
            row = connection.execute(text(
                "SELECT user_id, version_id, configuration FROM attempts WHERE id='a1'"
            )).fetchone()
            self.assertEqual(tuple(row), ('u1', 'v1', None))

    def test_upgrade_adds_exam_feedback_v2_columns_safely(self):
        migrate(self.engine)
        with self.engine.begin() as connection:
            connection.execute(text('DROP TABLE exam_feedback'))
            connection.execute(text(
                'CREATE TABLE exam_feedback ('
                'id VARCHAR(36) PRIMARY KEY, '
                'attempt_id VARCHAR(36) UNIQUE REFERENCES attempts(id) ON DELETE SET NULL, '
                'exam_version_id VARCHAR(36) NOT NULL, '
                'user_id VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL, '
                'guest_session_hash VARCHAR(64), '
                'rating INTEGER NOT NULL, '
                'selected_tags JSON NOT NULL, '
                'continue_intent VARCHAR(16), '
                'comment VARCHAR(300), '
                'prompt_version VARCHAR(16) NOT NULL, '
                'created_at FLOAT NOT NULL)'
            ))
            connection.execute(text(
                "INSERT INTO exam_feedback (id, exam_version_id, rating, selected_tags, prompt_version, created_at) "
                "VALUES ('fb1', 'v1', 5, '[]', 'v1', 100.0)"
            ))

        with TestClient(create_app(self.factory)) as client:
            self.assertEqual(client.get('/api/health/ready').status_code, 503)
            migrate(self.engine)
            migrate(self.engine)
            self.assertEqual(client.get('/api/health/ready').status_code, 200)

        with self.engine.connect() as connection:
            self.assertEqual(connection.execute(text('PRAGMA integrity_check')).scalar(), 'ok')
            self.assertEqual(connection.execute(text('PRAGMA foreign_key_check')).fetchall(), [])
            row = connection.execute(text(
                "SELECT rating, criteria_ratings, criteria_comments, contact_email "
                "FROM exam_feedback WHERE id='fb1'"
            )).fetchone()
            self.assertEqual(tuple(row), (5, None, None, None))

    def test_copy_checks_all_rows_json_and_source_is_unchanged(self):
        migrate(self.engine)
        with self.factory.begin() as session:
            session.add(User(id='u', google_sub='u', name='Synthetic', email='qa@example.test'))
        target, factory = database('sqlite:///' + Path(self.temp.name, 'target.sqlite').as_posix())
        self.addCleanup(target.dispose)
        migrate(target)
        with self.engine.connect() as source:
            report = copy_snapshot(source, target)
        self.assertEqual(report['users']['rows'], 1)
        with factory() as session:
            self.assertEqual(session.get(User, 'u').name, 'Synthetic')
        with self.factory() as session:
            self.assertEqual(session.get(User, 'u').name, 'Synthetic')

    def test_unmapped_source_stops_copy_and_existing_file_is_not_overwritten(self):
        target, _ = database('sqlite:///' + Path(self.temp.name, 'target.sqlite').as_posix())
        self.addCleanup(target.dispose)
        migrate(target)
        with self.engine.begin() as connection:
            connection.execute(text('CREATE TABLE unknown_data (id INTEGER PRIMARY KEY)'))
        with self.engine.connect() as source, self.assertRaisesRegex(ValueError, 'unmapped'):
            copy_snapshot(source, target)
        path = Path(self.temp.name, 'existing.sqlite')
        path.write_bytes(b'keep')
        with self.assertRaises(FileExistsError):
            transfer('mysql+pymysql://synthetic@localhost/unused', path)
        self.assertEqual(path.read_bytes(), b'keep')

    @unittest.skipUnless(os.environ.get('TEST_DATABASE_URL', '').startswith('mysql+pymysql://'),
                         'Real MySQL snapshot transfer is exercised in MySQL CI')
    def test_real_mysql_readonly_snapshot_to_sqlite(self):
        path = Path(self.temp.name, 'mysql-copy.sqlite')
        report = transfer(os.environ['TEST_DATABASE_URL'], path)
        self.assertEqual(set(report), set(Base.metadata.tables))
        copied, _ = database('sqlite:///' + path.as_posix())
        try:
            with copied.connect() as connection:
                self.assertEqual(connection.execute(text('PRAGMA integrity_check')).scalar(), 'ok')
        finally:
            copied.dispose()


class SQLiteConcurrencyTests(test_api.ApiTests):
    def setUp(self):
        environment = patch.dict(os.environ, TEST_DATABASE_URL='')
        environment.start()
        self.addCleanup(environment.stop)
        super().setUp()

    def test_parallel_answer_updates_preserve_both_answers(self):
        import copy
        from app.db.database import ExamVersion
        with self.factory.begin() as session:
            version = session.get(ExamVersion, self.version_id)
            content = copy.deepcopy(version.content)
            question = copy.deepcopy(content['questions'][0])
            question['id'] = 'q2'
            content['questions'].append(question)
            version.content = content
        # Construct the complete fixture before an attempt snapshots its IDs.
        aid = self.start()
        cookies = dict(self.client.cookies)
        def save(question):
            with TestClient(self.app) as client:
                client.cookies.update(cookies)
                return client.put(f'/api/attempts/{aid}/answers', json={
                    'questionId': question, 'optionId': 'B'}).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(save, ['q1', 'q2'])), [200, 200])
        self.assertEqual(self.client.get(f'/api/attempts/{aid}').json()['answers'], {'q1': 'B', 'q2': 'B'})

    def test_parallel_submissions_have_one_result(self):
        aid = self.start()
        cookies = dict(self.client.cookies)
        def submit(_):
            with TestClient(self.app) as client:
                client.cookies.update(cookies)
                result = client.post(f'/api/attempts/{aid}/submit')
                self.assertEqual(result.status_code, 200)
                return result.json()
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(submit, range(4)))
        self.assertTrue(all(result == results[0] for result in results))


class SQLiteAuthConcurrencyTests(test_auth.AuthTests):
    def setUp(self):
        environment = patch.dict(os.environ, TEST_DATABASE_URL='')
        environment.start()
        self.addCleanup(environment.stop)
        super().setUp()

    def test_concurrent_oauth_callback_is_consumed_once(self):
        params = self.flow()
        cookies = dict(self.client.cookies)
        def callback(_):
            with TestClient(self.app) as client:
                client.cookies.update(cookies)
                return client.get('/api/auth/google/callback', params={
                    'state': params['state'][0], 'code': 'synthetic'}, follow_redirects=False).headers['location']
        with patch('app.core.auth.verify_google', return_value={
                'sub': self.subject, 'email': 'qa@example.test', 'name': 'Synthetic'}) as verify:
            with ThreadPoolExecutor(max_workers=2) as pool:
                locations = list(pool.map(callback, range(2)))
            self.assertEqual(verify.call_count, 1)
            self.assertCountEqual(locations, ['/history', '/?auth=failed'])


if __name__ == '__main__':
    unittest.main()
