"""Tests for layout-first preprocessing/OCR, 2-phase Gemini Vision, model waterfall, suspect re-read, and local CLI."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import httpx
import numpy as np
from PIL import Image, ImageDraw

from worker.exam_builder import analyze_from_uploads, summarize_imported_draft_package
from worker.gemini_vision import (
    EXAM_PHASE1_RESPONSE_SCHEMA,
    GeminiQuotaError,
    GeminiVisionError,
    _call_gemini_json,
    _encode_page_for_vision,
    extract_exam_with_gemini,
)
from worker.layout_ocr import (
    deskew_array,
    detect_figure_regions,
    erase_vertical_rules,
    estimate_skew_angle,
    local_ocr_capabilities,
    preprocess_for_local_ocr,
    recognize_page_with_optional_onnx,
    remove_colored_annotations,
)
from worker.local_import import main as local_import_main
from worker.tests.test_layered_import import SAMPLE_GRAPH_SVG, make_clean_english_pdf, make_synthetic_docx


class LayoutOcrPreprocessingTests(unittest.TestCase):
    def test_remove_colored_annotations_erases_blue_and_red_pen_while_preserving_black_print(self):
        img = Image.new("RGB", (320, 140), (255, 255, 255))
        draw = ImageDraw.Draw(img)
        # Black printed horizontal bars representing printed letters.
        draw.rectangle((40, 50, 110, 62), fill=(15, 15, 15))
        # Blue ballpoint circle & red check mark (student annotations).
        draw.ellipse((150, 30, 210, 90), outline=(20, 80, 220), width=4)
        draw.line((240, 40, 290, 95), fill=(220, 30, 30), width=4)

        cleaned = remove_colored_annotations(np.asarray(img, dtype=np.uint8))
        # Black printed bar remains dark.
        self.assertLess(int(cleaned[56, 75].mean()), 60)
        # Blue circle and red stroke pixels are erased back to white paper.
        self.assertGreater(int(cleaned[31, 180].mean()), 240)
        self.assertGreater(int(cleaned[65, 263].mean()), 240)

    def test_remove_colored_annotations_preserves_warm_yellow_lit_paper_and_text(self):
        # Simulate exam paper photographed under warm indoor yellow lighting (high yellow tint across whole page).
        img = Image.new("RGB", (320, 140), (225, 205, 145))
        draw = ImageDraw.Draw(img)
        draw.rectangle((40, 50, 180, 64), fill=(55, 50, 38))
        # Vivid blue ballpoint circle on top of warm-tinted paper should still be erased cleanly.
        draw.ellipse((210, 30, 270, 90), outline=(25, 70, 235), width=4)

        rgb = np.asarray(img, dtype=np.uint8)
        cleaned = remove_colored_annotations(rgb)
        erased_pct = 100.0 * float(np.mean(np.any(cleaned != rgb, axis=2)))
        self.assertLess(erased_pct, 8.0)
        # Printed dark text on warm paper stays intact.
        self.assertLess(int(cleaned[56, 100].mean()), 80)
        # Vivid blue pen circle is erased.
        self.assertGreater(int(cleaned[31, 240].mean()), 230)

    def test_deskew_detects_tilted_text_lines_and_leaves_straight_pages_unchanged(self):
        straight = np.full((420, 600), 255, dtype=np.uint8)
        for y in range(60, 360, 36):
            cv2.rectangle(straight, (60, y), (540, y + 8), 20, -1)
        self.assertEqual(estimate_skew_angle(straight), 0.0)

        # Tilt page by +4 degrees and verify deskew recovers approximately -4 degrees.
        mat = cv2.getRotationMatrix2D((300.0, 210.0), 4.0, 1.0)
        tilted = cv2.warpAffine(straight, mat, (600, 420), borderValue=255)
        angle = estimate_skew_angle(tilted)
        self.assertLess(angle, -2.5)
        self.assertGreater(angle, -5.5)
        recovered = deskew_array(tilted, angle)
        self.assertAlmostEqual(estimate_skew_angle(recovered), 0.0, delta=0.75)

    def test_detect_figure_regions_masks_graph_box_and_keeps_text_area(self):
        img = Image.new("RGB", (900, 600), (255, 255, 255))
        draw = ImageDraw.Draw(img)
        # Left text lines
        for y in range(60, 220, 32):
            draw.rectangle((40, y, 420, y + 10), fill=(20, 20, 20))
        # Right coordinate-axis graph box (large connected graphic)
        draw.line((520, 260, 840, 260), fill=(20, 20, 20), width=3)
        draw.line((680, 70, 680, 360), fill=(20, 20, 20), width=3)
        draw.line([(540, 330), (620, 120), (740, 220), (820, 90)], fill=(20, 20, 20), width=3)

        gray = cv2.cvtColor(np.asarray(img, dtype=np.uint8), cv2.COLOR_RGB2GRAY)
        regions = detect_figure_regions(gray)
        self.assertEqual(len(regions), 1)
        box = regions[0]
        self.assertGreaterEqual(box["x1"], 500)
        self.assertLessEqual(box["x2"], 860)

        processed, scale, meta = preprocess_for_local_ocr(img, mask_figures=True)
        self.assertEqual(len(meta["figure_regions"]), 1)
        arr = np.asarray(processed, dtype=np.uint8)
        # Graph axis pixel is masked white while left text bar stays dark.
        self.assertGreater(int(arr[int(260 * scale), int(680 * scale)]), 240)
        self.assertLess(int(arr[int(65 * scale), int(120 * scale)]), 120)

    def test_erase_vertical_rules_clears_long_divider(self):
        gray = np.full((400, 400), 255, dtype=np.uint8)
        cv2.line(gray, (200, 20), (200, 360), 15, 2)
        cv2.rectangle(gray, (40, 100), (140, 112), 15, -1)
        cleaned = erase_vertical_rules(gray)
        self.assertGreater(int(cleaned[180, 200]), 240)
        self.assertLess(int(cleaned[106, 80]), 60)

    def test_optional_onnx_pipeline_routes_tall_math_line_to_math_recognizer(self):
        img = Image.new("RGB", (600, 300), (255, 255, 255))
        draw = ImageDraw.Draw(img)
        # Normal text lines made of separated character strokes (height ~14)
        for y in (40, 90):
            for x in range(40, 340, 14):
                draw.rectangle((x, y, x + 8, y + 14), fill=(20, 20, 20))
        # Tall stacked formula line (numerator, thin fraction bar, denominator)
        for x in range(60, 180, 14):
            draw.rectangle((x, 146, x + 8, 158), fill=(20, 20, 20))
        draw.line((52, 166, 188, 166), fill=(20, 20, 20), width=2)
        for x in range(90, 150, 14):
            draw.rectangle((x, 174, x + 8, 186), fill=(20, 20, 20))

        seen_text, seen_math = [], []

        def fake_text_rec(_crop):
            seen_text.append(1)
            return "Câu 1: Giá trị của phân số là"

        def fake_math_rec(_crop):
            seen_math.append(1)
            return r"\frac{x+1}{2}"

        out = recognize_page_with_optional_onnx(
            img,
            subject="math",
            line_recognizer=fake_text_rec,
            math_recognizer=fake_math_rec,
            use_rapidocr_det=False,
        )
        self.assertIsNotNone(out)
        text, lines, meta = out
        self.assertEqual(meta["detector"], "opencv_layout")
        self.assertGreaterEqual(len(seen_text), 1)
        self.assertGreaterEqual(len(seen_math), 1)
        self.assertIn(r"\(\frac{x+1}{2}\)", text)
        self.assertTrue(local_ocr_capabilities()["opencv"])


class GeminiVisionV2Tests(unittest.TestCase):
    def test_two_phase_extraction_reconstructs_svg_only_for_flagged_figure_questions(self):
        pages = [Image.new("RGB", (600, 800), (255, 255, 255))]
        self.addCleanup(pages[0].close)
        prompts_seen = []

        def fake_caller(prompt, imgs, *, api_key, model):
            prompts_seen.append(prompt)
            if len(prompts_seen) == 1:
                return {
                    "exam_code": "101",
                    "passages": [],
                    "questions": [
                        {
                            "number": 4,
                            "page_index": 1,
                            "stem": r"Cho hàm số \(y = f(x)\) có đồ thị như hình bên. Số nghiệm của \(f(x)=2\) là",
                            "options": {"A": "1", "B": "3", "C": "2", "D": "0"},
                            "has_figure": True,
                            "figure_kind": "graph",
                        },
                        {
                            "number": 5,
                            "page_index": 1,
                            "stem": r"Cho số phức \(z = 2024 - 2i\). Số phức liên hợp của \(z\) là",
                            "options": {"A": r"\(2+2024i\)", "B": r"\(2024+2i\)", "C": r"\(-2+2024i\)", "D": r"\(-2024+2i\)"},
                            "has_figure": False,
                            "figure_kind": "figure",
                        },
                    ],
                }
            # Phase 2 SVG reconstruction call for Câu 4 only
            return {
                "figures": [
                    {"number": 4, "figure_kind": "graph", "figure_svg": SAMPLE_GRAPH_SVG},
                ]
            }

        with patch.dict(os.environ, {"GEMINI_OCR_MODEL": "gemini-2.5-flash", "GEMINI_OCR_BATCH_PAGES": "1"}):
            res = extract_exam_with_gemini(pages, subject="math", caller=fake_caller)

        self.assertEqual(res["api_calls"], 2)
        self.assertIn("PHA 1", prompts_seen[0])
        self.assertIn("Câu 4", prompts_seen[1])
        self.assertNotIn("Câu 5", prompts_seen[1])
        self.assertIsNotNone(res["questions"][0]["figure_svg"])
        self.assertIsNone(res["questions"][1]["figure_svg"])

    def test_model_waterfall_advances_to_flash_lite_on_429_without_retrying_same_model(self):
        pages = [Image.new("RGB", (400, 500), (255, 255, 255))]
        self.addCleanup(pages[0].close)
        models_tried = []

        def fake_caller(prompt, imgs, *, api_key, model):
            models_tried.append(model)
            if model == "gemini-2.5-flash":
                raise GeminiQuotaError("HTTP 429 on flash")
            return {
                "exam_code": "101",
                "passages": [],
                "questions": [{
                    "number": 5,
                    "page_index": 1,
                    "stem": r"Số phức liên hợp của \(z = 2024 - 2i\) là",
                    "options": {"A": "1", "B": r"\(2024 + 2i\)", "C": "3", "D": "4"},
                    "has_figure": False,
                }],
            }

        with patch.dict(
            os.environ,
            {"GEMINI_OCR_MODEL": "gemini-2.5-flash", "GEMINI_OCR_FALLBACK_MODELS": "gemini-2.5-flash-lite"},
        ):
            res = extract_exam_with_gemini(pages, subject="math", caller=fake_caller)

        self.assertEqual(models_tried, ["gemini-2.5-flash", "gemini-2.5-flash-lite"])
        self.assertEqual(res["model"], "gemini-2.5-flash-lite")
        self.assertEqual(res["models_used"], ["gemini-2.5-flash-lite"])
        self.assertTrue(any("gemini-2.5-flash-lite" in n for n in res["notes"]))

    def test_failed_multipage_batch_splits_into_single_pages_and_preserves_good_pages(self):
        pages = [Image.new("RGB", (400, 500), (255, 255, 255)) for _ in range(2)]
        self.addCleanup(lambda: [p.close() for p in pages])
        call_lengths = []

        def fake_caller(prompt, imgs, *, api_key, model):
            call_lengths.append(len(imgs))
            if len(imgs) == 2:
                raise GeminiVisionError("MAX_TOKENS")
            if len(call_lengths) == 2:
                return {
                    "exam_code": "101",
                    "passages": [],
                    "questions": [{
                        "number": 1,
                        "page_index": 1,
                        "stem": "Câu 1 trang 1 hợp lệ",
                        "options": {"A": "1", "B": "2", "C": "3", "D": "4"},
                        "has_figure": False,
                    }],
                }
            raise GeminiVisionError("JSON bị hỏng ở trang 2")

        with patch.dict(os.environ, {"GEMINI_OCR_BATCH_PAGES": "2"}):
            res = extract_exam_with_gemini(pages, subject="english", caller=fake_caller)

        self.assertEqual(call_lengths, [2, 1, 1])
        self.assertEqual([q["number"] for q in res["questions"]], [1])
        self.assertEqual(len(res["failed_pages"]), 1)
        self.assertEqual(res["failed_pages"][0]["page"], 2)

    def test_call_gemini_json_sends_response_schema_and_high_res_encoding(self):
        wide = Image.new("RGB", (2600, 1200), (255, 255, 255))
        self.addCleanup(wide.close)
        mime, b64 = _encode_page_for_vision(wide)
        self.assertEqual(mime, "image/jpeg")
        decoded = Image.open(io.BytesIO(bytes(__import__("base64").b64decode(b64))))
        self.assertEqual(decoded.width, 2200)
        decoded.close()

        captured = {}

        def handle_ok(request: httpx.Request) -> httpx.Response:
            captured["body"] = json.loads(request.content.decode("utf-8"))
            return httpx.Response(200, json={
                "candidates": [{
                    "finishReason": "STOP",
                    "content": {"parts": [{"text": '{"exam_code":"101","passages":[],"questions":[]}'}]},
                }]
            })

        real_client = httpx.Client
        with patch("worker.gemini_vision.httpx.Client", side_effect=lambda *a, **kw: real_client(transport=httpx.MockTransport(handle_ok))):
            _call_gemini_json(
                "prompt",
                [wide],
                api_key="synthetic-key",
                model="gemini-2.5-flash",
                response_schema=EXAM_PHASE1_RESPONSE_SCHEMA,
            )
        self.assertEqual(captured["body"]["generationConfig"]["responseSchema"], EXAM_PHASE1_RESPONSE_SCHEMA)


class PipelineDiagnosticsAndLocalCliTests(unittest.TestCase):
    def test_targeted_reread_repairs_suspect_question_and_partial_page_fallback_preserves_gemini(self):
        buf = io.BytesIO()
        Image.new("RGB", (400, 500), (255, 255, 255)).save(buf, format="PNG")
        png_bytes = buf.getvalue()

        fake_structured = {
            "exam_code": "101",
            "passages": [],
            "questions": [{
                "number": 5,
                "page": 1,
                "stem": r"Cho số phức \(z = 2024 - 2i",  # Unbalanced LaTeX -> triggers suspect re-read!
                "options": [
                    {"id": "A", "text": "2 + 2024i"},
                    {"id": "B", "text": "[Kiểm tra phương án B]"},
                    {"id": "C", "text": "-2 + 2024i"},
                    {"id": "D", "text": "-2024 + 2i"},
                ],
                "has_figure": False,
                "figure_kind": "figure",
                "figure_svg": None,
                "figure_width": None,
                "figure_height": None,
            }],
            "model": "gemini-2.5-flash",
            "models_used": ["gemini-2.5-flash"],
            "api_calls": 1,
            "failed_pages": [{"page": 2, "reason": "timeout"}],
            "notes": [],
        }

        repaired_q5 = {
            "number": 5,
            "page": 1,
            "stem": r"Cho số phức \(z = 2024 - 2i\). Số phức liên hợp của \(z\) là",
            "options": [
                {"id": "A", "text": r"\(2 + 2024i\)"},
                {"id": "B", "text": r"\(2024 + 2i\)"},
                {"id": "C", "text": r"\(-2 + 2024i\)"},
                {"id": "D", "text": r"\(-2024 + 2i\)"},
            ],
            "has_figure": False,
            "figure_kind": "figure",
            "figure_svg": None,
            "figure_width": None,
            "figure_height": None,
        }

        with patch.dict(os.environ, {"GEMINI_API_KEY": "synthetic-key"}):
            with patch("worker.exam_builder.extract_exam_with_gemini", return_value=fake_structured):
                with patch("worker.exam_builder.reread_suspect_questions_with_gemini", return_value=({5: repaired_q5}, 1, [])):
                    with patch("worker.exam_builder.engine", return_value="tesseract-mock"):
                        with patch(
                            "worker.exam_builder.recognize_with_layout",
                            return_value=("Câu 6: Thể tích khối nón bằng\nA. 24 B. 216 C. 192 D. 72", []),
                        ):
                            res = analyze_from_uploads([png_bytes, png_bytes], [], subject="math", exam_code="101")

        summary = res["summary"]
        self.assertEqual(summary["extractor"], "gemini_vision")
        self.assertTrue(summary["vision_ai_configured"])
        self.assertEqual(summary["reread_questions"], [5])
        self.assertEqual(summary["failed_vision_pages"], [2])
        self.assertEqual(summary["ocr_suspect_questions"], [])
        self.assertEqual(summary["vision_api_calls"], 2)
        self.assertEqual([q["id"] for q in res["package"]["questions"]], ["q5", "q6"])
        self.assertIn(r"\(2024 + 2i\)", res["package"]["questions"][0]["options"][1]["text"])

    def test_missing_api_key_reports_explicit_fallback_reason_in_summary(self):
        buf = io.BytesIO()
        Image.new("RGB", (400, 500), (255, 255, 255)).save(buf, format="PNG")
        png_bytes = buf.getvalue()
        fake_pages = [{"page": 1, "text": "Mã đề 101\nCâu 1: 1 + 1 bằng\nA. 1 B. 2 C. 3 D. 4", "used_ocr": True}]

        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False):
            with patch("worker.exam_builder._extract_pages_from_bytes", return_value=fake_pages):
                res = analyze_from_uploads([png_bytes], [], subject="math", exam_code="101")

        self.assertEqual(res["summary"]["extractor"], "tesseract_ocr")
        self.assertFalse(res["summary"]["vision_ai_configured"])
        self.assertIn("GEMINI_API_KEY", res["summary"]["fallback_reason"])

    def test_local_import_cli_writes_schema_valid_draft_json(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            exam_docx = tmp / "exam.docx"
            ans_docx = tmp / "ans.docx"
            out_json = tmp / "exam-draft.json"
            exam_docx.write_bytes(make_synthetic_docx(include_image=True))
            ans_docx.write_bytes(make_synthetic_docx(answers_only=True))

            rc = local_import_main([
                "--exam", str(exam_docx),
                "--answers", str(ans_docx),
                "--subject", "math",
                "--code", "102",
                "--out", str(out_json),
            ])
            self.assertEqual(rc, 0)
            self.assertTrue(out_json.exists())
            loaded = json.loads(out_json.read_text(encoding="utf-8"))
            summarized = summarize_imported_draft_package(loaded)
            self.assertEqual(summarized["summary"]["extractor"], "local_json_draft")
            self.assertEqual(summarized["summary"]["question_count"], 2)
            self.assertEqual(summarized["package"]["review"]["status"], "needs_review")
            self.assertIsNone(summarized["package"]["review"]["reviewer"])

    def test_local_import_cli_offline_mode_on_clean_pdf(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            exam_pdf = tmp / "english.pdf"
            out_json = tmp / "draft.json"
            exam_pdf.write_bytes(make_clean_english_pdf())

            rc = local_import_main([
                "--exam", str(exam_pdf),
                "--subject", "english",
                "--code", "401",
                "--offline",
                "--no-onnx",
                "--out", str(out_json),
            ])
            self.assertEqual(rc, 0)
            loaded = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(len(loaded["questions"]), 2)


class Pix2TextRichOcrBridgeTests(unittest.TestCase):
    def test_convert_pix2text_markdown_to_katex_unwraps_options_and_strips_figures(self):
        from worker.rich_ocr_bridge import convert_pix2text_markdown_to_katex

        raw = (
            "![](figures/1-4-FIGURE.jpg)\n"
            "Cẳu 7: Trong không gian Oxyz, cho mặt cầu $(S): x^{2}+y^{2}+z^{2}-2x+4y-2z-3=0.$\n"
            "$$\n\\begin{array}{l} \\mathbf{A}. (1;-2;1). \\\\ \\mathbf{C}. (-2;4;-2). \\end{array}\n$$\n"
            "$$\\mathbf{B}. (2;-4;2).$$ $$\\mathbb{D}. (-1;2;-1).$$\n"
            "Câu ll: Tập xác định của $y = (x-1)^{\\frac{3}{2}}$ với $z = 2 0 2 4 - 2 i$\n"
        )
        cleaned = convert_pix2text_markdown_to_katex(raw)
        self.assertNotIn("FIGURE.jpg", cleaned)
        self.assertIn("Câu 7:", cleaned)
        self.assertIn("Câu 11:", cleaned)
        self.assertIn(r"\((S): x^{2}+y^{2}+z^{2}-2x+4y-2z-3=0.\)", cleaned)
        self.assertIn(r"A. \((1;-2;1).\)", cleaned)
        self.assertIn(r"B. \((2;-4;2).\)", cleaned)
        self.assertIn(r"C. \((-2;4;-2).\)", cleaned)
        self.assertIn(r"D. \((-1;2;-1).\)", cleaned)
        self.assertIn(r"\(z = 2024 - 2i\)", cleaned)

    def test_pix2text_runner_sorts_elements_strictly_by_reading_order_and_drops_figures(self):
        from types import SimpleNamespace
        from worker.pix2text_runner import _elements_to_reading_order_text

        elements = [
            SimpleNamespace(type="FIGURE", text="graph noise", box=[900, 300, 1100, 500]),
            SimpleNamespace(type="TEXT", text="nón có diện tích đáy $B=8$", box=[240, 620, 900, 660]),
            SimpleNamespace(type="TEXT", text="Câu 1: Cho số phức $z=1+2i$", box=[50, 100, 800, 140]),
            SimpleNamespace(type="TEXT", text="Câu 6: Cho khối", box=[50, 622, 230, 658]),
            SimpleNamespace(type="ABANDON", text="Trang 1/5", box=[50, 1600, 400, 1640]),
        ]
        ordered = _elements_to_reading_order_text(elements)
        lines = ordered.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn("Câu 1:", lines[0])
        self.assertEqual(lines[1], "Câu 6: Cho khối nón có diện tích đáy $B=8$")
        self.assertNotIn("graph noise", ordered)
        self.assertNotIn("Trang 1/5", ordered)

    def test_exam_builder_prefers_pix2text_when_available_and_falls_back_to_tesseract_on_error(self):
        buf = io.BytesIO()
        Image.new("RGB", (400, 500), (255, 255, 255)).save(buf, format="PNG")
        png_bytes = buf.getvalue()

        p2t_text = (
            "Mã đề: 102\n"
            r"Câu 10: Trong không gian Oxyz, cho đường thẳng \(d: \frac{x-2}{-1}=\frac{y-5}{2}=\frac{z+1}{3}\)." + "\n"
            "A. Điểm N(2;5;-1). B. Điểm P(-2;-5;1). C. Điểm M(-1;2;3). D. Điểm Q(1;3;2).\n"
        )
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False):
            with patch("worker.exam_builder.is_rich_ocr_available", return_value=True):
                with patch("worker.exam_builder.recognize_pages_with_pix2text", return_value=[p2t_text]):
                    res = analyze_from_uploads([png_bytes], [], subject="math", exam_code="102")

        self.assertEqual(res["summary"]["extractor"], "pix2text_ocr")
        self.assertEqual(res["summary"]["fallback_reason"], "")
        self.assertEqual(res["summary"]["question_count"], 1)
        self.assertIn(r"\frac{x-2}{-1}", res["package"]["questions"][0]["stem"])

        # Subprocess failure must cleanly fall back to Tesseract without crashing!
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False):
            with patch("worker.exam_builder.is_rich_ocr_available", return_value=True):
                with patch("worker.exam_builder.recognize_pages_with_pix2text", side_effect=RuntimeError("boom")):
                    with patch("worker.exam_builder.engine", return_value="tesseract-mock"):
                        with patch(
                            "worker.exam_builder.recognize_with_layout",
                            return_value=("Mã đề: 102\nCâu 1: 1 + 1 bằng\nA. 1 B. 2 C. 3 D. 4", []),
                        ):
                            fb = analyze_from_uploads([png_bytes], [], subject="math", exam_code="102")
        self.assertEqual(fb["summary"]["extractor"], "tesseract_ocr")
        self.assertEqual(fb["summary"]["question_count"], 1)

    def test_pix2text_runner_caps_mfr_decoding_and_uses_safe_batch_size_on_cpu(self):
        from worker.pix2text_runner import DEFAULT_MFR_REC_CONFIG, resolve_runtime_profile

        self.assertLessEqual(DEFAULT_MFR_REC_CONFIG["max_new_tokens"], 128)
        self.assertGreaterEqual(DEFAULT_MFR_REC_CONFIG["no_repeat_ngram_size"], 4)
        cpu_profile = resolve_runtime_profile("cpu")
        self.assertEqual(cpu_profile["device"], "cpu")
        self.assertEqual(cpu_profile["mfr_batch_size"], 1)
        self.assertEqual(cpu_profile["resized_shape"], 768)
        self.assertEqual(cpu_profile["rec_config"], DEFAULT_MFR_REC_CONFIG)

    def test_rich_ocr_bridge_watchdog_kills_stalled_subprocess_and_reports_block_progress(self):
        import sys
        from worker.rich_ocr_bridge import recognize_pages_with_pix2text

        img = Image.new("RGB", (64, 64), (255, 255, 255))
        self.addCleanup(img.close)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            # 1. Fake runner emitting DEVICE + block PROGRESS + valid JSON payload.
            ok_runner = tmp / "fake_ok_runner.py"
            ok_runner.write_text(
                "import json, sys\n"
                "print('DEVICE:cuda:RTX 4050|ort_cuda=True|batch=4|shape=1024', file=sys.stderr, flush=True)\n"
                "print('PROGRESS:1:1:0:2', file=sys.stderr, flush=True)\n"
                "print('PROGRESS:1:1:1:2', file=sys.stderr, flush=True)\n"
                "print('PROGRESS:1:1:2:2', file=sys.stderr, flush=True)\n"
                "payload = json.dumps({'engine': 'pix2text', 'pages': [{'page': 1, 'text': 'Câu 1: $x^{2}$'}]}, ensure_ascii=False)\n"
                "print('TESTTAP_PIX2TEXT_JSON_START\\n' + payload + '\\nTESTTAP_PIX2TEXT_JSON_END', flush=True)\n",
                encoding="utf-8",
            )
            progress_events: list[tuple[str, int]] = []
            with patch.dict(os.environ, {"TESTTAP_RICH_OCR_PYTHON": sys.executable, "TESTTAP_DISABLE_RICH_OCR": ""}, clear=False):
                with patch("worker.rich_ocr_bridge.RUNNER_SCRIPT", ok_runner):
                    out = recognize_pages_with_pix2text(
                        [img],
                        subject="math",
                        on_progress=lambda stage, pct: progress_events.append((stage, pct)),
                    )
            self.assertEqual(out, [r"Câu 1: \(x^{2}\)"])
            self.assertTrue(any("GPU" in st and "khối 1/2" in st for st, _ in progress_events))
            self.assertTrue(any("khối 2/2" in st for st, _ in progress_events))

            # 2. Fake stalled runner must be killed by watchdog without hanging forever.
            stall_runner = tmp / "fake_stall_runner.py"
            stall_runner.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
            with patch.dict(os.environ, {"TESTTAP_RICH_OCR_PYTHON": sys.executable, "TESTTAP_DISABLE_RICH_OCR": ""}, clear=False):
                with patch("worker.rich_ocr_bridge.RUNNER_SCRIPT", stall_runner):
                    with self.assertRaises(RuntimeError) as ctx:
                        recognize_pages_with_pix2text([img], subject="math", timeout_per_page=10, stall_timeout=1)
            self.assertIn("tiến triển", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
