import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.db.database import Base, database
from app.main import create_app
from app.core.operations import RequestLimiter


class OperationsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.engine, self.factory = database(os.environ.get('TEST_DATABASE_URL') or
                                             f'sqlite:///{self.temp.name}/ops.sqlite')
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.now = 0.0
        self.limiter = RequestLimiter(limits={'attempts':2,'oauth':2,'admin':2},
                                      clock=lambda:self.now, max_keys=3)
        self.client = TestClient(create_app(self.factory, secure_cookie=False, limiter=self.limiter))
        self.addCleanup(self.client.close)

    def test_attempt_throttle_preserves_existing_save_and_submit_routes(self):
        for _ in range(2):
            self.assertEqual(self.client.post('/api/attempts', json={'examId':'missing'}).status_code, 404)
        denied = self.client.post('/api/attempts', json={'examId':'missing'})
        self.assertEqual(denied.status_code,429)
        self.assertEqual(denied.headers['Retry-After'],'60')
        self.assertEqual(denied.headers['Cache-Control'],'no-store')
        for _ in range(4):
            self.assertEqual(self.client.post('/api/attempts/missing/submit').status_code,404)
            self.assertEqual(self.client.put('/api/attempts/missing/answers', json={
                'questionId':'q1','optionId':'A'}).status_code,404)
        self.now = 60
        self.assertEqual(self.client.post('/api/attempts', json={'examId':'missing'}).status_code,404)

    def test_google_and_admin_limits_are_independent(self):
        with patch.dict(os.environ, GOOGLE_CLIENT_ID='', ADMIN_GOOGLE_EMAILS=''):
            for _ in range(2):
                self.assertEqual(self.client.get('/api/auth/google/start').status_code,503)
                self.assertEqual(self.client.get('/api/admin/crawl/jobs').status_code,401)
            self.assertEqual(self.client.get('/api/auth/google/start').status_code,429)
            self.assertEqual(self.client.get('/api/admin/crawl/jobs').status_code,429)
            self.assertEqual(self.client.get('/api/health/live').status_code,200)

    def test_capacity_is_bounded_and_recovers_after_window(self):
        for peer in ['one','two','three']:
            self.assertEqual(self.limiter.retry_after('POST','/api/attempts',peer),0)
        self.assertGreater(self.limiter.retry_after('POST','/api/attempts','four'),0)
        self.assertEqual(len(self.limiter.entries),3)
        self.now=60
        self.assertEqual(self.limiter.retry_after('POST','/api/attempts','four'),0)
        self.assertLessEqual(len(self.limiter.entries),3)

    def test_parallel_requests_share_one_limit(self):
        limiter=RequestLimiter(limits={'attempts':20,'oauth':10,'admin':60}, clock=lambda:0)
        with ThreadPoolExecutor(max_workers=8) as pool:
            results=list(pool.map(lambda _:limiter.retry_after('POST','/api/attempts','same-peer'), range(80)))
        self.assertEqual(results.count(0),20)
        self.assertEqual(sum(value>0 for value in results),60)

    def test_readiness_and_logs_do_not_expose_query_or_credentials(self):
        self.assertEqual(self.client.get('/api/health/ready').json(),{'status':'ready'})
        with self.assertLogs('uvicorn.error.testtap', level='INFO') as logs:
            response = self.client.get('/api/health/live?code=private-code&state=private-state',
                                       headers={'Authorization':'Bearer private-token'})
        self.assertEqual(response.status_code,200)
        message=' '.join(logs.output)
        self.assertIn('/api/health/live',message)
        for forbidden in ['private-code','private-state','private-token','Authorization']:
            self.assertNotIn(forbidden,message)
        def broken():
            raise RuntimeError('private-database-password')
        with TestClient(create_app(factory=broken)) as client:
            with self.assertLogs('uvicorn.error.testtap', level='WARNING') as logs:
                failure=client.get('/api/health/ready')
            self.assertEqual(failure.status_code,503)
            self.assertEqual(failure.json(),{'status':'unavailable'})
            self.assertNotIn('private-database-password', ' '.join(logs.output)+failure.text)
