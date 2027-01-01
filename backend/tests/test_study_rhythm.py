import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text
from unittest.mock import patch

from app.core.auth import digest
from app.db.database import Attempt, AuthSession, StudyLease, StudyStream, StudyTime, User
from app.db.migrations import migrate
from app.learner.study_rhythm import REPORT_TIMEZONE, streak_summary
import test_api


class RhythmTests(test_api.ApiTests):
    def setUp(self):
        super().setUp()
        migrate(self.engine)
        self.now = datetime(2026, 12, 22, 23, 59, 58, tzinfo=REPORT_TIMEZONE).timestamp()
        self.uid, self.other_uid = str(uuid4()), str(uuid4())
        self.tokens = [uuid4().hex, uuid4().hex]
        with self.factory.begin() as session:
            for uid, token in zip([self.uid, self.other_uid], self.tokens):
                session.add(User(id=uid, google_sub=uid, email='rhythm@gmail.com', name='Synthetic rhythm QA'))
                session.flush()
                session.add(AuthSession(token_hash=digest(token), user_id=uid, expires_at=self.now+86400))
        self.client.cookies.set('testtap_auth', self.tokens[0])
        self.stream = str(uuid4())

    def tearDown(self):
        with self.factory.begin() as session:
            aids = select(Attempt.id).where(Attempt.version_id == self.version_id)
            session.execute(delete(StudyTime).where(StudyTime.attempt_id.in_(aids)))
            session.execute(delete(StudyLease).where(StudyLease.user_id.in_([self.uid, self.other_uid])))
            session.execute(delete(StudyStream).where(StudyStream.user_id.in_([self.uid, self.other_uid])))
            session.execute(delete(Attempt).where(Attempt.version_id == self.version_id))
            session.execute(delete(AuthSession).where(AuthSession.user_id.in_([self.uid, self.other_uid])))
            session.execute(delete(User).where(User.id.in_([self.uid, self.other_uid])))
        super().tearDown()

    def beat(self, aid, sequence, seconds=0, stream=None, release=False, client=None):
        return (client or self.client).post(f'/api/attempts/{aid}/study-heartbeat', json={
            'stream': stream or self.stream, 'sequence': sequence, 'activeSeconds': seconds, 'release': release})

    def report(self, year=None):
        response = self.client.get('/api/me/study-rhythm', params={} if year is None else {'year': year})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_active_midnight_duplicate_reorder_and_fraction(self):
        aid = self.start()
        self.assertEqual(self.beat(aid, 0, 15).json()['creditedSeconds'], 0)
        self.now += 5
        body = self.beat(aid, 1, 5).json()
        self.assertEqual(body['creditedSeconds'], 5)
        self.assertEqual(self.beat(aid, 1, 5).json()['reason'], 'duplicate')
        self.assertEqual(self.beat(aid, 0, 5).json()['reason'], 'duplicate')
        data = self.report()
        self.assertEqual([a['activities'][0]['activeSeconds'] for a in data['days']], [2, 3])
        self.assertEqual(data['summary']['streak'], 0)
        self.now += .25
        self.assertAlmostEqual(self.beat(aid, 2, 5).json()['creditedSeconds'], .25)
        self.assertAlmostEqual(self.report()['days'][-1]['activities'][0]['activeSeconds'], 3.25)
        self.assertEqual(self.report()['days'][0]['activities'][0]['status'], 'in-progress')

    def test_idle_tail_does_not_shift_time_past_midnight(self):
        aid = self.start()
        self.beat(aid, 0)
        self.now += 5
        response = self.client.post(f'/api/attempts/{aid}/study-heartbeat', json={
            'stream':self.stream, 'sequence':1, 'activeSeconds':2, 'inactiveSeconds':3, 'release':True})
        self.assertEqual(response.json()['creditedSeconds'], 2)
        self.assertEqual(self.report()['days'][0]['date'], '2026-12-22')
        self.assertEqual(self.report()['days'][0]['activities'][0]['activeSeconds'], 2)
        self.assertEqual(len(self.report()['days']), 1)

    def test_completion_nonempty_and_no_historical_backfill(self):
        empty = self.start()
        self.client.post(f'/api/attempts/{empty}/submit')
        self.assertEqual(self.report()['days'], [])
        aid = self.start()
        self.client.put(f'/api/attempts/{aid}/answers', json={'questionId': 'q1', 'optionId': 'A'})
        # Wrong but valid answer qualifies. Legacy result must never be upgraded on re-submit.
        self.client.post(f'/api/attempts/{aid}/submit')
        self.client.post(f'/api/attempts/{aid}/submit')
        data = self.report()
        self.assertEqual(data['summary']['streak'], 1)
        self.assertEqual(len(data['days'][0]['activities']), 1)
        self.assertEqual(data['days'][0]['activities'][0]['activeSeconds'], 0)
        with self.factory.begin() as session:
            session.get(Attempt, aid).rhythm_completed_at = None
        self.client.post(f'/api/attempts/{aid}/submit')
        self.assertEqual(self.report()['days'], [])

    def test_legacy_unfinished_attempt_is_not_retroactively_certified(self):
        aid = self.start()
        self.client.put(f'/api/attempts/{aid}/answers', json={'questionId':'q1','optionId':'B'})
        with self.factory.begin() as session:
            session.get(Attempt, aid).rhythm_eligible_since = None
        self.now += 301
        from app.exams.service import expire_attempts
        expire_attempts(self.factory, self.now)
        self.assertEqual(self.report()['days'], [])

    def test_lease_takeover_release_no_network_backfill(self):
        aid, other = self.start(), self.start()
        self.beat(aid, 0)
        self.now += 5
        self.assertEqual(self.beat(other, 0, 5, str(uuid4())).json()['reason'], 'busy')
        self.assertEqual(self.beat(aid, 1, 5).json()['creditedSeconds'], 5)
        self.now += 20
        self.assertEqual(self.beat(aid, 2, 15).json()['creditedSeconds'], 0)
        self.now += 1
        self.assertEqual(self.beat(aid, 3, 1, release=True).json()['creditedSeconds'], 1)
        self.assertEqual(self.beat(aid, 4, 1).json()['reason'], 'duplicate')
        new = str(uuid4())
        self.assertTrue(self.beat(other, 0, 15, new).json()['accepted'])
        self.now += 5
        self.assertEqual(self.beat(other, 1, 5, new).json()['creditedSeconds'], 5)
        self.now += 31
        self.assertEqual(self.beat(aid, 5, 15).json()['reason'], 'duplicate')
        self.assertEqual(self.beat(aid, 0, 15, str(uuid4())).json()['creditedSeconds'], 0)
        self.assertEqual(sum(x['activeSeconds'] for d in self.report()['days'] for x in d['activities']), 11)

    def test_permissions_admin_expired_guest_and_validation(self):
        aid = self.start()
        with TestClient(self.app) as other:
            self.assertEqual(other.get('/api/me/study-rhythm').status_code, 401)
            self.assertEqual(self.beat(aid, 0, client=other).status_code, 401)
            other.cookies.set('testtap_auth', self.tokens[1])
            with patch.dict(os.environ, ADMIN_GOOGLE_EMAILS='rhythm@gmail.com'):
                self.assertEqual(other.get('/api/auth/me').json()['user']['role'], 'admin')
                self.assertEqual(other.get('/api/me/study-rhythm').json()['days'], [])
                self.assertEqual(self.beat(aid, 0, client=other).status_code, 404)
        for value in [-1, 15.01, 'NaN']:
            self.assertEqual(self.beat(aid, 0, value).status_code, 422)
        self.assertEqual(self.client.get('/api/me/study-rhythm?year=9999').status_code, 422)
        self.assertEqual(self.client.get('/api/me/study-rhythm?year=abc').status_code, 422)
        self.now += 86401
        self.assertEqual(self.client.get('/api/me/study-rhythm').status_code, 401)
        self.assertEqual(self.beat(aid, 0).status_code, 401)
        self.client.cookies.clear()
        guest = self.start()
        self.assertEqual(self.client.post(f'/api/attempts/{guest}/submit').status_code, 200)

    def test_ended_and_cross_year_summary(self):
        with self.factory.begin() as session:
            session.get(AuthSession, digest(self.tokens[0])).expires_at = self.now + 365*86400
        aid = self.start()
        self.beat(aid, 0)
        self.client.put(f'/api/attempts/{aid}/answers', json={'questionId': 'q1', 'optionId': 'B'})
        self.now += 5
        self.beat(aid, 1, 5)
        self.client.post(f'/api/attempts/{aid}/submit')
        self.assertEqual(self.beat(aid, 2, 5).json()['reason'], 'ended')
        data = self.report()
        self.assertFalse(data['days'][0]['activities'][0]['validCompletion'])
        self.assertTrue(data['days'][1]['activities'][0]['validCompletion'])
        self.now += 86400
        self.assertEqual(self.report()['summary']['streak'], 1)
        self.now += 86400
        self.assertEqual(self.report()['summary']['streak'], 0)
        self.assertEqual(self.report()['summary']['best'], 1)
        # Renew only synthetic test session for querying a different year.
        self.now = datetime(2027, 1, 1, tzinfo=REPORT_TIMEZONE).timestamp()
        with self.factory.begin() as session:
            session.get(AuthSession, digest(self.tokens[0])).expires_at = self.now+86400
        self.assertEqual(self.report(2026)['summary']['best'], 1)
        self.assertEqual(self.report(2027)['days'], [])

    @unittest.skipUnless(os.environ.get('TEST_DATABASE_URL', '').startswith('mysql'), 'MySQL row-lock check')
    def test_concurrent_heartbeats_distinct_attempts_and_duplicate(self):
        aids = [self.start(), self.start()]
        cookies = dict(self.client.cookies)
        streams = [str(uuid4()), str(uuid4())]
        def call(i, seq, seconds):
            with TestClient(self.app) as client:
                client.cookies.update(cookies)
                return self.beat(aids[i], seq, seconds, streams[i], client=client).json()
        with ThreadPoolExecutor(max_workers=4) as pool:
            rows = list(pool.map(lambda i: call(i, 0, 0), [0, 1]))
            self.assertEqual(sum(x['accepted'] for x in rows), 1)
            winner = next(i for i, x in enumerate(rows) if x['accepted'])
            self.now += 5
            rows = list(pool.map(lambda _: call(winner, 1, 5), range(4)))
            self.assertEqual(sum(x['creditedSeconds'] for x in rows), 5)
            loser = 1-winner
            self.assertEqual(call(loser, 1, 5)['reason'], 'busy')
        self.assertEqual(sum(a['activeSeconds'] for d in self.report()['days'] for a in d['activities']), 5)


