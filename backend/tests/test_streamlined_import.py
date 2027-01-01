"""Tests for streamlined 2-click URL/image analyze, preview, and 1-click publish workflow."""

import base64
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.auth import digest
from app.database import AuthSession, Base, User, database
from app.main import create_app
from worker.exam_builder import (
    build_exam_package,
    match_url_to_profile,
    parse_answer_text,
    select_exam_and_answer_assets,
    supported_url_profiles,
)


def make_pdf_bytes(lines):
    writer = PdfWriter()
    page = writer.add_blank_page(width=600, height=800)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})
    })
    stream = DecodedStreamObject()
    stream.set_data(("BT /F1 11 Tf 30 750 Td 14 TL " + "\n".join(f"({line}) Tj T*" for line in lines) + " ET").encode())
    page[NameObject("/Contents")] = writer._add_object(stream)
    import io
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


class ExamBuilderUnitTests(unittest.TestCase):
    def test_supported_url_profiles_excludes_uncrawlable_sources_and_rejects_bad_urls(self):
        ids = {p["id"] for p in supported_url_profiles()}
        self.assertIn("government-english-2026", ids)
        self.assertIn("government-english-2025-sample", ids)
        self.assertNotIn("vqa-official-answers-2025", ids)
        self.assertNotIn("socson-school-survey", ids)

        matched = match_url_to_profile(
            "https://xaydungchinhsach.chinhphu.vn/thi-tot-nghiep-thpt-2026-de-thi-tieng-anh-va-goi-y-dap-an-119260612132828853.htm"
        )
        self.assertEqual(matched["id"], "government-english-2026")
        matched_2025 = match_url_to_profile(
            "https://xaydungchinhsach.chinhphu.vn/de-tham-khao-thi-tot-nghiep-thpt-mon-tieng-anh-tu-nam-2025-119241018160057549.htm"
        )
        self.assertEqual(matched_2025["id"], "government-english-2025-sample")
        for bad in ("https://evil.invalid/exam.htm", "https://vqa.moet.gov.vn/vi/news/a.html", "http://xaydungchinhsach.chinhphu.vn/a.htm"):
            with self.assertRaises(ValueError):
                match_url_to_profile(bad)

    def test_select_assets_separates_exam_and_answer_and_drops_other_subjects(self):
        bundle = {
            "detected_metadata": {"exam_codes": ["1116"]},
            "assets": [
                {"role": "exam_page", "format_hint": "image", "section": "Đề thi mã đề 1116", "label": "Trang 1", "url": "https://xdcs.cdnchinhphu.vn/dethitienganh1.jpg", "order": 1},
                {"role": "exam_page", "format_hint": "image", "section": "Đề thi môn Toán 2026", "label": "Toán", "url": "https://xdcs.cdnchinhphu.vn/toan.jpg", "order": 2},
                {"role": "answer_pdf", "format_hint": "pdf", "section": "Đáp án Tiếng Anh", "label": "PDF", "url": "https://xdcs.cdnchinhphu.vn/12dapantienganh.pdf", "order": 3},
                {"role": "answer_table", "format_hint": "image", "section": "Đáp án", "label": "Thumb", "url": "https://xdcs.cdnchinhphu.vn/thumb_w/300/x.jpg", "order": 4},
            ],
        }
        exam_a, ans_a, code = select_exam_and_answer_assets(bundle)
        self.assertEqual(code, "1116")
        self.assertEqual([a["url"] for a in exam_a], ["https://xdcs.cdnchinhphu.vn/dethitienganh1.jpg"])
        self.assertEqual([a["url"] for a in ans_a], ["https://xdcs.cdnchinhphu.vn/12dapantienganh.pdf"])

    def test_parse_horizontal_answer_table_and_build_exam_with_passages(self):
        ans_pages = [{
            "page": 1,
            "text": (
                "Cau 1 2 3 4\n"
                "Chon A Cc B DB\n"
                "Cau 1 6 7 8\n"
                "Chon é A D A.\n"
            ),
        }]
        answers, warnings = parse_answer_text(ans_pages)
        self.assertEqual(answers, {1: "A", 2: "C", 3: "B", 4: "D", 5: "C", 6: "A", 7: "D", 8: "A"})
        self.assertEqual(warnings, [])

        exam_pages = [{
            "page": 1,
            "text": (
                "Mã đề: MH-2025\n"
                "Read the following advertisement and mark A, B, C or D on your answer sheet to\n"
                "indicate the best option from I to 2.\n"
                "Join our community coding club this weekend. We teach Python and web design to high school learners.\n"
                "Question 1: Blank (1)? A. Alpha B. Beta €, Gamma D. Delta\n"
                ". Question 2: Blank (2)? A.c-a-b B.b-c-a C.a-b-c D.c-b-a\n"
                "Question 3: Stand-alone 3? A. Red B. Blue C. Green D. Yellow\n"
                "Question 4: Stand-alone 4? A. Sun B. Moon C. Star D. Sky\n"
            ),
        }]
        built = build_exam_package(exam_pages, ans_pages, title="Test 2025", exam_code="MH-2025")
        self.assertEqual(built["summary"]["question_count"], 4)
        self.assertEqual(built["summary"]["answered_count"], 4)
        self.assertEqual(built["summary"]["passages_count"], 1)
        self.assertEqual(built["summary"]["invalid_options"], [])
        self.assertEqual([q["answer"] for q in built["package"]["questions"]], ["A", "C", "B", "D"])
        self.assertEqual(built["package"]["questions"][0]["passage_id"], "p1")
        self.assertEqual(built["package"]["questions"][1]["passage_id"], "p1")
        self.assertIsNone(built["package"]["questions"][2]["passage_id"])


