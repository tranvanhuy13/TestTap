"""Unit tests for layered exam import: DOCX OMML/media parser, hardened Gemini Vision + SVG reconstruction, 429 fallback, and no-raw-crop policy."""

from __future__ import annotations

import base64
import io
import os
import unittest
import zipfile
from unittest.mock import patch

import httpx
from PIL import Image, ImageDraw

from worker.docx_parser import is_docx_bytes, parse_docx_bytes
from worker.exam_builder import analyze_from_uploads, build_exam_package
from worker.gemini_vision import (
    GeminiQuotaError,
    GeminiVisionError,
    _call_gemini_json,
    _parse_json_payload,
    _repair_latex_control_chars,
    clean_reconstructed_svg,
    extract_answers_with_gemini,
    extract_exam_with_gemini,
)

SAMPLE_GRAPH_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 220" width="360" height="220">'
    '<rect x="0" y="0" width="360" height="220" fill="#ffffff"/>'
    '<line x1="30" y1="180" x2="330" y2="180" stroke="#111827" stroke-width="2"/>'
    '<line x1="180" y1="20" x2="180" y2="200" stroke="#111827" stroke-width="2"/>'
    '<path d="M 60 165 Q 140 40 200 110 T 310 45" fill="none" stroke="#0b6b50" stroke-width="3"/>'
    '<text x="322" y="196" font-size="13" fill="#111827">x</text>'
    '<text x="188" y="32" font-size="13" fill="#111827">y</text>'
    "</svg>"
)


def make_synthetic_docx(*, include_image: bool = True, answers_only: bool = False) -> bytes:
    """Create a minimal valid .docx archive with Word OMML equations and an embedded PNG figure."""
    buf = io.BytesIO()
    if answers_only:
        doc_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body>"
            "<w:p><w:r><w:t>Mã đề: 102</w:t></w:r></w:p>"
            "<w:p><w:r><w:t>11. B   12. C</w:t></w:r></w:p>"
            "</w:body></w:document>"
        )
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("word/document.xml", doc_xml)
        return buf.getvalue()

    img_buf = io.BytesIO()
    img = Image.new("RGB", (240, 140), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle((20, 20, 220, 120), outline=(11, 107, 80), width=4)
    draw.line((30, 110, 210, 30), fill=(11, 107, 80), width=3)
    img.save(img_buf, format="PNG")
    img.close()

    drawing_xml = (
        "<w:p><w:r><w:drawing>"
        '<a:blip xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:embed="rId1"/>'
        "</w:drawing></w:r></w:p>"
        if include_image
        else ""
    )

    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
        "<w:body>"
        "<w:p><w:r><w:t>Mã đề: 102</w:t></w:r></w:p>"
        "<w:p>"
        "<w:r><w:t>Câu 11: Tập xác định của hàm số </w:t></w:r>"
        "<m:oMath>"
        "<m:r><m:t>y = </m:t></m:r>"
        "<m:sSup>"
        "<m:e><m:r><m:t>(x - 1)</m:t></m:r></m:e>"
        "<m:sup><m:f><m:num><m:r><m:t>3</m:t></m:r></m:num><m:den><m:r><m:t>2</m:t></m:r></m:den></m:f></m:sup>"
        "</m:sSup>"
        "</m:oMath>"
        "<w:r><w:t> với </w:t></w:r>"
        "<m:oMath><m:r><m:t>∀x ∈ ℝ</m:t></m:r></m:oMath>"
        "<w:r><w:t> có đồ thị như hình vẽ bên là:</w:t></w:r>"
        "</w:p>"
        f"{drawing_xml}"
        "<w:p><w:r><w:t>A. (-∞; +∞)   B. (1; +∞)   C. (-∞; 1)   D. (0; +∞)</w:t></w:r></w:p>"
        "<w:p>"
        "<w:r><w:t>Câu 12: Giá trị của </w:t></w:r>"
        "<m:oMath>"
        "<m:nary><m:naryPr><m:chr m:val=\"∫\"/></m:naryPr>"
        "<m:sub><m:r><m:t>0</m:t></m:r></m:sub>"
        "<m:sup><m:r><m:t>1</m:t></m:r></m:sup>"
        "<m:e><m:rad><m:e><m:r><m:t>x+1</m:t></m:r></m:e></m:rad></m:e>"
        "</m:nary>"
        "</m:oMath>"
        "<w:r><w:t> bằng:</w:t></w:r>"
        "</w:p>"
        "<w:p><w:r><w:t>A. 1   B. 2   C. 3   D. 4</w:t></w:r></w:p>"
        "</w:body></w:document>"
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image1.png"/>'
        "</Relationships>"
    )
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", doc_xml)
        if include_image:
            zf.writestr("word/_rels/document.xml.rels", rels_xml)
            zf.writestr("word/media/image1.png", img_buf.getvalue())
    return buf.getvalue()


