import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import httpx

from worker.__main__ import ingest
from worker.crawler import Crawler
from worker.parser import parse, split_bundled_pages
from worker.tests.test_import import pdf
from worker.xlsx_answers import parse_xlsx_answers


def build_xlsx(path: Path, rows: list[list[str]]):
    """Create a minimal valid XLSX workbook using stdlib zipfile only."""
    shared = []
    shared_index = {}

    def intern(text: str) -> int:
        if text not in shared_index:
            shared_index[text] = len(shared)
            shared.append(text)
        return shared_index[text]

    sheet_rows = []
    for r_idx, row in enumerate(rows, 1):
        cells = []
        for c_idx, val in enumerate(row):
            col = chr(ord("A") + c_idx)
            s_id = intern(str(val))
            cells.append(f'<c r="{col}{r_idx}" t="s"><v>{s_id}</v></c>')
        sheet_rows.append(f'<row r="{r_idx}">{"".join(cells)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(sheet_rows)}</sheetData></worksheet>'
    )
    shared_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        + "".join(f"<si><t>{s}</t></si>" for s in shared)
        + "</sst>"
    )
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/sharedStrings.xml", shared_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)


class MultiSubjectParserTests(unittest.TestCase):
    def test_geometry_and_chemistry_letters_in_stem_do_not_split_choices(self):
        pages = [{
            "page": 1,
            "text": (
                "Mã đề: 201\n"
                "Câu 1. Cho điểm A. Tính khoảng cách từ điểm A. đến mặt phẳng (P) biết giá trị đúng là:\n"
                "A. 1   B. 2   C. 3   D. 4\n"
                "Câu 2. Cho chất A. phản ứng với HCl và dòng điện 2 A. tạo ra khí H2.\n"
                "A. Fe\nB. Cu\nC. Ag\nD. Au"
            ),
        }]
        answer_pages = [{
            "page": 1,
            "text": "Mã đề: 201\nCâu | 201 | 202\n1 | B | C\n2 | A | D",
        }]
        questions, issues = parse(pages, answer_pages, "201", 2, subject="math")
        self.assertEqual(len(questions), 2)
        self.assertIn("điểm A.", questions[0]["stem"])
        self.assertEqual([o["id"] for o in questions[0]["options"]], ["A", "B", "C", "D"])
        self.assertEqual(questions[0]["answer"], "B")
        self.assertIn("chất A.", questions[1]["stem"])
        self.assertEqual(questions[1]["answer"], "A")
        self.assertTrue(any("subject_math" in issue for issue in issues))
        self.assertNotIn("q1: invalid_options_or_unsupported_type", issues)
        self.assertNotIn("q2: invalid_options_or_unsupported_type", issues)

    def test_trailing_anchored_option_still_fails_closed(self):
        pages = [{
            "page": 1,
            "text": (
                "Mã đề: 205\n"
                "Câu 1. Chọn đáp án đúng:\n"
                "A. 1\nB. 2\nC. 3\nD. 4\nA. Thừa phương án\n"
            ),
        }]
        _, issues = parse(pages, [{"page": 1, "text": "Mã đề: 205\n1: A"}], "205", 1, subject="math")
        self.assertIn("q1: invalid_options_or_unsupported_type", issues)

    def test_xlsx_preserves_blank_separator_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "blank-rows.xlsx"
            build_xlsx(path, [
                ["Câu", "Mã đề 501"],
                [],
                ["1", "C"],
                [],
                ["2", "D"],
            ])
            parsed, issues = parse_xlsx_answers(path, "501")
            self.assertEqual(issues, [])
            self.assertEqual(parsed, {1: ("C", 1), 2: ("D", 1)})

    def test_broken_math_font_is_flagged_for_ocr(self):
        pages = [{
            "page": 1,
            "text": "Mã đề: 101\nCâu 1. Tính tích phân \uf0f2 x dx\nA. 1 B. 2 C. 3 D. 4",
            "has_broken_math_font": True,
        }]
        _, issues = parse(pages, [{"page": 1, "text": "Mã đề: 101\n1A"}], "101", 1, subject="math")
        self.assertIn("exam: page_1_broken_math_font_needs_ocr", issues)

    def test_bundled_pdf_ingest_extracts_exam_and_answer_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf(root / "bundled-math.pdf", [
                "Exam code: 301",
                "Question 1. Given point A. Find 2 + 2.",
                "A. 3 B. 4 C. 5 D. 6",
                "ANSWER KEY",
                "Exam code: 301",
                "1: B",
            ])
            config = {
                "id": "self-authored-math",
                "category": "school_trial",
                "allowed_hosts": ["math.example.edu.vn"],
                "download_allowed": True,
                "rights_evidence": "Self-authored bundled test",
                "ingest_mode": "pdf_bundled",
                "expected_count": 1,
                "exam": {
                    "id": "math-bundled-301",
                    "version": 1,
                    "title": "Math Bundled 301",
                    "subject": "math",
                    "exam_code": "301",
                    "duration_seconds": 5400,
                    "scoring_policy": "single-choice-equal-10-v1",
                },
                "exam_pdf": {
                    "url": "https://math.example.edu.vn/bundled.pdf",
                    "path": str(root / "bundled-math.pdf"),
                },
            }
            result = ingest(config, root / "data", local=True)
            self.assertEqual(result["status"], "needs_review")
            self.assertEqual(result["answered_count"], 1)
            draft = json.loads(Path(result["output"]).read_text(encoding="utf-8"))
            self.assertEqual(draft["ingest_mode"], "pdf_bundled")
            self.assertEqual(draft["candidate"]["questions"][0]["answer"], "B")

    def test_pdf_plus_xlsx_multi_code_ingest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf(root / "chem.pdf", [
                "Exam code: 402",
                "Question 1. Which metal reacts with HCl?",
                "A. Cu B. Fe C. Ag D. Au",
                "Question 2. Atomic mass of O is?",
                "A. 12 B. 14 C. 16 D. 23",
            ])
            build_xlsx(root / "answers.xlsx", [
                ["Câu", "Mã đề 401", "Mã đề 402", "Mã đề 403"],
                ["1", "A", "B", "C"],
                ["2", "D", "C", "A"],
            ])
            parsed, issues = parse_xlsx_answers(root / "answers.xlsx", "402")
            self.assertEqual(issues, [])
            self.assertEqual(parsed[1][0], "B")
            self.assertEqual(parsed[2][0], "C")

            config = {
                "id": "self-authored-chem",
                "category": "provincial_trial",
                "allowed_hosts": ["chem.example.edu.vn"],
                "download_allowed": True,
                "rights_evidence": "Self-authored xlsx test",
                "ingest_mode": "pdf_plus_xlsx",
                "expected_count": 2,
                "exam": {
                    "id": "chem-xlsx-402",
                    "version": 1,
                    "title": "Chemistry XLSX 402",
                    "subject": "chemistry",
                    "exam_code": "402",
                    "duration_seconds": 3000,
                    "scoring_policy": "single-choice-equal-10-v1",
                },
                "exam_pdf": {"url": "https://chem.example.edu.vn/chem.pdf", "path": str(root / "chem.pdf")},
                "answer_xlsx": {"url": "https://chem.example.edu.vn/answers.xlsx", "path": str(root / "answers.xlsx")},
            }
            result = ingest(config, root / "data", local=True)
            self.assertEqual(result["status"], "needs_review")
            self.assertEqual(result["answered_count"], 2)
            draft = json.loads(Path(result["output"]).read_text(encoding="utf-8"))
            self.assertEqual([q["answer"] for q in draft["candidate"]["questions"]], ["B", "C"])


class MultiSubjectDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.address = patch("worker.crawler.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("8.8.8.8", 443))])
        self.address.start()
        self.sleep = patch("worker.crawler.time.sleep")
        self.sleep.start()

    def tearDown(self):
        self.address.stop()
        self.sleep.stop()

    def test_smart_discovery_infers_subjects_filters_excluded_and_supports_xlsx(self):
        crawler = Crawler(["school.example.edu.vn"], download_hosts=["files.example.edu.vn"])
        self.addCleanup(crawler.close)
        html = (
            "<html><head><title>Khao sat khoi 12</title></head><body>"
            '<a href="https://files.example.edu.vn/de-thi-thu-toan-12-co-dap-an.pdf">De thi thu Toan 12 co dap an</a>'
            '<a href="https://files.example.edu.vn/dap-an-vat-ly-12.xlsx">Dap an Vat ly 12</a>'
            '<a href="https://files.example.edu.vn/de-hoa-hoc-khoi-11.pdf">De Hoa hoc khoi 11</a>'
            '<a href="https://evil.invalid/toan.pdf">External</a>'
            "</body></html>"
        )
        with patch.object(crawler, "fetch", return_value=(html.encode("utf-8"), "text/html")):
            result = crawler.discover_documents(
                ["https://school.example.edu.vn/khao-sat"],
                1,
                single_page=True,
                allowed_extensions=(".pdf", ".xlsx"),
                exclude_patterns=("khoi[-_\\s]?11",),
            )
        urls = [doc["url"] for doc in result["documents"]]
        self.assertEqual(urls, [
            "https://files.example.edu.vn/dap-an-vat-ly-12.xlsx",
            "https://files.example.edu.vn/de-thi-thu-toan-12-co-dap-an.pdf",
        ])
        by_url = {doc["url"]: doc for doc in result["documents"]}
        self.assertEqual(by_url["https://files.example.edu.vn/de-thi-thu-toan-12-co-dap-an.pdf"]["inferred_subject"], "math")
        self.assertEqual(by_url["https://files.example.edu.vn/de-thi-thu-toan-12-co-dap-an.pdf"]["inferred_role"], "bundled")
        self.assertEqual(by_url["https://files.example.edu.vn/dap-an-vat-ly-12.xlsx"]["inferred_subject"], "physics")
        self.assertEqual(by_url["https://files.example.edu.vn/dap-an-vat-ly-12.xlsx"]["inferred_role"], "answer")

        with patch.object(crawler, "fetch", return_value=(html.encode("utf-8"), "text/html")):
            math_only = crawler.discover_documents(
                ["https://school.example.edu.vn/khao-sat"],
                1,
                single_page=True,
                allowed_extensions=(".pdf", ".xlsx"),
                subject_filter="math",
            )
        self.assertEqual(len(math_only["documents"]), 1)
        self.assertEqual(math_only["documents"][0]["inferred_subject"], "math")

    def test_allowlist_redirects_allow_approved_download_host_and_block_external(self):
        crawler = Crawler(
            ["school.example.edu.vn"],
            download_hosts=["cdn.example.edu.vn"],
            allow_allowlist_redirects=True,
        )
        self.addCleanup(crawler.close)

        def handle(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(404)
            if request.url.host == "school.example.edu.vn" and request.url.path == "/dl-ok":
                return httpx.Response(302, headers={"Location": "https://cdn.example.edu.vn/paper.pdf"})
            if request.url.host == "cdn.example.edu.vn" and request.url.path == "/paper.pdf":
                return httpx.Response(200, headers={"content-type": "application/pdf"}, content=b"%PDF-ok")
            if request.url.path == "/dl-evil":
                return httpx.Response(302, headers={"Location": "https://evil.invalid/paper.pdf"})
            return httpx.Response(404)

        crawler.client.close()
        crawler.client = httpx.Client(transport=httpx.MockTransport(handle))
        body, _ = crawler.fetch("https://school.example.edu.vn/dl-ok")
        self.assertEqual(body, b"%PDF-ok")
        with self.assertRaises(ValueError):
            crawler.fetch("https://school.example.edu.vn/dl-evil")


if __name__ == "__main__":
    unittest.main()