class StreamlinedAdminApiTests(unittest.TestCase):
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
        self.engine, self.factory = database(f"sqlite:///{self.temp.name}/streamlined.sqlite")
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.now = 1000.0
        self.admin_id = str(uuid4())
        self.admin_token = str(uuid4())
        with self.factory.begin() as session:
            session.add(User(id=self.admin_id, google_sub=self.admin_id, name="Admin", email="admin@gmail.com"))
            session.flush()
            session.add(AuthSession(token_hash=digest(self.admin_token), user_id=self.admin_id, expires_at=self.now + 600))
        self.app = create_app(self.factory, clock=lambda: self.now, secure_cookie=False)
        self.client = TestClient(self.app)
        self.client.cookies.set("testtap_auth", self.admin_token)
        self.addCleanup(self.client.close)
        self.headers = {"Origin": "http://127.0.0.1:5173"}

    def test_ui_renders_clean_two_click_controls_without_legacy_advanced_tools(self):
        res = self.client.get("/api/admin/crawl/workspace")
        self.assertEqual(res.status_code, 200)
        for control in ("quick-import-panel", "quick-url-panel", "quick-images-panel", "quick-exam-files", "quick-answer-files", "quick-preview", "quick-publish-btn"):
            self.assertIn(f'id="{control}"', res.text)
        for removed in ("advanced-tools", "crawl-panel", "queue-panel", "ocr-panel", "site-draft", "publish-panel"):
            self.assertNotIn(f'id="{removed}"', res.text)

        urls_res = self.client.get("/api/admin/crawl/supported-urls")
        self.assertEqual(urls_res.status_code, 200)
        ids = {item["id"] for item in urls_res.json()}
        self.assertIn("government-english-2026", ids)
        self.assertIn("government-english-2025-sample", ids)
        self.assertNotIn("vqa-official-answers-2025", ids)

    def test_analyze_url_blocks_unsupported_url_in_sync_and_async_modes(self):
        for async_mode in (False, True):
            res = self.client.post(
                "/api/admin/crawl/analyze-url",
                json={"url": "https://unsupported.example.com/exam.html", "async_mode": async_mode},
                headers=self.headers,
            )
            self.assertEqual(res.status_code, 422)

    def test_async_url_task_returns_202_and_completes_via_poll(self):
        import time
        fake_result = {
            "package": {
                "schema_version": "0.1.0",
                "exam": {"id": "mock-2025", "version": 1, "title": "Mock 2025", "subject": "english", "exam_code": "MH-2025", "duration_seconds": 3000, "scoring_policy": "single-choice-equal-10-v1"},
                "source": {"id": "government-english-2025-sample", "kind": "permission_granted", "reference": "https://xaydungchinhsach.chinhphu.vn/a.htm", "rights_status": "pending", "rights_evidence": "ok", "original_sha256": "a" * 64},
                "passages": [],
                "questions": [],
                "review": {"status": "needs_review", "reviewer": None, "reviewed_content_sha256": None, "notes": "ok"},
            },
            "summary": {"question_count": 40, "answered_count": 40, "passages_count": 5, "duration_seconds": 3000},
            "warnings": [],
        }
        with patch("app.analyze_tasks.analyze_from_url", return_value=fake_result):
            res = self.client.post(
                "/api/admin/crawl/analyze-url",
                json={
                    "url": "https://xaydungchinhsach.chinhphu.vn/de-tham-khao-thi-tot-nghiep-thpt-mon-tieng-anh-tu-nam-2025-119241018160057549.htm",
                    "exam_code": "MH-2025",
                    "async_mode": True,
                },
                headers=self.headers,
            )
            self.assertEqual(res.status_code, 202)
            task_id = res.json()["task_id"]
            state = None
            for _ in range(40):
                poll = self.client.get(f"/api/admin/crawl/analyze-tasks/{task_id}")
                self.assertEqual(poll.status_code, 200)
                state = poll.json()
                if state["status"] in {"done", "failed"}:
                    break
                time.sleep(0.05)
            self.assertEqual(state["status"], "done")
            self.assertEqual(state["result"]["summary"]["question_count"], 40)

    def test_chunked_session_upload_analyze_then_publish_without_rights_field(self):
        import time
        exam_pdf = make_pdf_bytes([
            "Exam code: 999",
            "Question 1. Pick B.",
            "A. One B. Two C. Three D. Four",
            "Question 2. Pick D.",
            "A. Red B. Blue C. Green D. Yellow",
        ])
        ans_pdf = make_pdf_bytes(["Exam code: 999", "1: B", "2: D"])

        sess = self.client.post("/api/admin/crawl/analyze-sessions", json={}, headers=self.headers)
        self.assertEqual(sess.status_code, 201)
        sid = sess.json()["session_id"]

        # Split exam_pdf into 2 chunks to exercise chunked reassembly.
        mid = len(exam_pdf) // 2
        for idx, part in enumerate((exam_pdf[:mid], exam_pdf[mid:])):
            up = self.client.post(
                f"/api/admin/crawl/analyze-sessions/{sid}/chunks",
                json={"role": "exam", "file_index": 0, "chunk_index": idx, "data": base64.b64encode(part).decode()},
                headers=self.headers,
            )
            self.assertEqual(up.status_code, 200)

        up_ans = self.client.post(
            f"/api/admin/crawl/analyze-sessions/{sid}/chunks",
            json={"role": "answer", "file_index": 0, "chunk_index": 0, "data": base64.b64encode(ans_pdf).decode()},
            headers=self.headers,
        )
        self.assertEqual(up_ans.status_code, 200)

        started = self.client.post(
            f"/api/admin/crawl/analyze-sessions/{sid}/start",
            json={"title": "Synthetic Chunked Exam", "exam_code": "999"},
            headers=self.headers,
        )
        self.assertEqual(started.status_code, 202)
        task_id = started.json()["task_id"]

        state = None
        for _ in range(60):
            poll = self.client.get(f"/api/admin/crawl/analyze-tasks/{task_id}")
            self.assertEqual(poll.status_code, 200)
            state = poll.json()
            if state["status"] in {"done", "failed"}:
                break
            time.sleep(0.05)
        self.assertEqual(state["status"], "done")
        preview = state["result"]
        self.assertEqual(preview["summary"]["question_count"], 2)
        self.assertEqual([q["answer"] for q in preview["package"]["questions"]], ["B", "D"])

        # Click 2: Publish immediately without requiring rights_evidence or review_notes.
        pub = self.client.post(
            "/api/admin/crawl/publish",
            json={"text": json.dumps(preview["package"]), "confirmed_review": True},
            headers=self.headers,
        )
        self.assertEqual(pub.status_code, 201)
        exams = self.client.get("/api/exams").json()
        self.assertTrue(any(e["id"] == preview["package"]["exam"]["id"] for e in exams))


if __name__ == "__main__":
    unittest.main()