def make_synthetic_xlsx() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
            '<row r="1"><c r="A1" t="inlineStr"><is><t>Câu</t></is></c><c r="B1" t="inlineStr"><is><t>Mã đề 102</t></is></c></row>'
            '<row r="2"><c r="A2" t="inlineStr"><is><t>11</t></is></c><c r="B2" t="inlineStr"><is><t>B</t></is></c></row>'
            '<row r="3"><c r="A3" t="inlineStr"><is><t>16</t></is></c><c r="B3" t="inlineStr"><is><t>D</t></is></c></row>'
            "</sheetData></worksheet>",
        )
    return buf.getvalue()


def make_clean_english_pdf() -> bytes:
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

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
    lines = [
        "Exam code: 401",
        "Question 1. Choose the best word for this sentence.",
        "A. Apple B. Banana C. Cherry D. Date",
        "Question 2. Choose the synonym of fast.",
        "A. Slow B. Quick C. Late D. Heavy",
    ]
    stream = DecodedStreamObject()
    stream.set_data(("BT /F1 11 Tf 30 750 Td 14 TL " + "\n".join(f"({line}) Tj T*" for line in lines) + " ET").encode())
    page[NameObject("/Contents")] = writer._add_object(stream)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


class DocxParserTests(unittest.TestCase):
    def test_distinguishes_docx_from_xlsx_zip_archives(self):
        self.assertTrue(is_docx_bytes(make_synthetic_docx()))
        self.assertFalse(is_docx_bytes(make_synthetic_xlsx()))
        self.assertFalse(is_docx_bytes(b"%PDF-1.4"))

    def test_parses_omml_equations_to_latex_and_extracts_embedded_figures(self):
        parsed = parse_docx_bytes(make_synthetic_docx(include_image=True))
        text = parsed["text"]
        self.assertIn(r"\(y = (x - 1)^{\frac{3}{2}}\)", text)
        self.assertIn(r"\(\forall x \in \mathbb{R}\)", text)
        self.assertIn(r"\(\int_{0}^{1} \sqrt{x+1}\)", text)
        self.assertIn(11, parsed["question_images"])
        self.assertNotIn(12, parsed["question_images"])
        img_info = parsed["question_images"][11][0]
        self.assertEqual(img_info["mime"], "image/png")
        self.assertEqual(img_info["width"], 240)
        self.assertEqual(img_info["height"], 140)
        self.assertTrue(base64.b64decode(img_info["data_base64"]).startswith(b"\x89PNG"))


