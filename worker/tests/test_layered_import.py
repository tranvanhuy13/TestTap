"""Unit tests for layered exam import: DOCX OMML/media parser, batched Gemini Vision, 429 fallback, and figure cropping."""

from __future__ import annotations

import base64
import io
import json
import os
import unittest
import zipfile
from unittest.mock import patch

import httpx
from PIL import Image, ImageDraw

from worker.docx_parser import is_docx_bytes, parse_docx_bytes
from worker.exam_builder import _crop_question_figure, analyze_from_uploads
from worker.gemini_vision import (
    GeminiQuotaError,
    _call_gemini_json,
    extract_answers_with_gemini,
    extract_exam_with_gemini,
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
    def test_batched_extraction_uses_two_calls_for_five_pages_and_preserves_question_numbers(self):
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
                        "stem": r"Tập xác định của hàm số \(y = (x - 1)^{\frac{3}{2}}\) là",
                        "options": {
                            "A": r"\((-\infty; +\infty)\)",
                            "B": r"\((1; +\infty)\)",
                            "C": r"\((-\infty; 1)\)",
                            "D": r"\((0; +\infty)\)",
                        },
                        "has_figure": True,
                        "figure_kind": "graph",
                        "figure_box_1000": [100, 120, 450, 880],
                    }],
                }
            return {
                "exam_code": "102",
                "passages": [],
                "questions": [{
                    "number": 12,
                    "page_index": 1,
                    "stem": r"Giá trị \(\log_2 8\) là",
                    "options": {"A": "1", "B": "2", "C": "3", "D": "4"},
                    "has_figure": False,
                    "figure_box_1000": None,
                }],
            }

        with patch.dict(os.environ, {"GEMINI_OCR_BATCH_PAGES": "4", "GEMINI_OCR_MODEL": "gemini-2.5-flash"}):
            result = extract_exam_with_gemini(pages, subject="math", caller=fake_caller)

        self.assertEqual(batch_sizes, [4, 1])
        self.assertEqual(result["api_calls"], 2)
        self.assertEqual(result["exam_code"], "102")
        self.assertEqual([q["number"] for q in result["questions"]], [11, 12])
        self.assertEqual(result["questions"][0]["page"], 2)
        self.assertEqual(result["questions"][1]["page"], 5)
        self.assertEqual(result["questions"][0]["figure_box_1000"], [100, 120, 450, 880])

    def test_http_429_raises_quota_error_with_zero_retries_and_key_stays_in_header(self):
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


class LayeredRoutingAndCropTests(unittest.TestCase):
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

    def test_math_image_uses_gemini_vision_crops_exact_box_and_preserves_numbers(self):
        img = Image.new("RGB", (800, 1000), (255, 255, 255))
        draw = ImageDraw.Draw(img)
        draw.rectangle((100, 220, 700, 520), outline=(20, 70, 180), width=5)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        img.close()
        png_bytes = buf.getvalue()

        fake_structured = {
            "exam_code": "102",
            "passages": [],
            "questions": [{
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
                "figure_box_1000": [200, 100, 540, 900],
            }],
            "model": "gemini-2.5-flash",
            "api_calls": 1,
        }
        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-key"}):
            with patch("worker.exam_builder.extract_exam_with_gemini", return_value=fake_structured):
                result = analyze_from_uploads([png_bytes], [make_synthetic_xlsx()], subject="math", exam_code="102")

        self.assertEqual(result["summary"]["extractor"], "gemini_vision")
        self.assertEqual(result["summary"]["vision_api_calls"], 1)
        self.assertEqual(result["summary"]["figures_count"], 1)
        self.assertEqual(result["summary"]["missing_numbers"], list(range(1, 11)))
        q11 = result["package"]["questions"][0]
        self.assertEqual(q11["id"], "q11")
        self.assertEqual(q11["answer"], "B")
        self.assertEqual(q11["asset_ids"], ["fig_q11"])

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
            "text": "Mã đề: 102\nCâu 1: 1 + 1 = ?\nA. 1 B. 2 C. 3 D. 4",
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

    def test_tight_local_tsv_crop_does_not_grab_previous_question_line(self):
        page_img = Image.new("RGB", (600, 400), (255, 255, 255))
        self.addCleanup(page_img.close)
        draw = ImageDraw.Draw(page_img)
        # Red bar represents Câu 10's bottom option line ending at y=90.
        draw.rectangle((40, 72, 560, 90), fill=(220, 20, 20))
        # Blue box represents Câu 11 starting at y=102 through y=220.
        draw.rectangle((40, 102, 560, 220), fill=(20, 80, 200))

        page_info = {
            "image": page_img,
            "lines": [
                {"text": "A. Điểm N B. Điểm P", "top": 72, "bottom": 90},
                {"text": "Câu 11: Tập xác định", "top": 102, "bottom": 124},
                {"text": "A. (-oo; +oo) B. (1; +oo)", "top": 195, "bottom": 220},
                {"text": "Câu 12: Giá trị biểu thức", "top": 250, "bottom": 274},
            ],
        }
        cropped_info = _crop_question_figure(page_info, 11, [11, 12])
        self.assertIsNotNone(cropped_info)
        decoded = Image.open(io.BytesIO(base64.b64decode(cropped_info["data_base64"]))).convert("RGB")
        self.addCleanup(decoded.close)
        # Verify zero red pixels from Câu 10 leaked into Câu 11's crop!
        px = decoded.load()
        red_pixels = sum(
            1
            for y in range(decoded.height)
            for x in range(decoded.width)
            if px[x, y][0] > 180 and px[x, y][1] < 60 and px[x, y][2] < 60
        )
        self.assertEqual(red_pixels, 0)


if __name__ == "__main__":
    unittest.main()
