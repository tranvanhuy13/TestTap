"""Bounded local OCR. Input decoding and Tesseract run only in the worker."""
import io
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from uuid import uuid4

from PIL import Image
import pypdfium2 as pdfium

MAX_FILES = 10
MAX_BYTES = 10 * 1024 * 1024
MAX_TOTAL = 50 * 1024 * 1024
MAX_PAGES = 20
MAX_PIXELS = 20_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


def engine():
    executable = shutil.which(os.environ.get("TESSERACT_CMD", "tesseract"))
    if not executable:
        raise ValueError("Chưa cài Tesseract OCR hoặc TESSERACT_CMD không hợp lệ.")
    result = subprocess.run([executable, "--list-langs"], capture_output=True,
                            timeout=15, check=True)
    languages = result.stdout.decode("utf-8", errors="replace").splitlines()
    if not {"vie", "eng"}.issubset(set(languages)):
        raise ValueError("Tesseract cần cả hai bộ ngôn ngữ vie và eng.")
    return executable


def signature(data):
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    raise ValueError("Chữ ký file không phải PNG/JPEG/WebP/PDF.")


def bounded(width, height):
    if width <= 0 or height <= 0 or width * height > MAX_PIXELS:
        raise ValueError("Trang vượt giới hạn 20 triệu pixel.")


def images(path):
    data = Path(path).read_bytes()
    kind = signature(data)
    if kind == "pdf":
        with pdfium.PdfDocument(data) as document:
            if len(document) > MAX_PAGES:
                raise ValueError("PDF vượt 20 trang.")
            for index in range(len(document)):
                try:
                    page = document[index]
                    try:
                        width, height = page.get_size()
                        bounded(int(width * 2) + 1, int(height * 2) + 1)
                        bitmap = page.render(scale=2)
                        try:
                            yield bitmap.to_pil().convert("RGB"), None
                        finally:
                            bitmap.close()
                    finally:
                        page.close()
                except Exception:
                    yield None, "Không đọc được trang PDF hoặc trang vượt giới hạn pixel."
    else:
        with Image.open(io.BytesIO(data)) as image:
            bounded(*image.size)
            if getattr(image, "n_frames", 1) != 1:
                raise ValueError("Không hỗ trợ ảnh động/nhiều frame.")
            image.load()
            yield image.convert("RGB"), None


def recognize(image, executable):
    with tempfile.TemporaryDirectory(prefix="testtap-ocr-") as directory:
        source = Path(directory) / "page.png"
        image.save(source)
        result = subprocess.run([executable, str(source), "stdout", "-l", "vie+eng"],
                                capture_output=True, timeout=90, check=True,
                                env={**os.environ, "OMP_THREAD_LIMIT": "1"})
        if len(result.stdout) > 2_000_000:
            raise ValueError("Văn bản OCR vượt giới hạn.")
        return result.stdout.decode("utf-8")


def process(content, root, persist):
    executable = engine()
    previous = {(page.get("file"), page.get("source_page")): page
                for page in content.get("pages", []) if not page["error"]}
    content["errors"] = []
    pages = []
    for file in content["files"]:
        try:
            for source_page, (image, error) in enumerate(images(root / file)):
                try:
                    if len(pages) >= MAX_PAGES:
                        raise ValueError("Tổng số trang vượt 20; cần tạo lại tác vụ với ít trang hơn.")
                    index = len(pages)
                    retained = previous.get((file, source_page))
                    if retained is not None:
                        if image is not None:
                            image.close()
                        retained["index"] = index
                        pages.append(retained)
                        continue
                    page = {"index": index, "original_text": "", "edited_text": "",
                            "confirmed": False, "error": error, "file": file, "source_page": source_page}
                    if image is not None:
                        try:
                            preview = root / f"page-{uuid4().hex}.png"
                            image.save(preview)
                            preview.chmod(0o600)
                            page["image"] = preview.name
                            page["original_text"] = recognize(image, executable)
                            page["edited_text"] = page["original_text"]
                            if not page["original_text"].strip():
                                page["error"] = "OCR không nhận dạng được chữ; cần thay ảnh rõ hơn."
                        except subprocess.TimeoutExpired:
                            page["error"] = "OCR quá thời gian 90 giây."
                        except Exception:
                            page["error"] = "OCR không đọc được trang; cần thử lại hoặc thay file."
                    pages.append(page)
                    content.update(pages=pages, completed=len(pages), total=None)
                    persist(content)
                finally:
                    if image is not None:
                        image.close()
                if len(pages) >= MAX_PAGES:
                    raise ValueError("Tổng số trang vượt 20; cần tạo lại tác vụ với ít trang hơn.")
                index = len(pages)
                retained = previous.get((file, source_page))
                if retained is not None:
                    if image is not None:
                        image.close()
                    retained["index"] = index
                    pages.append(retained)
                    continue
                page = {"index": index, "original_text": "", "edited_text": "",
                        "confirmed": False, "error": error, "file": file, "source_page": source_page}
                if image is not None:
                    try:
                        preview = root / f"page-{uuid4().hex}.png"
                        image.save(preview)
                        preview.chmod(0o600)
                        page["image"] = preview.name
                        page["original_text"] = recognize(image, executable)
                        page["edited_text"] = page["original_text"]
                        if not page["original_text"].strip():
                            page["error"] = "OCR không nhận dạng được chữ; cần thay ảnh rõ hơn."
                    except subprocess.TimeoutExpired:
                        page["error"] = "OCR quá thời gian 90 giây."
                    except Exception:
                        page["error"] = "OCR không đọc được trang; cần thử lại hoặc thay file."
                    finally:
                        image.close()
                pages.append(page)
                content.update(pages=pages, completed=len(pages), total=None)
                persist(content)
        except Exception as error:
            content.setdefault("errors", []).append(str(error) if isinstance(error, ValueError)
                                                     else "File hỏng hoặc không giải mã được.")
            persist(content)
    content.update(pages=pages, total=len(pages), completed=len(pages))
    return "partial_failed" if content.get("errors") or any(p["error"] for p in pages) else "needs_review"