class GeminiVisionTests(unittest.TestCase):
    def test_clean_reconstructed_svg_validates_safe_vectors_and_blocks_scripts_or_leaked_options(self):
        cleaned = clean_reconstructed_svg(SAMPLE_GRAPH_SVG)
        self.assertIsNotNone(cleaned)
        svg_text, w, h = cleaned
        self.assertEqual((w, h), (360, 220))
        self.assertIn("<path", svg_text)

        # Strips disallowed style/script elements while preserving clean shapes
        with_style = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100"><script>alert(1)</script><rect x="5" y="5" width="100" height="50" style="fill:red" fill="#0b6b50"/></svg>'
        cleaned_style = clean_reconstructed_svg(with_style)
        self.assertIsNotNone(cleaned_style)
        self.assertNotIn("script", cleaned_style[0].lower())
        self.assertNotIn("style=", cleaned_style[0].lower())

        # Rejects text-only SVG without drawing primitives
        self.assertIsNone(clean_reconstructed_svg('<svg xmlns="http://www.w3.org/2000/svg"><text x="10" y="20">Hello</text></svg>'))

        # Rejects SVG that accidentally embeds A/B/C answer choices
        leaked_opts_svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200">'
            '<rect x="0" y="0" width="400" height="200" fill="#fff"/>'
            '<text x="10" y="40">A. 55 B. 110 C. 30 D. 11</text></svg>'
        )
        self.assertIsNone(clean_reconstructed_svg(leaked_opts_svg))

    def test_resilient_json_parser_recovers_unescaped_latex_backslashes_and_control_chars(self):
        # Simulate Gemini outputting single backslashes inside JSON strings: \(y' = \frac{4^{x+1}}{x+1}\)
        raw_json = r'{"exam_code":"102","questions":[{"number":16,"stem":"Đạo hàm \(y = 4^x\) với \forall x \in \mathbb{R}","options":{"A":"\(y\' = \frac{4^{x+1}}{x+1}\)"}}]}'
        parsed = _parse_json_payload(raw_json)
        q16 = parsed["questions"][0]
        stem = _repair_latex_control_chars(q16["stem"])
        opt_a = _repair_latex_control_chars(q16["options"]["A"])
        self.assertIn(r"\(y = 4^x\)", stem)
        self.assertIn(r"\forall x \in \mathbb{R}", stem)
        self.assertIn(r"\frac{4^{x+1}}{x+1}", opt_a)

    def test_batched_extraction_uses_two_calls_for_five_pages_and_attaches_clean_svg_only_when_needed(self):
        pages = [Image.new("RGB", (400, 600), (255, 255, 255)) for _ in range(5)]
        self.addCleanup(lambda: [img.close() for img in pages])
        batch_sizes = []

        def fake_caller(prompt, imgs, *, api_key, model):
            batch_sizes.append(len(imgs))
            if len(batch_sizes) == 1:
                return {
                    "exam_code": "102",
                    "passages": [],
                    "questions": [{
                        "number": 11,
                        "page_index": 2,
                        "stem": r"Tập xác định của hàm số \(y = (x - 1)^{\frac{3}{2}}\) có đồ thị như hình vẽ bên là",
                        "options": {
                            "A": r"\((-\infty; +\infty)\)",
                            "B": r"\((1; +\infty)\)",
                            "C": r"\((-\infty; 1)\)",
                            "D": r"\((0; +\infty)\)",
                        },
                        "has_figure": True,
                        "figure_kind": "graph",
                        "figure_svg": SAMPLE_GRAPH_SVG,
                    }],
                }
            return {
                "exam_code": "102",
                "passages": [],
                "questions": [{
                    "number": 16,
                    "page_index": 1,
                    "stem": r"Trên khoảng \((-\infty; +\infty)\), đạo hàm của hàm số \(y = 4^x\) là",
                    "options": {
                        "A": r"\(y' = \frac{4^{x+1}}{x+1}\)",
                        "B": r"\(y' = \frac{4^x}{\ln 4}\)",
                        "C": r"\(y' = x4^{x-1}\)",
                        "D": r"\(y' = 4^x \ln 4\)",
                    },
                    "has_figure": False,
                    "figure_svg": None,
                }],
            }

        with patch.dict(os.environ, {"GEMINI_OCR_BATCH_PAGES": "4", "GEMINI_OCR_MODEL": "gemini-2.5-flash"}):
            result = extract_exam_with_gemini(pages, subject="math", caller=fake_caller)

        self.assertEqual(batch_sizes, [4, 1])
        self.assertEqual(result["api_calls"], 2)
        self.assertEqual(result["exam_code"], "102")
        self.assertEqual([q["number"] for q in result["questions"]], [11, 16])
        self.assertIsNotNone(result["questions"][0]["figure_svg"])
        self.assertIsNone(result["questions"][1]["figure_svg"])
        self.assertFalse(result["questions"][1]["has_figure"])

    def test_http_429_raises_quota_error_with_zero_retries_and_sends_thinking_budget_zero(self):
        img = Image.new("RGB", (200, 200), (255, 255, 255))
        self.addCleanup(img.close)
        seen_requests = []

        def handle_429(request: httpx.Request) -> httpx.Response:
            seen_requests.append(request)
            return httpx.Response(429, json={"error": {"message": "RESOURCE_EXHAUSTED"}})

        real_client = httpx.Client

        def fake_client_factory(*args, **kwargs):
            return real_client(transport=httpx.MockTransport(handle_429))

        with patch("worker.gemini_vision.httpx.Client", side_effect=fake_client_factory):
            with self.assertRaises(GeminiQuotaError):
                _call_gemini_json("prompt", [img], api_key="secret-synthetic-key", model="gemini-2.5-flash")

        self.assertEqual(len(seen_requests), 1)
        self.assertEqual(seen_requests[0].headers.get("x-goog-api-key"), "secret-synthetic-key")
        self.assertNotIn("secret-synthetic-key", str(seen_requests[0].url))
        import json
        sent_body = json.loads(seen_requests[0].content.decode("utf-8"))
        self.assertEqual(sent_body["generationConfig"]["thinkingConfig"], {"thinkingBudget": 0})
        self.assertEqual(sent_body["generationConfig"]["maxOutputTokens"], 16384)

    def test_http_403_error_redacts_key_and_surfaces_diagnostic_status(self):
        img = Image.new("RGB", (200, 200), (255, 255, 255))
        self.addCleanup(img.close)
        secret = "AQ.SyntheticSecretKeyValueForTestingOnly1234567890"

        def handle_403(request: httpx.Request) -> httpx.Response:
            return httpx.Response(403, json={"error": {"status": "PERMISSION_DENIED", "message": f"Key {secret} invalid"}})

        real_client = httpx.Client
        with patch("worker.gemini_vision.httpx.Client", side_effect=lambda *a, **kw: real_client(transport=httpx.MockTransport(handle_403))):
            with self.assertRaises(GeminiVisionError) as ctx:
                _call_gemini_json("prompt", [img], api_key=secret, model="gemini-2.5-flash")
        self.assertNotIn(secret, str(ctx.exception))
        self.assertIn("PERMISSION_DENIED", str(ctx.exception))

    def test_extract_answers_with_gemini_parses_valid_choices_in_one_call(self):
        img = Image.new("RGB", (200, 200), (255, 255, 255))
        self.addCleanup(img.close)
        answers, code, calls = extract_answers_with_gemini(
            [img],
            exam_code="102",
            caller=lambda *a, **kw: {"exam_code": "102", "answers": {"11": "b", "12": "C", "999": "A", "13": "Z"}},
        )
        self.assertEqual(calls, 1)
        self.assertEqual(code, "102")
        self.assertEqual(answers, {11: "B", 12: "C"})


