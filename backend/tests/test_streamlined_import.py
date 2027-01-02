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

from app.core.auth import digest
from app.db.database import AuthSession, Base, User, database
from app.main import create_app
from worker.exam_builder import (
    build_exam_package,
    match_url_to_profile,
    normalize_math_ocr_text,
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

    def test_supported_url_profiles_include_all_seven_subjects_and_bundled_math_aggregator(self):
        profiles = supported_url_profiles()
        by_id = {p["id"]: p for p in profiles}
        for expected_id in (
            "government-english-2024",
            "government-math-2024",
            "government-physics-2024",
            "government-chemistry-2024",
            "government-biology-2024",
            "government-history-2024",
            "government-geography-2024",
            "toanmath-long-an-2025",
        ):
            self.assertIn(expected_id, by_id)

        matched_math = match_url_to_profile(
            "https://xaydungchinhsach.chinhphu.vn/thi-tot-nghiep-thpt-2024-de-thi-mon-toan-119240627171214608.htm"
        )
        self.assertEqual(matched_math["id"], "government-math-2024")
        matched_toanmath = match_url_to_profile(
            "https://toanmath.com/2025/05/de-thi-thu-tot-nghiep-thpt-nam-2025-mon-toan-so-gddt-long-an.html"
        )
        self.assertEqual(matched_toanmath["id"], "toanmath-long-an-2025")

    def test_select_assets_keeps_math_physics_chemistry_and_embedded_pdf_while_dropping_unrelated_subjects(self):
        math_bundle = {
            "detected_metadata": {"exam_codes": ["102", "104"], "subjects": ["math", "literature"]},
            "assets": [
                {"role": "exam_page", "format_hint": "image", "section": "Đề thi tốt nghiệp THPT môn Toán năm 2024 (mã đề 102)", "label": "Trang 1", "url": "https://xdcs.cdnchinhphu.vn/m1.jpg", "order": 1},
                {"role": "exam_page", "format_hint": "image", "section": "Đề thi tốt nghiệp THPT môn Toán năm 2024 (mã đề 104)", "label": "Trang 1", "url": "https://xdcs.cdnchinhphu.vn/m104.jpg", "order": 2},
                {"role": "exam_page", "format_hint": "image", "section": "Đề thi môn Ngữ văn THPT 2024", "label": "Ngữ văn", "url": "https://xdcs.cdnchinhphu.vn/van.jpg", "order": 3},
                {"role": "answer_table", "format_hint": "image", "section": "Đáp án môn Toán", "label": "Đáp án", "url": "https://xdcs.cdnchinhphu.vn/da-toan.jpg", "order": 4},
            ],
        }
        exam_a, ans_a, code = select_exam_and_answer_assets(math_bundle, exam_code="102", target_subject="math")
        self.assertEqual(code, "102")
        self.assertEqual([a["url"] for a in exam_a], ["https://xdcs.cdnchinhphu.vn/m1.jpg"])
        self.assertEqual([a["url"] for a in ans_a], ["https://xdcs.cdnchinhphu.vn/da-toan.jpg"])

        bundled = {
            "detected_metadata": {"exam_codes": ["0101"], "subjects": ["math"]},
            "assets": [
                {"role": "embedded_pdf", "format_hint": "pdf", "section": "", "label": "PDF.js embed", "url": "https://toanmath.com/wp-content/uploads/2025/05/de-toan.pdf", "order": 0},
            ],
        }
        b_exam, b_ans, b_code = select_exam_and_answer_assets(bundled, target_subject="math")
        self.assertEqual(b_code, "0101")
        self.assertEqual(len(b_exam), 1)
        self.assertEqual(b_ans, [])

    def test_build_exam_package_preserves_subject_category_and_math_safe_options(self):
        pages = [{
            "page": 1,
            "text": (
                "Mã đề: 102\n"
                "Câu 1. Cho điểm A. và chất B. trong không gian Oxyz. Giá trị đúng là:\n"
                "A. 1 B. 2 C. 3 D. 4\n"
            ),
        }]
        ans_pages = [{"page": 1, "text": "Mã đề: 102\n1: C"}]
        built = build_exam_package(pages, ans_pages, subject="math", exam_code="102")
        self.assertEqual(built["package"]["exam"]["subject"], "math")
        self.assertEqual(built["package"]["exam"]["category"], "calculus")
        self.assertIn("Toán", built["package"]["exam"]["title"])
        self.assertIn("điểm A.", built["package"]["questions"][0]["stem"])
        self.assertEqual(built["package"]["questions"][0]["answer"], "C")
        self.assertEqual(built["summary"]["subject"], "math")
        self.assertEqual(built["package"]["exam"]["content_format"], "rich_v1")
        self.assertEqual(built["package"]["schema_version"], "0.2.0")

    def test_math_ocr_normalization_and_resilient_options_recover_garbled_markers(self):
        garbled = (
            "Mã đề: 102\n"
            "Câu 4: Cho hàm số y = f(x) có đạo hàm f'(x) = 2—x,Vx € R. "
            "Hàm số đã cho đồng biến trên khoảng nào dưới đây? cel | "
            "A. (0;5). (Đào +00), C. (—œ; 2). D. (—00; + 00).\n"
            "_ 5 x-2 y-S Z+1 __ X x\n"
        )
        cleaned = normalize_math_ocr_text(garbled, "math")
        self.assertIn(r"\(\forall x \in \mathbb{R}\)", cleaned)
        self.assertIn(r"\((-\infty; 2)\)", cleaned)
        self.assertIn(r"\((-\infty; +\infty)\)", cleaned)
        self.assertNotIn("cel |", cleaned)

        built = build_exam_package([{"page": 1, "text": garbled}], [{"page": 1, "text": "4: C"}], subject="math", exam_code="102")
        q4 = built["package"]["questions"][0]
        self.assertIn(r"\(\forall x \in \mathbb{R}\)", q4["stem"])
        self.assertIn("2 - x", q4["stem"])
        opts = {o["id"]: o["text"] for o in q4["options"]}
        self.assertEqual(opts["A"], "(0;5).")
        self.assertIn(r"\((-\infty; 2)\)", opts["C"])
        self.assertIn(r"\((-\infty; +\infty)\)", opts["D"])
        self.assertNotIn("_ 5 x-2", opts["D"])
        self.assertTrue(opts["B"].startswith("[Kiểm tra phương án B"))

    def test_never_attaches_raw_exam_page_photo_crop_for_figures_or_garbled_options(self):
        from PIL import Image, ImageDraw
        page_img = Image.new("RGB", (800, 1000), (255, 255, 255))
        draw = ImageDraw.Draw(page_img)
        draw.rectangle((80, 120, 700, 360), outline=(20, 70, 180), width=4)
        pages = [{
            "page": 1,
            "text": (
                "Mã đề: 102\n"
                "Câu 1: Cho hàm số y = f(x) có đồ thị như hình vẽ bên. Giá trị cực đại là?\n"
                "A. 1 B. 2 C. 3 D. 4\n"
                "Câu 2: Trên khoảng (-oo; +oo), đạo hàm của y = 4^x là garbled\n"
                "B. 2 C. 3\n"
            ),
            "image": page_img,
            "lines": [
                {"text": "Câu 1: Cho hàm số y = f(x) có đồ thị như hình vẽ bên.", "top": 60, "bottom": 90, "left": 40, "right": 740},
                {"text": "Câu 2: Trên khoảng (-oo; +oo)", "top": 460, "bottom": 490, "left": 40, "right": 400},
            ],
        }]
        built = build_exam_package(pages, [{"page": 1, "text": "1: B\n2: D"}], subject="math", exam_code="102")
        self.assertEqual(built["package"]["schema_version"], "0.2.0")
        self.assertEqual(built["summary"]["figures_count"], 0)
        self.assertNotIn("assets", built["package"])
        self.assertNotIn("asset_ids", built["package"]["questions"][0])
        self.assertNotIn("asset_ids", built["package"]["questions"][1])
        self.assertEqual(built["summary"]["questions_needing_figures"], [1])
        page_img.close()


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
        with patch("app.admin.analyze_tasks.analyze_from_url", return_value=fake_result):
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

    def test_supported_urls_exposes_multi_subject_metadata_and_chunked_math_bundled_xlsx_upload(self):
        import io
        import time
        import zipfile

        urls_res = self.client.get("/api/admin/crawl/supported-urls")
        self.assertEqual(urls_res.status_code, 200)
        items = urls_res.json()
        subjects_present = {s for item in items for s in (item.get("subjects") or [])}
        self.assertTrue({"english", "math", "physics", "chemistry", "biology", "history", "geography"}.issubset(subjects_present))
        self.assertIn("toanmath-long-an-2025", {item["id"] for item in items})

        # Upload a bundled Math PDF + XLSX answer key via chunked session with subject="math".
        exam_pdf = make_pdf_bytes([
            "Exam code: 305",
            "Question 1. Given point A. Find 2 + 2.",
            "A. 3 B. 4 C. 5 D. 6",
        ])
        xlsx_buf = io.BytesIO()
        with zipfile.ZipFile(xlsx_buf, "w") as zf:
            zf.writestr(
                "xl/worksheets/sheet1.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
                '<row r="1"><c r="A1" t="inlineStr"><is><t>Câu</t></is></c><c r="B1" t="inlineStr"><is><t>Mã đề 305</t></is></c></row>'
                '<row r="2"><c r="A2" t="inlineStr"><is><t>1</t></is></c><c r="B2" t="inlineStr"><is><t>B</t></is></c></row>'
                "</sheetData></worksheet>",
            )
        xlsx_bytes = xlsx_buf.getvalue()

        sess = self.client.post("/api/admin/crawl/analyze-sessions", json={}, headers=self.headers)
        self.assertEqual(sess.status_code, 201)
        sid = sess.json()["session_id"]
        self.assertEqual(
            self.client.post(
                f"/api/admin/crawl/analyze-sessions/{sid}/chunks",
                json={"role": "exam", "file_index": 0, "chunk_index": 0, "data": base64.b64encode(exam_pdf).decode()},
                headers=self.headers,
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                f"/api/admin/crawl/analyze-sessions/{sid}/chunks",
                json={"role": "answer", "file_index": 0, "chunk_index": 0, "data": base64.b64encode(xlsx_bytes).decode()},
                headers=self.headers,
            ).status_code,
            200,
        )
        started = self.client.post(
            f"/api/admin/crawl/analyze-sessions/{sid}/start",
            json={"title": "Đề Toán 305", "subject": "math", "exam_code": "305"},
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
        self.assertEqual(state["status"], "done", state)
        pkg = state["result"]["package"]
        self.assertEqual(pkg["exam"]["subject"], "math")
        self.assertEqual(pkg["exam"]["category"], "calculus")
        self.assertEqual(pkg["questions"][0]["answer"], "B")
        self.assertIn("point A.", pkg["questions"][0]["stem"])

        pub = self.client.post(
            "/api/admin/crawl/publish",
            json={"text": json.dumps(pkg), "confirmed_review": True},
            headers=self.headers,
        )
        self.assertEqual(pub.status_code, 201)
        math_exams = self.client.get("/api/exams", params={"subject": "math"}).json()
        self.assertTrue(any(e["id"] == pkg["exam"]["id"] and e["subject"] == "math" for e in math_exams))

    def test_admin_crawl_asset_upload_and_publish_with_figure_without_inline_base64(self):
        import io
        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (120, 80), (29, 78, 216)).save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        up = self.client.post(
            "/api/admin/crawl/assets",
            json={"id": "fig_q1", "kind": "graph", "mime": "image/png", "data_base64": b64, "alt": "Đồ thị câu 1"},
            headers=self.headers,
        )
        self.assertEqual(up.status_code, 201)
        meta = up.json()
        self.assertTrue(meta["url"].startswith("/api/assets/"))
        self.assertNotIn("data_base64", meta)

        # Served directly from ExamAsset table
        asset_res = self.client.get(meta["url"])
        self.assertEqual(asset_res.status_code, 200)
        self.assertEqual(asset_res.headers["content-type"], "image/png")

        # Publish lightweight package referencing pre-stored sha256 asset (no data_base64 in body)
        pkg = {
            "schema_version": "0.2.0",
            "exam": {
                "id": "math-fig-test-101",
                "version": 1,
                "title": "Đề Toán có đồ thị",
                "subject": "math",
                "category": "calculus",
                "content_format": "rich_v1",
                "exam_code": "101",
                "duration_seconds": 5400,
                "scoring_policy": "single-choice-equal-10-v1",
            },
            "source": {
                "id": "admin-crawl",
                "kind": "permission_granted",
                "reference": "https://testtap.io.vn/admin/crawl",
                "rights_status": "pending",
                "rights_evidence": "ok",
                "original_sha256": "c" * 64,
            },
            "passages": [],
            "assets": [meta],
            "questions": [{
                "id": "q1",
                "type": "single_choice",
                "stem": r"Cho đồ thị như hình vẽ, với \(\forall x \in \mathbb{R}\):",
                "passage_id": None,
                "asset_ids": ["fig_q1"],
                "source_pages": [1],
                "answer_pages": [1],
                "options": [
                    {"id": "A", "text": r"\((-\infty; 2)\)"},
                    {"id": "B", "text": r"\((2; +\infty)\)"},
                    {"id": "C", "text": r"\((0; 5)\)"},
                    {"id": "D", "text": r"\((-\infty; +\infty)\)"},
                ],
                "answer": "A",
                "explanation": {"status": "approved", "why_correct": "Đáp án chính thức: A.", "alternatives": {}, "evidence": "Trang 1"},
            }],
            "review": {"status": "needs_review", "reviewer": None, "reviewed_content_sha256": None, "notes": "ok"},
        }
        pub = self.client.post(
            "/api/admin/crawl/publish",
            json={"text": json.dumps(pkg), "confirmed_review": True},
            headers=self.headers,
        )
        self.assertEqual(pub.status_code, 201)
        listed = self.client.get("/api/exams", params={"subject": "math"}).json()
        found = next(e for e in listed if e["id"] == "math-fig-test-101")
        self.assertTrue(found["hasFigures"])
        self.assertEqual(found["contentFormat"], "rich_v1")

    def test_capabilities_endpoint_requires_admin_and_never_leaks_api_key(self):
        unauth = TestClient(self.app)
        self.addCleanup(unauth.close)
        self.assertEqual(unauth.get("/api/admin/crawl/capabilities").status_code, 401)

        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False):
            res_off = self.client.get("/api/admin/crawl/capabilities")
            self.assertEqual(res_off.status_code, 200)
            body_off = res_off.json()
            self.assertFalse(body_off["vision_ai_enabled"])
            self.assertTrue(body_off["docx_supported"])
            self.assertTrue(body_off["xlsx_supported"])

        secret = "synthetic-do-not-leak-gemini-key-999"
        with patch.dict(os.environ, {"GEMINI_API_KEY": secret, "GEMINI_OCR_MODEL": "gemini-2.5-flash"}, clear=False):
            res_on = self.client.get("/api/admin/crawl/capabilities")
            self.assertEqual(res_on.status_code, 200)
            self.assertNotIn(secret, res_on.text)
            body_on = res_on.json()
            self.assertTrue(body_on["vision_ai_enabled"])
            self.assertEqual(body_on["vision_model"], "gemini-2.5-flash")

    def test_chunked_docx_upload_materializes_embedded_figure_and_publishes_with_real_question_numbers(self):
        import time
        from worker.tests.test_layered_import import make_synthetic_docx

        docx_exam = make_synthetic_docx(include_image=True)
        docx_ans = make_synthetic_docx(answers_only=True)

        sess = self.client.post("/api/admin/crawl/analyze-sessions", json={}, headers=self.headers)
        self.assertEqual(sess.status_code, 201)
        sid = sess.json()["session_id"]
        self.assertEqual(
            self.client.post(
                f"/api/admin/crawl/analyze-sessions/{sid}/chunks",
                json={"role": "exam", "file_index": 0, "chunk_index": 0, "data": base64.b64encode(docx_exam).decode()},
                headers=self.headers,
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                f"/api/admin/crawl/analyze-sessions/{sid}/chunks",
                json={"role": "answer", "file_index": 0, "chunk_index": 0, "data": base64.b64encode(docx_ans).decode()},
                headers=self.headers,
            ).status_code,
            200,
        )
        started = self.client.post(
            f"/api/admin/crawl/analyze-sessions/{sid}/start",
            json={"title": "Đề Toán DOCX 102", "subject": "math", "exam_code": "102"},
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
        self.assertEqual(state["status"], "done", state)
        preview = state["result"]
        self.assertEqual(preview["summary"]["extractor"], "docx_direct")
        self.assertEqual(preview["summary"]["vision_api_calls"], 0)
        self.assertEqual(preview["summary"]["missing_numbers"], list(range(1, 11)))
        pkg = preview["package"]
        self.assertEqual([q["id"] for q in pkg["questions"]], ["q11", "q12"])
        self.assertEqual([q["answer"] for q in pkg["questions"]], ["B", "C"])
        # Embedded DOCX figure must be materialized to /api/assets/{sha256} (no inline base64).
        self.assertEqual(len(pkg.get("assets") or []), 1)
        self.assertTrue(pkg["assets"][0]["url"].startswith("/api/assets/"))
        self.assertNotIn("data_base64", pkg["assets"][0])

        pub = self.client.post(
            "/api/admin/crawl/publish",
            json={"text": json.dumps(pkg), "confirmed_review": True},
            headers=self.headers,
        )
        self.assertEqual(pub.status_code, 201)
        math_exams = self.client.get("/api/exams", params={"subject": "math"}).json()
        found = next(e for e in math_exams if e["id"] == pkg["exam"]["id"])
        self.assertTrue(found["hasFigures"])
        self.assertEqual(found["contentFormat"], "rich_v1")

    def test_gemini_reconstructed_svg_figure_materializes_and_publishes_cleanly(self):
        import io
        import time
        from PIL import Image
        from worker.tests.test_layered_import import SAMPLE_GRAPH_SVG, make_synthetic_xlsx

        img_buf = io.BytesIO()
        Image.new("RGB", (600, 800), (255, 255, 255)).save(img_buf, format="PNG")
        png_bytes = img_buf.getvalue()

        fake_structured = {
            "exam_code": "102",
            "passages": [],
            "questions": [
                {
                    "number": 11,
                    "page": 1,
                    "stem": r"Cho hàm số \(y = f(x)\) có đồ thị như hình vẽ bên. Giá trị cực đại là?",
                    "options": [
                        {"id": "A", "text": "1"},
                        {"id": "B", "text": "2"},
                        {"id": "C", "text": "3"},
                        {"id": "D", "text": "4"},
                    ],
                    "has_figure": True,
                    "figure_kind": "graph",
                    "figure_svg": SAMPLE_GRAPH_SVG,
                    "figure_width": 360,
                    "figure_height": 220,
                },
                {
                    "number": 16,
                    "page": 1,
                    "stem": r"Trên khoảng \((-\infty; +\infty)\), đạo hàm của hàm số \(y = 4^x\) là",
                    "options": [
                        {"id": "A", "text": r"\(y' = \frac{4^{x+1}}{x+1}\)"},
                        {"id": "B", "text": r"\(y' = \frac{4^x}{\ln 4}\)"},
                        {"id": "C", "text": r"\(y' = x4^{x-1}\)"},
                        {"id": "D", "text": r"\(y' = 4^x \ln 4\)"},
                    ],
                    "has_figure": False,
                    "figure_kind": "figure",
                    "figure_svg": None,
                    "figure_width": None,
                    "figure_height": None,
                },
            ],
            "model": "gemini-2.5-flash",
            "api_calls": 1,
        }

        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-vision-key"}):
            with patch("worker.exam_builder.extract_exam_with_gemini", return_value=fake_structured):
                sess = self.client.post("/api/admin/crawl/analyze-sessions", json={}, headers=self.headers)
                self.assertEqual(sess.status_code, 201)
                sid = sess.json()["session_id"]
                self.assertEqual(
                    self.client.post(
                        f"/api/admin/crawl/analyze-sessions/{sid}/chunks",
                        json={"role": "exam", "file_index": 0, "chunk_index": 0, "data": base64.b64encode(png_bytes).decode()},
                        headers=self.headers,
                    ).status_code,
                    200,
                )
                self.assertEqual(
                    self.client.post(
                        f"/api/admin/crawl/analyze-sessions/{sid}/chunks",
                        json={"role": "answer", "file_index": 0, "chunk_index": 0, "data": base64.b64encode(make_synthetic_xlsx()).decode()},
                        headers=self.headers,
                    ).status_code,
                    200,
                )
                started = self.client.post(
                    f"/api/admin/crawl/analyze-sessions/{sid}/start",
                    json={"title": "Đề Toán Vision SVG 102", "subject": "math", "exam_code": "102"},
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

        self.assertEqual(state["status"], "done", state)
        preview = state["result"]
        self.assertEqual(preview["summary"]["extractor"], "gemini_vision")
        self.assertEqual(preview["summary"]["figures_count"], 1)
        pkg = preview["package"]
        self.assertEqual(len(pkg.get("assets") or []), 1)
        svg_asset = pkg["assets"][0]
        self.assertEqual(svg_asset["mime"], "image/svg+xml")
        self.assertTrue(svg_asset["url"].startswith("/api/assets/"))
        self.assertNotIn("svg", svg_asset)
        self.assertNotIn("data_base64", svg_asset)
        self.assertEqual(pkg["questions"][0]["asset_ids"], ["fig_q11"])
        self.assertNotIn("asset_ids", pkg["questions"][1])

        served = self.client.get(svg_asset["url"])
        self.assertEqual(served.status_code, 200)
        self.assertEqual(served.headers["content-type"], "image/svg+xml")
        self.assertIn("sandbox", served.headers.get("content-security-policy", ""))
        self.assertIn(b"<path", served.content)

        pub = self.client.post(
            "/api/admin/crawl/publish",
            json={"text": json.dumps(pkg), "confirmed_review": True},
            headers=self.headers,
        )
        self.assertEqual(pub.status_code, 201)

    def test_admin_crawl_workspace_presentation_layout_math_and_ocr_warnings(self):
        res = self.client.get("/api/admin/crawl/workspace")
        self.assertEqual(res.status_code, 200)
        html = res.text
        self.assertIn(".preview-stem{display:block;", html)
        self.assertIn(".preview-opts{display:grid;gap:10px;grid-template-columns:1fr;", html)
        self.assertIn("__testtapRenderKatex", html)
        self.assertIn("data:image/svg+xml;charset=utf-8,", html)
        self.assertIn("preview-ocr-warn", html)
        self.assertIn('id="figure-dialog"', html)
        self.assertIn('id="preview-extractor-banner"', html)
        self.assertIn('id="tab-draft"', html)
        self.assertIn('id="quick-draft-panel"', html)
        self.assertIn('id="quick-draft-file"', html)
        self.assertIn('id="quick-draft-submit"', html)

    def test_capabilities_reports_waterfall_and_local_layout_ocr_and_import_draft_endpoint(self):
        from worker.tests.test_layered_import import SAMPLE_GRAPH_SVG

        with patch.dict(
            os.environ,
            {
                "GEMINI_API_KEY": "synthetic-secret-key",
                "GEMINI_OCR_MODEL": "gemini-2.5-flash",
                "GEMINI_OCR_FALLBACK_MODELS": "gemini-2.5-flash-lite",
            },
            clear=False,
        ):
            cap_res = self.client.get("/api/admin/crawl/capabilities")
            self.assertEqual(cap_res.status_code, 200)
            self.assertNotIn("synthetic-secret-key", cap_res.text)
            caps = cap_res.json()
            self.assertEqual(caps["vision_fallback_models"], ["gemini-2.5-flash", "gemini-2.5-flash-lite"])
            self.assertIn("rich_offline_ocr_enabled", caps)
            self.assertIn("rich_offline_ocr_engine", caps)
            self.assertTrue(caps["local_layout_ocr"]["opencv"])
            self.assertTrue(caps["local_draft_import_supported"])

        # Attempt to upload a self-approved local JSON draft with inline SVG asset -> must reset review & materialize asset.
        forged_draft = {
            "schema_version": "0.2.0",
            "exam": {
                "id": "local-cli-math-101",
                "version": 1,
                "title": "Đề Toán Local CLI 101",
                "subject": "math",
                "category": "calculus",
                "content_format": "rich_v1",
                "exam_code": "101",
                "duration_seconds": 5400,
                "scoring_policy": "single-choice-equal-10-v1",
            },
            "source": {
                "id": "local-cli-import",
                "kind": "permission_granted",
                "reference": "https://testtap.io.vn/admin/crawl",
                "rights_status": "pending",
                "rights_evidence": "Local CLI import",
                "original_sha256": "d" * 64,
            },
            "passages": [],
            "assets": [{
                "id": "fig_q4",
                "kind": "graph",
                "mime": "image/svg+xml",
                "svg": SAMPLE_GRAPH_SVG,
                "width": 360,
                "height": 220,
                "alt": "Đồ thị câu 4",
            }],
            "questions": [{
                "id": "q4",
                "type": "single_choice",
                "stem": r"Cho hàm số \(y = f(x)\) có đồ thị như hình bên. Số nghiệm của \(f(x)=2\) là",
                "passage_id": None,
                "asset_ids": ["fig_q4"],
                "source_pages": [1],
                "answer_pages": [1],
                "options": [
                    {"id": "A", "text": "1"},
                    {"id": "B", "text": "3"},
                    {"id": "C", "text": "2"},
                    {"id": "D", "text": "0"},
                ],
                "answer": "B",
                "explanation": {"status": "approved", "why_correct": "Đáp án chính thức: B.", "alternatives": {}, "evidence": "Trang 1"},
            }],
            "review": {
                "status": "approved",
                "reviewer": "attacker@evil.example",
                "reviewed_content_sha256": "e" * 64,
                "notes": "forged approval",
            },
        }
        imp = self.client.post(
            "/api/admin/crawl/import-draft",
            json={"text": json.dumps(forged_draft)},
            headers=self.headers,
        )
        self.assertEqual(imp.status_code, 200, imp.text)
        body = imp.json()
        self.assertEqual(body["summary"]["extractor"], "local_json_draft")
        self.assertEqual(body["summary"]["question_count"], 1)
        self.assertEqual(body["package"]["review"]["status"], "needs_review")
        self.assertIsNone(body["package"]["review"]["reviewer"])
        self.assertIsNone(body["package"]["review"]["reviewed_content_sha256"])
        self.assertTrue(body["package"]["assets"][0]["url"].startswith("/api/assets/"))
        self.assertNotIn("svg", body["package"]["assets"][0])

        # Invalid JSON draft must be rejected with 422.
        bad = self.client.post(
            "/api/admin/crawl/import-draft",
            json={"text": '{"exam": {}}'},
            headers=self.headers,
        )
        self.assertEqual(bad.status_code, 422)

    def test_one_click_offline_mode_and_portable_json_export_roundtrip(self):
        import io
        import time
        from PIL import Image
        from worker.tests.test_layered_import import SAMPLE_GRAPH_SVG

        # UI includes all 1-click buttons.
        ws = self.client.get("/api/admin/crawl/workspace")
        self.assertEqual(ws.status_code, 200)
        for btn_id in ("quick-img-local-submit", "quick-download-json-btn", "quick-export-exam-select", "quick-export-exam-btn"):
            self.assertIn(f'id="{btn_id}"', ws.text)

        # Endpoints require admin auth.
        unauth = TestClient(self.app)
        self.addCleanup(unauth.close)
        self.assertEqual(unauth.get("/api/admin/crawl/published-exams").status_code, 401)
        self.assertEqual(unauth.get("/api/admin/crawl/published-exams/x/export").status_code, 401)
        self.assertEqual(unauth.post("/api/admin/crawl/export-package", json={"text": "{}"}).status_code, 401)

        # 1. offline_mode=True skips Gemini Vision even when GEMINI_API_KEY is configured.
        buf = io.BytesIO()
        Image.new("RGB", (400, 300), (255, 255, 255)).save(buf, format="PNG")
        png_bytes = buf.getvalue()
        fake_local_pages = [{
            "page": 1,
            "text": "Mã đề: 202\nCâu 1: Giá trị của 2 + 3 là\nA. 4 B. 5 C. 6 D. 7",
            "used_ocr": True,
        }]
        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-key"}):
            with patch("worker.exam_builder.extract_exam_with_gemini", side_effect=AssertionError("offline_mode must not call Gemini")):
                with patch("worker.exam_builder._extract_pages_from_bytes", return_value=fake_local_pages):
                    sess = self.client.post("/api/admin/crawl/analyze-sessions", json={}, headers=self.headers)
                    sid = sess.json()["session_id"]
                    self.client.post(
                        f"/api/admin/crawl/analyze-sessions/{sid}/chunks",
                        json={"role": "exam", "file_index": 0, "chunk_index": 0, "data": base64.b64encode(png_bytes).decode()},
                        headers=self.headers,
                    )
                    started = self.client.post(
                        f"/api/admin/crawl/analyze-sessions/{sid}/start",
                        json={"title": "Đề Offline 202", "subject": "math", "exam_code": "202", "offline_mode": True},
                        headers=self.headers,
                    )
                    self.assertEqual(started.status_code, 202)
                    task_id = started.json()["task_id"]
                    state = None
                    for _ in range(60):
                        state = self.client.get(f"/api/admin/crawl/analyze-tasks/{task_id}").json()
                        if state["status"] in {"done", "failed"}:
                            break
                        time.sleep(0.05)
        self.assertEqual(state["status"], "done", state)
        self.assertEqual(state["result"]["summary"]["extractor"], "tesseract_ocr")
        self.assertEqual(state["result"]["summary"]["vision_api_calls"], 0)
        self.assertIn("Layout OCR cục bộ", state["result"]["summary"]["fallback_reason"])

        # 2. Import draft with inline SVG -> materialize -> export-package inlines SVG -> publish -> published-exams export roundtrips!
        draft = {
            "schema_version": "0.2.0",
            "exam": {
                "id": "portable-sync-math-202",
                "version": 1,
                "title": "Đề Toán Đồng Bộ 202",
                "subject": "math",
                "category": "calculus",
                "content_format": "rich_v1",
                "exam_code": "202",
                "duration_seconds": 5400,
                "scoring_policy": "single-choice-equal-10-v1",
            },
            "source": {
                "id": "local-cli-import",
                "kind": "permission_granted",
                "reference": "https://testtap.io.vn/admin/crawl",
                "rights_status": "pending",
                "rights_evidence": "ok",
                "original_sha256": "f" * 64,
            },
            "passages": [],
            "assets": [{
                "id": "fig_q1",
                "kind": "graph",
                "mime": "image/svg+xml",
                "svg": SAMPLE_GRAPH_SVG,
                "width": 360,
                "height": 220,
                "alt": "Đồ thị câu 1",
            }],
            "questions": [{
                "id": "q1",
                "type": "single_choice",
                "stem": r"Cho đồ thị \(y=f(x)\) như hình bên.",
                "passage_id": None,
                "asset_ids": ["fig_q1"],
                "source_pages": [1],
                "answer_pages": [1],
                "options": [
                    {"id": "A", "text": "1"},
                    {"id": "B", "text": "2"},
                    {"id": "C", "text": "3"},
                    {"id": "D", "text": "4"},
                ],
                "answer": "B",
                "explanation": {"status": "approved", "why_correct": "Đáp án chính thức: B.", "alternatives": {}, "evidence": "Trang 1"},
            }],
            "review": {"status": "needs_review", "reviewer": None, "reviewed_content_sha256": None, "notes": "ok"},
        }
        imp = self.client.post("/api/admin/crawl/import-draft", json={"text": json.dumps(draft)}, headers=self.headers)
        self.assertEqual(imp.status_code, 200)
        materialized_pkg = imp.json()["package"]
        self.assertNotIn("svg", materialized_pkg["assets"][0])
        self.assertIn("sha256", materialized_pkg["assets"][0])

        exp_preview = self.client.post("/api/admin/crawl/export-package", json={"text": json.dumps(materialized_pkg)}, headers=self.headers)
        self.assertEqual(exp_preview.status_code, 200, exp_preview.text)
        self.assertEqual(exp_preview.json()["filename"], "portable-sync-math-202.json")
        self.assertIn("<svg", exp_preview.json()["package"]["assets"][0]["svg"])
        self.assertNotIn("url", exp_preview.json()["package"]["assets"][0])

        pub = self.client.post("/api/admin/crawl/publish", json={"text": json.dumps(materialized_pkg), "confirmed_review": True}, headers=self.headers)
        self.assertEqual(pub.status_code, 201)

        listed = self.client.get("/api/admin/crawl/published-exams")
        self.assertEqual(listed.status_code, 200)
        self.assertTrue(any(item["id"] == "portable-sync-math-202" for item in listed.json()))

        exp_pub = self.client.get("/api/admin/crawl/published-exams/portable-sync-math-202/export")
        self.assertEqual(exp_pub.status_code, 200)
        exported_pkg = exp_pub.json()["package"]
        self.assertEqual(exported_pkg["review"]["status"], "needs_review")
        self.assertIsNone(exported_pkg["review"]["reviewer"])
        self.assertIn("<svg", exported_pkg["assets"][0]["svg"])

        # Re-importing the exported portable package succeeds cleanly.
        reimp = self.client.post("/api/admin/crawl/import-draft", json={"text": json.dumps(exported_pkg)}, headers=self.headers)
        self.assertEqual(reimp.status_code, 200)
        self.assertEqual(reimp.json()["summary"]["question_count"], 1)


if __name__ == "__main__":
    unittest.main()
