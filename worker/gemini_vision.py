"""Optional batched Gemini Vision extractor for photographed / 2D-math THPT exams.

Security & quota design:
- Reads GEMINI_API_KEY exclusively from server environment variables; never logs keys.
- Sends key via `x-goog-api-key` header (never in URL query string).
- Batches multiple exam pages into a single request (default 4 pages/request -> 1-2 RPD per exam).
- Never retries on HTTP 429 (quota exhaustion) so it never burns RPD or interferes with other quota buckets.
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
from typing import Callable

import httpx
from PIL import Image

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_BATCH_PAGES = 4
MAX_BATCHES = 6
MAX_IMAGE_WIDTH = 1600
GEMINI_ENDPOINT_TEMPLATE = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GeminiVisionError(RuntimeError):
    """Base error for Gemini Vision extraction failures."""


class GeminiQuotaError(GeminiVisionError):
    """Raised on HTTP 429 so callers never retry and immediately fall back."""


def is_gemini_configured() -> bool:
    return bool((os.environ.get("GEMINI_API_KEY") or "").strip())


def gemini_model_name() -> str:
    raw = (os.environ.get("GEMINI_OCR_MODEL") or DEFAULT_GEMINI_MODEL).strip()
    if not re.fullmatch(r"[a-zA-Z0-9._-]{3,64}", raw):
        return DEFAULT_GEMINI_MODEL
    return raw


def _batch_size() -> int:
    raw = (os.environ.get("GEMINI_OCR_BATCH_PAGES") or "").strip()
    try:
        val = int(raw)
        if 1 <= val <= 6:
            return val
    except ValueError:
        pass
    return DEFAULT_BATCH_PAGES


def _encode_page_for_vision(img: Image.Image) -> tuple[str, str]:
    rgb = img.convert("RGB")
    if rgb.width > MAX_IMAGE_WIDTH:
        ratio = MAX_IMAGE_WIDTH / rgb.width
        rgb = rgb.resize((MAX_IMAGE_WIDTH, max(64, int(round(rgb.height * ratio)))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=86, optimize=True)
    return "image/jpeg", base64.b64encode(buf.getvalue()).decode("ascii")


def _parse_json_payload(raw_text: str) -> dict:
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.I)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise GeminiVisionError("Gemini trả về JSON không đúng dạng object.")
    return data


def _call_gemini_json(
    prompt: str,
    images_list: list[Image.Image],
    *,
    api_key: str,
    model: str,
    timeout: float = 90.0,
) -> dict:
    parts: list[dict] = [{"text": prompt}]
    for idx, img in enumerate(images_list, 1):
        mime, b64 = _encode_page_for_vision(img)
        parts.append({"text": f"[Trang {idx} trong lô này]"})
        parts.append({"inline_data": {"mime_type": mime, "data": b64}})

    payload = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
        },
    }
    url = GEMINI_ENDPOINT_TEMPLATE.format(model=model)
    try:
        with httpx.Client(timeout=timeout, trust_env=False) as client:
            response = client.post(
                url,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=payload,
            )
    except httpx.TimeoutException as err:
        raise GeminiVisionError("Gemini Vision phản hồi quá thời gian 90 giây.") from err
    except httpx.HTTPError as err:
        raise GeminiVisionError(f"Không thể kết nối Gemini Vision ({type(err).__name__}).") from err

    if response.status_code == 429:
        raise GeminiQuotaError("Gemini API chạm giới hạn hạn mức (HTTP 429); dừng gọi AI và chuyển sang xử lý nội bộ.")
    if response.status_code in {401, 403}:
        raise GeminiVisionError("GEMINI_API_KEY không hợp lệ hoặc không có quyền truy cập model đã chọn.")
    if response.status_code >= 400:
        raise GeminiVisionError(f"Gemini Vision trả về lỗi HTTP {response.status_code}.")

    body = response.json()
    candidates = body.get("candidates") or []
    if not candidates:
        raise GeminiVisionError("Gemini Vision không trả về kết quả.")
    content = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    if not text.strip():
        raise GeminiVisionError("Gemini Vision trả về nội dung rỗng.")
    return _parse_json_payload(text)


def _exam_prompt(subject: str, batch_page_count: int) -> str:
    return (
        "Bạn là hệ thống số hóa đề thi trắc nghiệm THPT Việt Nam (cấu trúc 1 đáp án A/B/C/D trước 2025).\n"
        f"Môn học: {subject}. Lô này gồm {batch_page_count} trang ảnh đề thi theo đúng thứ tự [Trang 1]..[Trang {batch_page_count}].\n\n"
        "QUY TẮC BẮT BUỘC:\n"
        "1. Đọc CHÍNH XÁC từng câu hỏi IN trong đề và giữ nguyên số thứ tự câu gốc (ví dụ 'Câu 11' -> number=11, TUYỆT ĐỐI không tự đánh lại số).\n"
        "2. BỎ QUA HOÀN TOÀN mọi nét bút chì/bút bi viết tay của thí sinh: nét khoanh tròn đáp án A/B/C/D, nháp phép tính bên lề, dấu gạch chéo.\n"
        "3. Mọi công thức Toán/Lý/Hóa/Sinh (phân số, lũy thừa, căn thức, tích phân, khoảng vô cực, ký hiệu tập hợp, phương trình hóa học) BẮT BUỘC viết bằng LaTeX hợp lệ cho KaTeX nằm trong dấu \\(...\\). Ví dụ: \\(y = (x - 1)^{\\frac{3}{2}}\\), \\(\\forall x \\in \\mathbb{R}\\), \\((-\\infty; +\\infty)\\), \\(\\frac{x-2}{5}\\).\n"
        "4. Tách chính xác 4 phương án A, B, C, D (chỉ nội dung phương án, không lặp chữ 'A.'/'B.' ở đầu text).\n"
        "5. Nếu câu hỏi có HÌNH VẼ IN ĐI KÈM (đồ thị hàm số, bảng biến thiên, hình không gian, mạch điện, biểu đồ, bảng số liệu, sơ đồ, phả hệ), đặt has_figure=true, chọn figure_kind trong ['graph','table','circuit','structure','figure'], và trả về figure_box_1000=[ymin, xmin, ymax, xmax] theo hệ tọa độ 0..1000 trên trang chứa hình đó (CHỈ bao quanh riêng vùng hình vẽ/bảng biến thiên/đồ thị, KHÔNG dính chữ của câu phía trên hoặc câu phía dưới).\n"
        "6. Với môn Tiếng Anh có đoạn đọc (Read the following...), điền vào mảng passages với start_question và end_question.\n"
        "7. Nếu đọc được mã đề (ví dụ 'Mã đề 102', 'Mã đề 401'), ghi vào exam_code.\n\n"
        "Trả về DUY NHẤT JSON theo cấu trúc:\n"
        "{\n"
        '  "exam_code": "string hoặc rỗng",\n'
        '  "passages": [{"text": "...", "start_question": 1, "end_question": 6, "page_index": 1}],\n'
        '  "questions": [\n'
        "    {\n"
        '      "number": 11,\n'
        '      "page_index": 1,\n'
        '      "stem": "Tập xác định của hàm số \\\\(y = (x - 1)^{\\\\frac{3}{2}}\\\\) là",\n'
        '      "options": {"A": "\\\\((-\\\\infty; +\\\\infty)\\\\)", "B": "\\\\((1; +\\\\infty)\\\\)", "C": "\\\\((-\\\\infty; 1)\\\\)", "D": "\\\\((0; +\\\\infty)\\\\)"},\n'
        '      "has_figure": false,\n'
        '      "figure_kind": "figure",\n'
        '      "figure_box_1000": null\n'
        "    }\n"
        "  ]\n"
        "}\n"
    )


def _answer_prompt(exam_code: str, page_count: int) -> str:
    code_hint = (
        f"Ưu tiên trích xuất cột/bảng của Mã đề: {exam_code}."
        if exam_code
        else "Nếu có nhiều mã đề, ưu tiên mã đề đầu tiên rõ ràng nhất và ghi vào exam_code."
    )
    return (
        f"Bạn đang đọc {page_count} ảnh bảng đáp án trắc nghiệm THPT Việt Nam.\n"
        f"{code_hint}\n"
        "Chỉ trích xuất các đáp án chắc chắn thuộc A, B, C, D; KHÔNG tự đoán câu bị mờ hoặc thiếu.\n"
        'Trả về DUY NHẤT JSON: {"exam_code": "...", "answers": {"1": "A", "2": "B"}}\n'
    )


def extract_exam_with_gemini(
    page_images: list[Image.Image],
    *,
    subject: str = "math",
    on_progress: Callable[[str, int], None] | None = None,
    progress_start: int = 35,
    progress_end: int = 82,
    caller: Callable[..., dict] | None = None,
) -> dict:
    """Extract structured questions, LaTeX formulas, passages, and figure boxes via batched Gemini Vision calls."""
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not api_key and caller is None:
        raise GeminiVisionError("Chưa cấu hình GEMINI_API_KEY.")
    model = gemini_model_name()
    batch_sz = _batch_size()
    invoke = caller or _call_gemini_json

    batches = [page_images[i : i + batch_sz] for i in range(0, len(page_images), batch_sz)]
    if len(batches) > MAX_BATCHES:
        raise GeminiVisionError(f"Số trang vượt giới hạn tối đa ({MAX_BATCHES * batch_sz} trang) cho Vision AI.")

    merged_questions: dict[int, dict] = {}
    merged_passages: list[dict] = []
    detected_code = ""
    api_calls = 0

    for b_idx, batch in enumerate(batches):
        if on_progress is not None:
            pct = progress_start + int((b_idx / max(1, len(batches))) * (progress_end - progress_start))
            on_progress(f"Đang phân tích đề bằng Gemini Vision (lô {b_idx + 1}/{len(batches)})…", pct)
        data = invoke(_exam_prompt(subject, len(batch)), batch, api_key=api_key, model=model)
        api_calls += 1
        page_offset = b_idx * batch_sz

        if not detected_code and isinstance(data.get("exam_code"), str) and data["exam_code"].strip():
            detected_code = data["exam_code"].strip()

        for p in data.get("passages") or []:
            if not isinstance(p, dict):
                continue
            text = str(p.get("text") or "").strip()
            if len(text) < 20:
                continue
            try:
                sq = int(p.get("start_question") or 0)
                eq = int(p.get("end_question") or 0)
                pg = page_offset + max(1, min(len(batch), int(p.get("page_index") or 1)))
            except (TypeError, ValueError):
                continue
            if 1 <= sq <= eq <= 200:
                merged_passages.append({
                    "text": text,
                    "start_question": sq,
                    "end_question": eq,
                    "page": pg,
                })

        for q in data.get("questions") or []:
            if not isinstance(q, dict):
                continue
            try:
                num = int(q.get("number"))
            except (TypeError, ValueError):
                continue
            if not (1 <= num <= 200) or num in merged_questions:
                continue
            stem = str(q.get("stem") or "").strip()
            raw_opts = q.get("options") or {}
            options: list[dict] = []
            if isinstance(raw_opts, dict):
                for letter in "ABCD":
                    val = str(raw_opts.get(letter) or "").strip()
                    val = re.sub(rf"^{letter}\s*[.)]\s*", "", val).strip()
                    options.append({"id": letter, "text": val or f"[Kiểm tra phương án {letter}]"})
            elif isinstance(raw_opts, list):
                by_id = {}
                for item in raw_opts:
                    if isinstance(item, dict) and str(item.get("id", "")).upper() in {"A", "B", "C", "D"}:
                        by_id[str(item["id"]).upper()] = str(item.get("text") or "").strip()
                for letter in "ABCD":
                    options.append({"id": letter, "text": by_id.get(letter) or f"[Kiểm tra phương án {letter}]"})
            else:
                options = [{"id": letter, "text": f"[Kiểm tra phương án {letter}]"} for letter in "ABCD"]

            try:
                rel_pg = int(q.get("page_index") or 1)
            except (TypeError, ValueError):
                rel_pg = 1
            abs_page = page_offset + max(1, min(len(batch), rel_pg))

            box = q.get("figure_box_1000")
            valid_box = None
            if (
                isinstance(box, (list, tuple))
                and len(box) == 4
                and all(isinstance(v, (int, float)) for v in box)
            ):
                y0, x0, y1, x1 = [int(round(v)) for v in box]
                if 0 <= y0 < y1 <= 1000 and 0 <= x0 < x1 <= 1000 and (y1 - y0) >= 20 and (x1 - x0) >= 30:
                    valid_box = [y0, x0, y1, x1]

            kind = str(q.get("figure_kind") or "figure").strip().lower()
            if kind not in {"figure", "graph", "circuit", "structure", "table"}:
                kind = "figure"

            merged_questions[num] = {
                "number": num,
                "page": abs_page,
                "stem": stem or f"Câu {num}",
                "options": options,
                "has_figure": bool(q.get("has_figure")) or valid_box is not None,
                "figure_kind": kind,
                "figure_box_1000": valid_box,
            }

    if not merged_questions:
        raise GeminiVisionError("Gemini Vision không trích xuất được câu hỏi nào từ ảnh đề thi.")

    return {
        "exam_code": detected_code,
        "passages": merged_passages,
        "questions": [merged_questions[n] for n in sorted(merged_questions)],
        "model": model,
        "api_calls": api_calls,
    }


def extract_answers_with_gemini(
    answer_images: list[Image.Image],
    *,
    exam_code: str = "",
    caller: Callable[..., dict] | None = None,
) -> tuple[dict[int, str], str, int]:
    """Extract {question_num: 'A'..'D'} from answer-key images in 1 batched Gemini Vision call."""
    if not answer_images:
        return {}, "", 0
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not api_key and caller is None:
        raise GeminiVisionError("Chưa cấu hình GEMINI_API_KEY.")
    model = gemini_model_name()
    invoke = caller or _call_gemini_json
    batch = answer_images[:4]
    data = invoke(_answer_prompt(exam_code, len(batch)), batch, api_key=api_key, model=model)
    answers: dict[int, str] = {}
    raw_answers = data.get("answers") or {}
    if isinstance(raw_answers, dict):
        for k, v in raw_answers.items():
            try:
                num = int(str(k).strip())
            except ValueError:
                continue
            ch = str(v or "").strip().upper()
            if 1 <= num <= 200 and ch in {"A", "B", "C", "D"}:
                answers[num] = ch
    detected_code = str(data.get("exam_code") or "").strip()
    return answers, detected_code, 1