class CalendarTests(unittest.TestCase):
    def test_streak_across_year_week_and_break(self):
        days = [date(2024, 12, 30), date(2024, 12, 31), date(2025, 1, 1)]
        result = streak_summary(days, date(2025, 1, 2))
        self.assertEqual((result['streak'], result['best'], result['learned']), (3, 3, 3))
        self.assertEqual(result['weekDays'], ['2024-12-30','2024-12-31','2025-01-01','2025-01-02','2025-01-03','2025-01-04','2025-01-05'])
        result = streak_summary(days, date(2025, 1, 3))
        self.assertEqual((result['streak'], result['best']), (0, 3))

    def test_additive_migration_preserves_legacy_results(self):
        import tempfile
        from app.db.database import database
        with tempfile.TemporaryDirectory() as tmp:
            engine, factory = database(f'sqlite:///{tmp}/migration.sqlite')
            try:
                with engine.begin() as connection:
                    connection.execute(text('CREATE TABLE attempts (id VARCHAR(36) PRIMARY KEY, owner_hash VARCHAR(64), result JSON, version_id VARCHAR(36), started_at DOUBLE, ends_at DOUBLE)'))
                    connection.execute(text('INSERT INTO attempts (id, owner_hash, result) VALUES (:id, :owner, :result)'), {'id':'legacy','owner':'old','result':'{"elapsedSeconds":100}'})
                migrate(engine)
                migrate(engine)
                with engine.connect() as connection:
                    self.assertEqual(connection.execute(text('SELECT owner_hash, result, rhythm_completed_at FROM attempts')).one(), ('old', '{"elapsedSeconds":100}', None))
            finally:
                engine.dispose()
