import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import create_app
from worker.admin_jobs import JobQueue


class AdminCrawlTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, ADMIN_CRAWL_TOKEN="a" * 40,
                              IMPORT_DATA_ROOT=self.temp.name)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.client = TestClient(create_app())
        self.addCleanup(self.client.close)
        self.headers = {"Authorization": "Bearer " + "a" * 40}
        self.body = {"source_id": "vqa-official-answers-2025", "command": "discover",
                     "rights_evidence": "Synthetic permission evidence", "max_pages": 2}

    def post(self, body=None):
        return self.client.post("/api/admin/crawl/jobs", json=body or self.body, headers=self.headers)

    def test_auth_on_all_private_routes_and_disabled_by_default(self):
        for path in ("sources", "jobs", "jobs/not-an-id"):
            self.assertEqual(self.client.get("/api/admin/crawl/" + path).status_code, 401)
        self.assertEqual(self.client.post("/api/admin/crawl/jobs", json=self.body).status_code, 401)
        with patch.dict(os.environ, ADMIN_CRAWL_TOKEN=""):
            self.assertEqual(self.client.get("/api/admin/crawl/jobs", headers=self.headers).status_code, 503)

    def test_enqueue_dedup_and_worker_discovery(self):
        with patch("worker.admin_jobs.Crawler") as crawler:
            crawler.return_value.discover.return_value = ["https://vqa.moet.gov.vn/synthetic.pdf"]
            response = self.post()
            self.assertEqual(response.status_code, 202)
            job = response.json()
            self.assertEqual(job["status"], "queued")
            self.assertEqual(self.post().json()["id"], job["id"])
            crawler.assert_not_called()  # HTTP request must not crawl.
            result = JobQueue(self.temp.name).run_one()
            self.assertEqual(result["status"], "discovered")
            crawler.return_value.discover.assert_called_once()
            crawler.return_value.close.assert_called_once()
        self.assertEqual(self.client.get("/api/admin/crawl/jobs/" + job["id"],
                                       headers=self.headers).json()["result"], result["result"])

    def test_invalid_sources_limits_and_origins(self):
        for change in ({"source_id": "unknown"}, {"rights_evidence": " " * 20},
                       {"max_pages": 100}, {"allowed_hosts": ["localhost"]},
                       {"command": "ingest", "exam_pdf": "https://localhost/a.pdf",
                        "answer_pdf": "https://vqa.moet.gov.vn/a.pdf"}):
            self.assertEqual(self.post({**self.body, **change}).status_code, 422)
        response = self.client.post("/api/admin/crawl/jobs", json=self.body,
                                    headers={**self.headers, "Origin": "https://other.invalid"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(JobQueue(self.temp.name).list(), [])

    def test_worker_failure_is_durable_and_closes_crawler(self):
        job = self.post().json()
        with patch("worker.admin_jobs.Crawler") as crawler:
            crawler.return_value.discover.side_effect = ValueError("robots denied")
            result = JobQueue(self.temp.name).run_one()
            crawler.return_value.close.assert_called_once()
        self.assertEqual(result["status"], "failed")
        self.assertIn("robots denied", JobQueue(self.temp.name).get(job["id"])["error"])
        self.assertIsNone(JobQueue(self.temp.name).run_one())

    def test_ingest_never_publishes(self):
        body = {**self.body, "command": "ingest", "exam_pdf": "https://vqa.moet.gov.vn/exam.pdf",
                "answer_pdf": "https://vqa.moet.gov.vn/answer.pdf", "expected_count": 1,
                "exam": {"id": "synthetic", "version": 1, "title": "Synthetic", "subject": "english",
                         "exam_code": "101", "duration_seconds": 600,
                         "scoring_policy": "single-choice-equal-10-v1"}}
        self.assertEqual(self.post(body).status_code, 202)
        with patch("worker.admin_jobs.ingest", return_value={"status": "needs_review"}) as ingest:
            result = JobQueue(self.temp.name).run_one()
            ingest.assert_called_once()
        self.assertEqual(result["status"], "needs_review")

    def test_worker_lock_preserves_pending_job(self):
        job = self.post().json()
        queue = JobQueue(self.temp.name)
        lock = queue.jobs / ".worker-lock"
        lock.mkdir()
        try:
            with self.assertRaises(ValueError):
                queue.run_one()
            self.assertEqual(queue.get(job["id"])["status"], "queued")
        finally:
            lock.rmdir()
