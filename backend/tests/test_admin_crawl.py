import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import create_app
from app.core.auth import digest
from app.db.database import Base, AuthSession, User, database
from sqlalchemy import delete
from uuid import uuid4
from worker.admin_jobs import JobQueue


class AdminCrawlTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, ADMIN_GOOGLE_EMAILS="admin@gmail.com", APP_ORIGIN="http://127.0.0.1:5173",
                              IMPORT_DATA_ROOT=self.temp.name)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.engine, self.factory = database(os.environ.get('TEST_DATABASE_URL') or f'sqlite:///{self.temp.name}/admin.sqlite')
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.now = 1000.0
        self.admin_id, self.user_id = str(uuid4()), str(uuid4())
        self.admin_token, self.user_token = str(uuid4()), str(uuid4())
        with self.factory.begin() as session:
            session.add_all([
                User(id=self.admin_id, google_sub=self.admin_id, name='Synthetic admin', email='admin@gmail.com'),
                User(id=self.user_id, google_sub=self.user_id, name='Synthetic learner', email='user@gmail.com')])
            session.flush()
            session.add_all([
                AuthSession(token_hash=digest(self.admin_token), user_id=self.admin_id, expires_at=self.now+600),
                AuthSession(token_hash=digest(self.user_token), user_id=self.user_id, expires_at=self.now+600)])
        self.addCleanup(self.remove_accounts)
        self.app = create_app(self.factory, clock=lambda: self.now, secure_cookie=False)
        self.client = TestClient(self.app)
        self.client.cookies.set('testtap_auth', self.admin_token)
        self.addCleanup(self.client.close)
        self.headers = {"Origin": "http://127.0.0.1:5173"}
        self.body = {"source_id": "vqa-official-answers-2025", "command": "discover",
                     "page_url": "https://vqa.moet.gov.vn/synthetic", "max_pages": 1}

    def post(self, body=None):
        return self.client.post("/api/admin/crawl/jobs", json=body or self.body, headers=self.headers)

    def remove_accounts(self):
        with self.factory.begin() as session:
            session.execute(delete(AuthSession).where(AuthSession.user_id.in_([self.admin_id, self.user_id])))
            session.execute(delete(User).where(User.id.in_([self.admin_id, self.user_id])))

    def test_all_routes_require_admin_and_ignore_legacy_key(self):
        for cookie, expected in ((None, 401), (self.user_token, 403)):
            with TestClient(self.app) as client, patch.dict(os.environ, ADMIN_CRAWL_TOKEN='a'*40):
                if cookie:
                    client.cookies.set('testtap_auth', cookie)
                for path in ('/admin/crawl', '/api/admin/crawl/workspace', '/api/admin/crawl/sources', '/api/admin/crawl/jobs', '/api/admin/crawl/jobs/missing'):
                    response = client.get(path, headers={'Authorization':'Bearer '+'a'*40, 'X-Role':'admin'})
                    self.assertEqual(response.status_code, expected)
                    self.assertNotIn('id="crawl"', response.text)
                self.assertEqual(client.post('/api/admin/crawl/jobs', json=self.body,
                    headers={**self.headers, 'Authorization':'Bearer '+'a'*40}).status_code, expected)

    def test_page_has_existing_form_without_key_and_api_requires_live_role(self):
        response = self.client.get('/admin/crawl')
        self.assertEqual(response.status_code, 200)
        for element in ('quick-import-panel', 'quick-url-preset', 'quick-url', 'quick-exam-files', 'quick-answer-files', 'quick-preview', 'quick-publish-btn'):
            self.assertIn(f'id="{element}"', response.text)
        self.assertNotIn('id="advanced-tools"', response.text)
        self.assertNotIn('id="token"', response.text)
        self.assertNotIn('Authorization', response.text)
        self.assertEqual(self.client.get('/api/auth/me').json()['user']['role'], 'admin')
        with patch.dict(os.environ, ADMIN_GOOGLE_EMAILS=''):
            self.assertEqual(self.client.get('/api/admin/crawl/jobs').status_code, 403)
            self.assertEqual(self.client.get('/api/auth/me').json()['user']['role'], 'user')
        self.now += 601
        self.assertEqual(self.client.get('/api/admin/crawl/jobs').status_code, 401)

    def test_embedded_workspace_preserves_crawl_and_ocr_without_duplicate_header(self):
        response = self.client.get('/api/admin/crawl/workspace')
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response.headers['cache-control'])
        for control in ('tab-url', 'tab-images', 'quick-url-panel', 'quick-images-panel', 'quick-preview', 'quick-publish-btn'):
            self.assertIn(f'id="{control}"', response.text)
        self.assertNotIn('id="advanced-tools"', response.text)
        self.assertIn('display:none!important', response.text)
        with patch.dict(os.environ, ADMIN_GOOGLE_EMAILS=''):
            self.assertEqual(self.client.get('/api/admin/crawl/workspace').status_code, 403)

    def test_cookie_writes_require_same_origin(self):
        for headers in ({}, {'Origin':'https://evil.invalid'},
                        {**self.headers, 'Sec-Fetch-Site':'cross-site'}):
            self.assertEqual(self.client.post('/api/admin/crawl/jobs', json=self.body, headers=headers).status_code, 403)
        self.assertEqual(JobQueue(self.temp.name, self.factory).list(), [])
        self.assertEqual(self.post().status_code, 202)

    def test_enqueue_dedup_and_worker_discovery(self):
        with patch("worker.admin_jobs.Crawler") as crawler:
            crawler.return_value.discover.return_value = ["https://vqa.moet.gov.vn/synthetic.pdf"]
            response = self.post()
            self.assertEqual(response.status_code, 202)
            job = response.json()
            self.assertEqual(job["status"], "queued")
            self.assertEqual(self.post().json()["id"], job["id"])
            crawler.assert_not_called()  # HTTP request must not crawl.
            result = JobQueue(self.temp.name, self.factory).run_one()
            self.assertEqual(result["status"], "discovered")
            crawler.return_value.discover.assert_called_once()
            crawler.return_value.close.assert_called_once()
        self.assertEqual(self.client.get("/api/admin/crawl/jobs/" + job["id"],
                                       headers=self.headers).json()["result"], result["result"])

    def test_invalid_sources_limits_and_origins(self):
        for change in ({"source_id": "unknown"}, {"page_url": "https://evil.invalid/page"},
                       {"max_pages": 100}, {"allowed_hosts": ["localhost"]},
                       {"command": "ingest", "exam_pdf": "https://localhost/a.pdf",
                        "answer_pdf": "https://vqa.moet.gov.vn/a.pdf"}):
            self.assertEqual(self.post({**self.body, **change}).status_code, 422)
        response = self.client.post("/api/admin/crawl/jobs", json=self.body,
                                    headers={**self.headers, "Origin": "https://other.invalid"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(JobQueue(self.temp.name, self.factory).list(), [])

    def test_worker_failure_is_durable_and_closes_crawler(self):
        job = self.post().json()
        with patch("worker.admin_jobs.Crawler") as crawler:
            crawler.return_value.discover.side_effect = ValueError("robots denied")
            result = JobQueue(self.temp.name, self.factory).run_one()
            crawler.return_value.close.assert_called_once()
        self.assertEqual(result["status"], "failed")
        self.assertIn("robots denied", JobQueue(self.temp.name, self.factory).get(job["id"])["error"])
        self.assertIsNone(JobQueue(self.temp.name, self.factory).run_one())

    def test_ingest_never_publishes(self):
        body = {**self.body, "command": "ingest", "exam_pdf": "https://vqa.moet.gov.vn/exam.pdf",
                "answer_pdf": "https://vqa.moet.gov.vn/answer.pdf", "expected_count": 1,
                "exam": {"id": "synthetic", "version": 1, "title": "Synthetic", "subject": "english",
                         "exam_code": "101", "duration_seconds": 600,
                         "scoring_policy": "single-choice-equal-10-v1"}}
        self.assertEqual(self.post(body).status_code, 202)
        with patch("worker.admin_jobs.ingest", return_value={"status": "needs_review"}) as ingest:
            result = JobQueue(self.temp.name, self.factory).run_one()
            ingest.assert_called_once()
        self.assertEqual(result["status"], "needs_review")

    def test_bundled_and_xlsx_ingest_modes_and_subject_controls(self):
        page = self.client.get('/admin/crawl')
        self.assertEqual(page.status_code, 200)
        for control in ('subject-select', 'preview-subject', 'quick-answer-files'):
            self.assertIn(f'id="{control}"', page.text)
        self.assertIn('.xlsx', page.text)

        bundled_body = {
            "source_id": "toanmath-long-an-2025",
            "command": "ingest",
            "page_url": "https://toanmath.com/de-toan-2024",
            "max_pages": 1,
            "ingest_mode": "pdf_bundled",
            "subject_filter": "math",
            "exam_pdf": "https://toanmath.com/de-toan-2024.pdf",
            "expected_count": 50,
            "exam": {
                "id": "math-2024-101",
                "version": 1,
                "title": "Toán 2024",
                "subject": "math",
                "exam_code": "101",
                "duration_seconds": 5400,
                "scoring_policy": "single-choice-equal-10-v1",
            },
        }
        res = self.post(bundled_body)
        self.assertEqual(res.status_code, 202)
        self.assertEqual(res.json()["config"]["ingest_mode"], "pdf_bundled")

        xlsx_body = {
            "source_id": "hanoi-survey-2025",
            "command": "ingest",
            "page_url": "https://thptnguyenquoctrinh.hanoi.edu.vn/khao-sat",
            "max_pages": 1,
            "ingest_mode": "pdf_plus_xlsx",
            "subject_filter": "physics",
            "exam_pdf": "https://thptnguyenquoctrinh.hanoi.edu.vn/de-ly-12.pdf",
            "answer_pdf": "https://thptnguyenquoctrinh.hanoi.edu.vn/dap-an-ly-12.xlsx",
            "expected_count": 40,
            "exam": {
                "id": "physics-2024-201",
                "version": 1,
                "title": "Vật lý 2024",
                "subject": "physics",
                "exam_code": "201",
                "duration_seconds": 3000,
                "scoring_policy": "single-choice-equal-10-v1",
            },
        }
        res_xlsx = self.post(xlsx_body)
        self.assertEqual(res_xlsx.status_code, 202)
        self.assertIn("answer_xlsx", res_xlsx.json()["config"])

    def test_worker_lock_preserves_pending_job(self):
        job = self.post().json()
        queue = JobQueue(self.temp.name, self.factory)
        lock = queue.jobs / ".worker-lock"
        lock.mkdir()
        try:
            with self.assertRaises(ValueError):
                queue.run_one()
            self.assertEqual(queue.get(job["id"])["status"], "queued")
        finally:
            lock.rmdir()

    def test_site_command_exact_url_and_no_network_in_http(self):
        from worker.site_adapters import ZIM_URL
        body = {**self.body, "source_id": "zim-english-2024", "command": "site_import", "page_url": ZIM_URL}
        with patch('worker.site_import.Crawler') as crawler:
            response = self.post(body)
            self.assertEqual(response.status_code, 202)
            crawler.assert_not_called()
        self.assertEqual(self.post(body).json()['id'], response.json()['id'])
        for url in (ZIM_URL + '?next=localhost', 'https://media.zim.vn/arbitrary.jpg'):
            self.assertEqual(self.post({**body, 'page_url': url}).status_code, 422)

    def test_normalized_routes_admin_origin_and_review_gate(self):
        from app.db.database import OcrJob
        job_id = str(uuid4())
        with self.factory.begin() as session:
            session.add(OcrJob(id=job_id, created_at=self.now, status='needs_review',
                              fingerprint='a'*64, content={'files': [], 'pages': [], 'errors': []}))
        self.addCleanup(self.remove_site_ocr, job_id)
        paths = [f'/api/admin/crawl/ocr/{job_id}/normalized', f'/api/admin/crawl/ocr/{job_id}/normalized/review']
        body = {'text': '{}', 'answer_reference': 'https://example.org/key', 'verification_notes': 'Synthetic'}
        for path in paths:
            self.assertEqual(self.client.post(path, json=body).status_code, 403)
            with TestClient(self.app) as other:
                self.assertEqual(other.post(path, json=body, headers=self.headers).status_code, 401)
                other.cookies.set('testtap_auth', self.user_token)
                self.assertEqual(other.post(path, json=body, headers=self.headers).status_code, 403)
        self.assertEqual(self.client.post(paths[0], json=body, headers=self.headers).status_code, 422)
        self.assertEqual(self.client.post(paths[1], json={}, headers=self.headers).status_code, 409)
        self.now += 601
        self.assertEqual(self.client.post(paths[1], json={}, headers=self.headers).status_code, 401)

    def remove_site_ocr(self, job_id):
        from app.db.database import OcrJob
        with self.factory.begin() as session:
            session.execute(delete(OcrJob).where(OcrJob.id == job_id))
