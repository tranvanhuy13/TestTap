"""Tests for admin direct JSON publish and OCR draft publish endpoints and UI controls."""

import copy
import json
import os
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.auth import digest
from app.db.database import AdminAudit, AuthSession, Base, OcrJob, User, database
from app.main import create_app


def valid_package(exam_id="synthetic-publish-01", question_count=2):
    questions = [
        {
            "id": f"q{n}",
            "type": "single_choice",
            "stem": f"Choose option A for question {n}.",
            "passage_id": None,
            "source_pages": [1],
            "answer_pages": [2],
            "options": [{"id": c, "text": f"Choice {c}"} for c in "ABCD"],
            "answer": "A",
            "explanation": {
                "status": "approved",
                "why_correct": "Đáp án A là lựa chọn đúng.",
                "alternatives": {"B": "Sai.", "C": "Sai.", "D": "Sai."},
                "evidence": "Self-authored test evidence.",
            },
        }
        for n in range(1, question_count + 1)
    ]
    return {
        "schema_version": "0.1.0",
        "exam": {
            "id": exam_id,
            "version": 1,
            "title": "Đề kiểm thử xuất bản trực tiếp",
            "subject": "english",
            "exam_code": "1116",
            "duration_seconds": 3000,
            "scoring_policy": "single-choice-equal-10-v1",
        },
        "source": {
            "id": "self-authored-publish",
            "kind": "original",
            "reference": "https://example.test/self-authored",
            "rights_status": "pending",
            "rights_evidence": "",
            "original_sha256": "a" * 64,
        },
        "passages": [],
        "questions": questions,
        "review": {
            "status": "draft",
            "reviewer": None,
            "reviewed_content_sha256": None,
            "notes": "",
        },
    }


class AdminPublishTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(
            os.environ,
            ADMIN_GOOGLE_EMAILS="admin@gmail.com",
            APP_ORIGIN="http://127.0.0.1:5173",
            IMPORT_DATA_ROOT=self.temp.name,
        )
        self.env.start()
        self.addCleanup(self.env.stop)
        self.engine, self.factory = database(f"sqlite:///{self.temp.name}/publish.sqlite")
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.now = 1000.0
        self.admin_id, self.user_id = str(uuid4()), str(uuid4())
        self.admin_token, self.user_token = str(uuid4()), str(uuid4())
        with self.factory.begin() as session:
            session.add_all([
                User(id=self.admin_id, google_sub=self.admin_id, name="Admin", email="admin@gmail.com"),
                User(id=self.user_id, google_sub=self.user_id, name="User", email="user@gmail.com"),
            ])
            session.flush()
            session.add_all([
                AuthSession(token_hash=digest(self.admin_token), user_id=self.admin_id, expires_at=self.now + 600),
                AuthSession(token_hash=digest(self.user_token), user_id=self.user_id, expires_at=self.now + 600),
            ])
        self.app = create_app(self.factory, clock=lambda: self.now, secure_cookie=False)
        self.client = TestClient(self.app)
        self.client.cookies.set("testtap_auth", self.admin_token)
        self.addCleanup(self.client.close)
        self.headers = {"Origin": "http://127.0.0.1:5173"}

    def test_workspace_renders_publish_panel_and_site_publish_controls(self):
        for route in ("/admin/crawl", "/api/admin/crawl/workspace"):
            res = self.client.get(route)
            self.assertEqual(res.status_code, 200)
            for control in ("quick-preview", "preview-raw-json", "quick-publish-btn", "quick-publish-feedback"):
                self.assertIn(f'id="{control}"', res.text)
            self.assertNotIn('id="advanced-tools"', res.text)

    def test_direct_publish_requires_admin_origin_confirmation_and_publishes_to_library(self):
        pkg = valid_package("direct-exam-40q", question_count=40)
        body = {
            "text": json.dumps(pkg),
            "rights_evidence": "Self-authored test package",
            "review_notes": "Checked all 40 questions and answers.",
            "confirmed_review": True,
        }
        # Unauthenticated / non-admin / wrong origin must be rejected.
        with TestClient(self.app) as anon:
            self.assertEqual(anon.post("/api/admin/crawl/publish", json=body, headers=self.headers).status_code, 401)
            anon.cookies.set("testtap_auth", self.user_token)
            self.assertEqual(anon.post("/api/admin/crawl/publish", json=body, headers=self.headers).status_code, 403)
        self.assertEqual(self.client.post("/api/admin/crawl/publish", json=body).status_code, 403)

        # Unconfirmed review or unverified source must be rejected with 422.
        self.assertEqual(
            self.client.post("/api/admin/crawl/publish", json={**body, "confirmed_review": False}, headers=self.headers).status_code,
            422,
        )
        bad_pkg = copy.deepcopy(pkg)
        bad_pkg["source"]["kind"] = "unverified"
        self.assertEqual(
            self.client.post("/api/admin/crawl/publish", json={**body, "text": json.dumps(bad_pkg)}, headers=self.headers).status_code,
            422,
        )

        # Valid admin request publishes directly into exam_versions and logs AdminAudit.
        res = self.client.post("/api/admin/crawl/publish", json=body, headers=self.headers)
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data["exam_id"], "direct-exam-40q")
        self.assertEqual(data["question_count"], 40)

        exams = self.client.get("/api/exams").json()
        self.assertTrue(any(e["id"] == "direct-exam-40q" and e["questionCount"] == 40 for e in exams))

        with self.factory() as session:
            audit = session.scalar(select(AdminAudit).where(AdminAudit.target_name == "direct-exam-40q"))
            self.assertIsNotNone(audit)
            self.assertEqual(audit.action, "publish_exam")

    def test_ocr_draft_publish_gates_and_publishes_to_library(self):
        job_id = str(uuid4())
        pkg = valid_package("ocr-exam-401", question_count=2)
        with self.factory.begin() as session:
            session.add(OcrJob(
                id=job_id,
                created_at=self.now,
                status="text_review",
                fingerprint="f" * 64,
                content={
                    "files": ["input-0.png"],
                    "rights_evidence": "",
                    "pages": [{"index": 0, "original_text": "ok", "edited_text": "ok", "confirmed": True, "error": None}],
                    "completed": 1,
                    "total": 1,
                    "errors": [],
                    "site_import": {
                        "page_url": "https://example.test/self-authored",
                        "article_sha256": "a" * 64,
                        "exam_code": "1116",
                        "expected_count": 2,
                        "answer_verification": "admin_confirmed",
                        "verification_notes": "Verified all pages and answer key.",
                        "normalized_package": pkg,
                    },
                },
            ))

        # Missing rights_evidence rejected with 422.
        self.assertEqual(
            self.client.post(f"/api/admin/crawl/ocr/{job_id}/publish", json={"rights_evidence": "", "source_kind": "original"}, headers=self.headers).status_code,
            422,
        )

        # Valid request publishes into exam_versions and marks OCR job published.
        res = self.client.post(
            f"/api/admin/crawl/ocr/{job_id}/publish",
            json={"rights_evidence": "Owner verified rights.", "source_kind": "original"},
            headers=self.headers,
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["exam_id"], "ocr-exam-401")
        self.assertEqual(res.json()["job"]["status"], "published")
        exams = self.client.get("/api/exams").json()
        self.assertTrue(any(e["id"] == "ocr-exam-401" for e in exams))


if __name__ == "__main__":
    unittest.main()
