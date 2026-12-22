import os
import tempfile
import unittest
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from worker.ocr import bounded, images, engine, process, signature


class OcrTests(unittest.TestCase):
    def test_signature_and_pixel_limits(self):
        for data in (b"<script>bad</script>", b"", b"not-an-image"):
            with self.assertRaises(ValueError):
                signature(data)
        with self.assertRaises(ValueError):
            bounded(10000, 10000)

    def test_corrupt_image(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.png"
            path.write_bytes(b"\x89PNG\r\n\x1a\ncorrupt")
            with self.assertRaises(Exception):
                list(images(path))

    def test_jpeg_webp_and_page_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Image.new('RGB', (100, 100), 'white')
            for extension in ('jpeg', 'webp'):
                path = Path(directory) / f'image.{extension}'
                image.save(path)
                pages = list(images(path))
                self.assertEqual(len(pages), 1)
                self.assertIsNone(pages[0][1])
                pages[0][0].close()
            path = Path(directory) / 'long.pdf'
            image.save(path, save_all=True, append_images=[image]*20)
            with self.assertRaisesRegex(ValueError, '20'):
                list(images(path))

    def test_real_engine_vietnamese_english_multipage_partial_failure(self):
        try:
            engine()
        except Exception as error:
            if os.environ.get("CI"):
                self.fail(f"CI requires real OCR: {error}")
            self.skipTest(str(error))
        font_path = next((path for path in (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf")
            if Path(path).exists()), None)
        self.assertIsNotNone(font_path)
        image = Image.new("RGB", (1800, 350), "white")
        ImageDraw.Draw(image).text((50, 80), "Tiếng Việt có dấu. English practice test.",
                                  fill="black", font=ImageFont.truetype(font_path, 52))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image.save(root / "input.png")
            image.save(root / "input.pdf", save_all=True, append_images=[image])
            (root / "bad.png").write_bytes(b"\x89PNG\r\n\x1a\nbad")
            content = {"files": ["input.png", "input.pdf", "bad.png"], "errors": []}
            snapshots = []
            status = process(content, root, lambda value: snapshots.append(value["completed"] if "completed" in value else 0))
            self.assertEqual(status, "partial_failed")
            self.assertEqual(len(content["pages"]), 3)
            for page in content["pages"]:
                self.assertIn("English practice test", page["original_text"])
                self.assertIn("Tiếng Việt", page["original_text"])
                self.assertEqual(page["original_text"], page["edited_text"])
                self.assertFalse(page["confirmed"])
            self.assertTrue(content["errors"])
            self.assertEqual(content["total"], 3)


if __name__ == "__main__":
    unittest.main()
