"""Local Desktop CLI for layout-first exam OCR + optional ONNX/Gemini extraction -> schema-valid JSON draft.

Run heavy layout/math OCR on a local Desktop machine (0 VPS RAM impact), then upload the
resulting `exam-draft.json` into `/admin/crawl` ("Nạp bản nháp JSON") to preview & publish.

Examples:
    uv run --locked python -m worker.local_import --exam page1.png page2.png --answers ans.png --subject math --code 101 --out exam-draft.json
    uv run --locked python -m worker.local_import --exam exam.pdf --subject math --offline --out exam-draft.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Callable

from PIL import Image

from .exam_builder import (
    _analyze_blobs_layered,
    _extract_pages_from_bytes,
    _parse_answer_blobs,
    build_exam_package,
    normalize_subject_key,
    summarize_imported_draft_package,
)
from .layout_ocr import local_ocr_capabilities
from .parser import CODE, split_bundled_pages


def _load_optional_local_recognizers() -> tuple[Callable[[Image.Image], str] | None, Callable[[Image.Image], str] | None, list[str]]:
    """Load optional VietOCR / RapidLaTeXOCR recognizers if installed locally (never required on VPS)."""
    notes: list[str] = []
    line_rec: Callable[[Image.Image], str] | None = None
    math_rec: Callable[[Image.Image], str] | None = None

    try:
        from vietocr.tool.config import Cfg
        from vietocr.tool.predictor import Predictor

        cfg = Cfg.load_config_from_name("vgg_seq2seq")
        cfg["device"] = "cpu"
        cfg["predictor"]["beamsearch"] = False
        predictor = Predictor(cfg)
        line_rec = lambda crop: str(predictor.predict(crop) or "")
        notes.append("Đang dùng VietOCR (vgg_seq2seq, CPU) cho nhận diện tiếng Việt.")
    except Exception:
        pass

    try:
        from rapid_latex_ocr import LatexOCR

        math_model = LatexOCR()

        def _predict_math(crop: Image.Image) -> str:
            res = math_model(crop)
            return str(res[0] if isinstance(res, tuple) else res or "")

        math_rec = _predict_math
        notes.append("Đang dùng RapidLaTeXOCR (ONNX) cho dòng công thức Toán 2D chọn lọc.")
    except Exception:
        pass

    return line_rec, math_rec, notes


def run_local_import(
    exam_paths: list[Path],
    answer_paths: list[Path] | None = None,
    *,
    title: str = "",
    subject: str = "math",
    exam_code: str = "",
    duration_seconds: int | None = None,
    offline: bool = False,
    use_optional_onnx: bool = True,
) -> dict:
    """Analyze local exam & answer files and return a schema-validated preview/draft bundle."""
    if not exam_paths:
        raise ValueError("Cần chỉ định ít nhất 1 file đề thi (--exam).")
    resolved_subject = normalize_subject_key(subject)
    exam_blobs = [p.read_bytes() for p in exam_paths]
    answer_blobs = [p.read_bytes() for p in (answer_paths or [])]
    digest = hashlib.sha256(b"".join(hashlib.sha256(b).digest() for b in exam_blobs + answer_blobs)).hexdigest()

    if not offline:
        result = _analyze_blobs_layered(
            exam_blobs,
            answer_blobs,
            title=title,
            subject=resolved_subject,
            exam_code=exam_code,
            source_id="local-cli-import",
            source_url="https://testtap.io.vn/admin/crawl",
            original_sha256=digest,
            duration_seconds=duration_seconds,
        )
        # Re-validate output package against contracts/schemas/exam-import.schema.json.
        summarize_imported_draft_package(result["package"])
        return result

    line_rec = None
    math_rec = None
    onnx_notes: list[str] = []
    if use_optional_onnx:
        line_rec, math_rec, onnx_notes = _load_optional_local_recognizers()

    exam_pages = _extract_pages_from_bytes(
        exam_blobs,
        is_answer=False,
        keep_images=False,
        subject=resolved_subject,
        line_recognizer=line_rec,
        math_recognizer=math_rec,
    )
    detected_code = exam_code.strip()
    if not detected_code:
        found = CODE.findall("\n".join(p.get("text") or "" for p in exam_pages))
        detected_code = found[0] if found else ""
    answer_pages, pre_parsed, ans_warns, _ = _parse_answer_blobs(
        answer_blobs,
        detected_code=detected_code,
        use_gemini=False,
    )
    if not answer_pages and not pre_parsed:
        split_exam, split_ans = split_bundled_pages(exam_pages)
        if split_exam and split_ans:
            exam_pages, answer_pages = split_exam, split_ans

    if any(p.get("ocr_engine") == "pix2text_ocr" for p in exam_pages):
        extractor_name = "pix2text_ocr"
    elif any(p.get("ocr_engine") == "local_onnx" for p in exam_pages):
        extractor_name = "local_onnx_ocr"
    elif any(p.get("used_ocr") for p in exam_pages):
        extractor_name = "tesseract_ocr"
    else:
        extractor_name = "pdf_text_direct"

    result = build_exam_package(
        exam_pages,
        answer_pages,
        title=title,
        subject=resolved_subject,
        exam_code=exam_code,
        source_id="local-cli-import",
        source_url="https://testtap.io.vn/admin/crawl",
        original_sha256=digest,
        duration_seconds=duration_seconds,
        pre_parsed_answers=pre_parsed,
        extractor=extractor_name,
        vision_api_calls=0,
        vision_ai_configured=bool((os.environ.get("GEMINI_API_KEY") or "").strip()),
        fallback_reason="Chế độ chạy offline local (--offline, 0 RPD)." if extractor_name != "pdf_text_direct" else "",
    )
    result["warnings"] = onnx_notes + ans_warns + result["warnings"]
    summarize_imported_draft_package(result["package"])
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="TestTap Local Layout/OCR Importer — xuất bản nháp JSON để nạp vào /admin/crawl.",
    )
    parser.add_argument("--exam", nargs="+", default=[], help="Danh sách file đề thi (DOCX/PDF/PNG/JPEG/WebP).")
    parser.add_argument("--answers", nargs="*", default=[], help="Danh sách file bảng đáp án (tuỳ chọn).")
    parser.add_argument("--subject", default="math", help="Môn học: math, english, physics, chemistry, biology, history, geography.")
    parser.add_argument("--title", default="", help="Tiêu đề đề thi (tuỳ chọn).")
    parser.add_argument("--code", default="", help="Mã đề (tuỳ chọn).")
    parser.add_argument("--minutes", type=int, default=None, help="Thời gian làm bài (phút).")
    parser.add_argument("--offline", action="store_true", help="Ép chạy hoàn toàn offline (0 API, dùng layout OCR cục bộ).")
    parser.add_argument("--no-onnx", action="store_true", help="Không dùng bộ nhận diện ONNX tùy chọn (VietOCR/RapidLaTeXOCR).")
    parser.add_argument("--out", default="", help="Đường dẫn file JSON đầu ra (vd: exam-draft.json).")
    parser.add_argument("--capabilities", action="store_true", help="Chỉ in năng lực OCR cài trên máy rồi thoát.")
    args = parser.parse_args(argv)

    if args.capabilities:
        print(json.dumps(local_ocr_capabilities(), ensure_ascii=False, indent=2))
        return 0
    if not args.exam or not args.out:
        parser.error("Cần truyền cả --exam và --out (trừ khi chỉ xem --capabilities).")

    exam_paths = [Path(p) for p in args.exam]
    answer_paths = [Path(p) for p in args.answers]
    duration_seconds = args.minutes * 60 if args.minutes else None
    result = run_local_import(
        exam_paths,
        answer_paths,
        title=args.title,
        subject=args.subject,
        exam_code=args.code,
        duration_seconds=duration_seconds,
        offline=args.offline,
        use_optional_onnx=not args.no_onnx,
    )
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result["package"], ensure_ascii=False, indent=2), encoding="utf-8")

    summary = result["summary"]
    print(f"Đã ghi bản nháp chuẩn schema: {out_path}")
    print(
        f"Nguồn trích xuất: {summary.get('extractor')} | "
        f"Số câu: {summary.get('question_count')} | "
        f"Đáp án: {summary.get('answered_count')} | "
        f"Nghi lỗi OCR: {len(summary.get('ocr_suspect_questions') or [])}"
    )
    if summary.get("fallback_reason"):
        print(f"Lý do fallback: {summary['fallback_reason']}")
    for warn in result.get("warnings") or []:
        print(f"[Cảnh báo] {warn}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