class LayeredRoutingAndNoRawCropTests(unittest.TestCase):
    def test_docx_always_uses_layer1_zero_rpd_even_when_gemini_key_is_set(self):
        docx_exam = make_synthetic_docx(include_image=True)
        docx_ans = make_synthetic_docx(answers_only=True)
        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-key"}):
            with patch("worker.exam_builder.extract_exam_with_gemini", side_effect=AssertionError("Must not call Gemini for DOCX")):
                result = analyze_from_uploads([docx_exam], [docx_ans], subject="math", exam_code="102")

        self.assertEqual(result["summary"]["extractor"], "docx_direct")
        self.assertEqual(result["summary"]["vision_api_calls"], 0)
        self.assertEqual(result["summary"]["figures_count"], 1)
        self.assertEqual(result["summary"]["missing_numbers"], list(range(1, 11)))
        qs = result["package"]["questions"]
        self.assertEqual([q["id"] for q in qs], ["q11", "q12"])
        self.assertEqual([q["answer"] for q in qs], ["B", "C"])
        self.assertEqual(qs[0]["asset_ids"], ["fig_q11"])
        self.assertIn(r"\(y = (x - 1)^{\frac{3}{2}}\)", qs[0]["stem"])

    def test_clean_english_text_pdf_uses_layer1_zero_rpd_even_when_gemini_key_is_set(self):
        pdf_bytes = make_clean_english_pdf()
        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-key"}):
            with patch("worker.exam_builder.extract_exam_with_gemini", side_effect=AssertionError("Must not call Gemini for clean English PDF")):
                result = analyze_from_uploads([pdf_bytes], [], subject="english", exam_code="401")

        self.assertEqual(result["summary"]["extractor"], "pdf_text_direct")
        self.assertEqual(result["summary"]["vision_api_calls"], 0)
        self.assertEqual(result["summary"]["question_count"], 2)

    def test_math_image_uses_gemini_vision_attaches_clean_svg_and_never_crops_raw_photo(self):
        img = Image.new("RGB", (800, 1000), (255, 255, 255))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        img.close()
        png_bytes = buf.getvalue()

        fake_structured = {
            "exam_code": "102",
            "passages": [],
            "questions": [
                {
                    "number": 11,
                    "page": 1,
                    "stem": r"Tập xác định của hàm số \(y = (x - 1)^{\frac{3}{2}}\) như đồ thị bên là",
                    "options": [
                        {"id": "A", "text": r"\((-\infty; +\infty)\)"},
                        {"id": "B", "text": r"\((1; +\infty)\)"},
                        {"id": "C", "text": r"\((-\infty; 1)\)"},
                        {"id": "D", "text": r"\((0; +\infty)\)"},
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
        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-key"}):
            with patch("worker.exam_builder.extract_exam_with_gemini", return_value=fake_structured):
                result = analyze_from_uploads([png_bytes], [make_synthetic_xlsx()], subject="math", exam_code="102")

        self.assertEqual(result["summary"]["extractor"], "gemini_vision")
        self.assertEqual(result["summary"]["vision_api_calls"], 1)
        self.assertEqual(result["summary"]["figures_count"], 1)
        q11, q16 = result["package"]["questions"]
        self.assertEqual(q11["id"], "q11")
        self.assertEqual(q11["answer"], "B")
        self.assertEqual(q11["asset_ids"], ["fig_q11"])
        # Asset must be clean reconstructed SVG, NEVER a raw raster crop of the exam photo!
        asset = result["package"]["assets"][0]
        self.assertEqual(asset["mime"], "image/svg+xml")
        self.assertIn("svg", asset)
        self.assertNotIn("data_base64", asset)
        # Pure math question Câu 16 must have NO image attached!
        self.assertEqual(q16["id"], "q16")
        self.assertEqual(q16["answer"], "D")
        self.assertNotIn("asset_ids", q16)

    def test_gemini_429_falls_back_to_local_parser_with_warning_and_zero_retries(self):
        img = Image.new("RGB", (400, 300), (255, 255, 255))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        img.close()
        png_bytes = buf.getvalue()
        calls = 0

        def raise_429(*args, **kwargs):
            nonlocal calls
            calls += 1
            raise GeminiQuotaError("HTTP 429")

        fake_local_pages = [{
            "page": 1,
            "text": "Mã đề: 102\nCâu 16: Đạo hàm của hàm số y = 4^x là\nA. 1 B. 2 C. 3 D. 4",
            "used_ocr": True,
        }]
        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-key"}):
            with patch("worker.exam_builder.extract_exam_with_gemini", side_effect=raise_429):
                with patch("worker.exam_builder._extract_pages_from_bytes", return_value=fake_local_pages):
                    result = analyze_from_uploads([png_bytes], [], subject="math", exam_code="102")

        self.assertEqual(calls, 1)
        self.assertEqual(result["summary"]["extractor"], "tesseract_ocr")
        self.assertEqual(result["summary"]["vision_api_calls"], 0)
        self.assertTrue(any("HTTP 429" in w for w in result["warnings"]))

    def test_local_fallback_never_attaches_raw_exam_photo_crop_even_when_options_are_garbled(self):
        page_img = Image.new("RGB", (600, 400), (255, 255, 255))
        self.addCleanup(page_img.close)
        pages = [{
            "page": 1,
            "text": (
                "Mã đề: 102\n"
                "Câu 16: Trên khoảng (-oo; +oo), đạo hàm của hàm số y = 4^x là Ct 2 4*t\n"
                "B. 110. C. 30.\n"
                "Câu 17: Cho đồ thị như hình vẽ bên. Giá trị lớn nhất là?\n"
                "A. 1 B. 2 C. 3 D. 4\n"
            ),
            "image": page_img,
            "lines": [
                {"text": "Câu 16: Trên khoảng", "top": 20, "bottom": 45},
                {"text": "Câu 17: Cho đồ thị", "top": 180, "bottom": 205},
            ],
        }]
        built = build_exam_package(pages, [{"page": 1, "text": "16: D\n17: A"}], subject="math", exam_code="102")
        # Never attach raw exam page photo crops!
        self.assertEqual(built["summary"]["figures_count"], 0)
        self.assertNotIn("assets", built["package"])
        for q in built["package"]["questions"]:
            self.assertNotIn("asset_ids", q)
        # Câu 17 (explicit figure cue) is flagged for clean figure upload instead of raw paper crop.
        self.assertEqual(built["summary"]["questions_needing_figures"], [17])
        self.assertIn(16, built["summary"]["invalid_options"])


if __name__ == "__main__":
    unittest.main()
