"""Optional batched Gemini Vision extractor for photographed / 2D-math THPT exams.

Security, integrity & quota design:
- Reads GEMINI_API_KEY exclusively from server environment variables; never logs keys.
- Sends key via `x-goog-api-key` header (never in URL query string).
- Batches exam pages (default 2 pages/request -> 2-3 RPD per exam) with thinking disabled
  on gemini-2.5-* models to avoid output truncation and timeouts on dense STEM pages.
- Never retries on HTTP 429 (quota exhaustion) so it never burns RPD or interferes with other quota buckets.
- Reconstructs genuine visual diagrams (graphs, variation tables, geometry, circuits) as clean
  standalone vector SVGs instead of cropping raw exam photos (preventing circled-answer leakage).
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import xml.etree.ElementTree as ET
from typing import Callable

import httpx
from PIL import Image

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_BATCH_PAGES = 2
MAX_BATCHES = 10
MAX_IMAGE_WIDTH = 1600
MAX_SVG_BYTES = 512 * 1024
GEMINI_ENDPOINT_TEMPLATE = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_HREF = "{http://www.w3.org/1999/xlink}href"
ALLOWED_SVG_TAGS = {
    "svg", "g", "path", "line", "polyline", "polygon", "rect", "circle",
    "ellipse", "text", "tspan", "defs", "marker", "clipPath",
    "linearGradient", "radialGradient", "stop", "title", "desc", "use",
}
SVG_DRAW_PRIMITIVES = {"path", "line", "polyline", "polygon", "rect", "circle", "ellipse"}
FORBIDDEN_SVG_TAGS = {"script", "foreignobject", "iframe", "object", "embed", "image", "style"}
ALLOWED_SVG_ATTRS = {
    "xmlns", "viewBox", "width", "height", "x", "y", "x1", "y1", "x2", "y2",
    "cx", "cy", "r", "rx", "ry", "d", "points", "fill", "fill-opacity",
    "fill-rule", "stroke", "stroke-width", "stroke-dasharray", "stroke-linecap",
    "stroke-linejoin", "stroke-opacity", "opacity", "transform", "id", "class",
    "font-family", "font-size", "font-weight", "font-style", "text-anchor",
    "dominant-baseline", "dx", "dy", "letter-spacing", "marker-end",
    "marker-start", "marker-mid", "markerWidth", "markerHeight", "refX", "refY",
    "orient", "clip-path", "offset", "stop-color", "stop-opacity",
    "gradientUnits", "spreadMethod", "preserveAspectRatio", "aria-label",
    "role", "href",
}
UNSAFE_XML_PATTERN = re.compile(r"<!(?:DOCTYPE|ENTITY)|<\?xml-stylesheet", re.I)
UNSAFE_VALUE_PATTERN = re.compile(r"(?:javascript:|data:|vbscript:|expression\s*\(|url\s*\(\s*['\"]?https?:)", re.I)
LEAKED_OPTIONS_RE = re.compile(r"(?:\bA\s*[.)].*\bB\s*[.)].*\bC\s*[.)])", re.S)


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


def _repair_latex_control_chars(text: str) -> str:
    """Repair JSON control characters caused by single-escaped LaTeX tokens (e.g. \\frac, \\times, \\begin)."""
    if not text:
        return text
    out = text
    out = re.sub(r"\x0c(?=(?:rac|orall|lat|rown)\b)", r"\\f", out)
    out = re.sub(r"\x08(?=(?:egin|eta|ig|inom|ar|oldsymbol|ot)\b)", r"\\b", out)
    out = re.sub(r"\t(?=(?:ext|imes|heta|an|o|au|riangle|op|ilde)\b)", r"\\t", out)
    out = re.sub(r"\r(?=(?:ight|ho|angle|ceil|floor)\b)", r"\\r", out)
    return out


def _parse_json_payload(raw_text: str) -> dict:
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.I)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        # Recover common LLM JSON mistake: unescaped LaTeX backslashes like \(, \mathbb, \infty, \sqrt.
        repaired = re.sub(r'(?<!\\)\\(?!["\\/bfnrtu])', r"\\\\", cleaned)
        try:
            data = json.loads(repaired)
        except json.JSONDecodeError as err:
            raise GeminiVisionError(f"Gemini trả về JSON không hợp lệ ({err.msg}).") from err
    if not isinstance(data, dict):
        raise GeminiVisionError("Gemini trả về JSON không đúng dạng object.")
    return data


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _parse_svg_dim(value: str | None) -> int | None:
    if not value:
        return None
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:px)?\s*", value)
    if not m:
        return None
    parsed = int(round(float(m.group(1))))
    return parsed if 20 <= parsed <= 2000 else None


def clean_reconstructed_svg(raw_svg: str | None) -> tuple[str, int, int] | None:
    """Validate and sanitize a Gemini-reconstructed standalone SVG figure so it is safe & leak-free."""
    if not raw_svg or not isinstance(raw_svg, str):
        return None
    raw = raw_svg.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:svg|xml)?\s*", "", raw, flags=re.I)
        raw = re.sub(r"\s*```$", "", raw).strip()
    if not raw or "<svg" not in raw.lower() or len(raw.encode("utf-8")) > MAX_SVG_BYTES:
        return None
    if UNSAFE_XML_PATTERN.search(raw):
        return None
    # Trim any stray prose before <svg or after </svg>.
    start = raw.lower().find("<svg")
    end = raw.lower().rfind("</svg>")
    if start < 0 or end < 0 or end <= start:
        return None
    raw = raw[start : end + 6]
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return None
    if _local_tag(root.tag) != "svg":
        return None

    ET.register_namespace("", SVG_NS)
    has_primitive = False
    collected_text: list[str] = []

    def sanitize_el(el: ET.Element) -> bool:
        nonlocal has_primitive
        name = _local_tag(el.tag)
        if name.lower() in FORBIDDEN_SVG_TAGS:
            return False
        if name not in ALLOWED_SVG_TAGS:
            return False
        if name in SVG_DRAW_PRIMITIVES:
            has_primitive = True
        if el.text and el.text.strip():
            collected_text.append(el.text.strip())
        el.tag = f"{{{SVG_NS}}}{name}"
        cleaned_attrs: dict[str, str] = {}
        for k, v in list(el.attrib.items()):
            if k == XLINK_HREF:
                local_k = "href"
            elif "}" in k:
                continue
            else:
                local_k = k
            if local_k.lower().startswith("on") or local_k not in ALLOWED_SVG_ATTRS:
                continue
            if UNSAFE_VALUE_PATTERN.search(v):
                continue
            if local_k == "href" and not v.startswith("#"):
                continue
            cleaned_attrs[local_k] = v
        el.attrib.clear()
        el.attrib.update(cleaned_attrs)
        for child in list(el):
            if not sanitize_el(child):
                el.remove(child)
        return True

    if not sanitize_el(root) or not has_primitive:
        return None

    # Reject any SVG that accidentally embeds multiple-choice answer text (A. ... B. ... C. ...).
    joined_text = " ".join(collected_text)
    if LEAKED_OPTIONS_RE.search(joined_text):
        return None

    width = _parse_svg_dim(root.attrib.get("width"))
    height = _parse_svg_dim(root.attrib.get("height"))
    vb = root.attrib.get("viewBox", "")
    vb_parts = re.findall(r"-?\d+(?:\.\d+)?", vb)
    if len(vb_parts) == 4:
        vb_w = int(round(float(vb_parts[2])))
        vb_h = int(round(float(vb_parts[3])))
        if width is None and 20 <= vb_w <= 2000:
            width = vb_w
        if height is None and 20 <= vb_h <= 2000:
            height = vb_h
    width = width or 420
    height = height or 260
    if "viewBox" not in root.attrib:
        root.attrib["viewBox"] = f"0 0 {width} {height}"
    root.attrib["width"] = str(width)
    root.attrib["height"] = str(height)

    serialized = ET.tostring(root, encoding="unicode", xml_declaration=False)
    if len(serialized.encode("utf-8")) > MAX_SVG_BYTES:
        return None
    return serialized, width, height


def _format_api_error(response: httpx.Response, api_key: str) -> str:
    detail = ""
    try:
        err_obj = (response.json() or {}).get("error") or {}
        status = str(err_obj.get("status") or "").strip()
        msg = str(err_obj.get("message") or "").strip()
        if api_key:
            msg = msg.replace(api_key, "[REDACTED]")
        parts = [p for p in (status, msg[:140]) if p]
        if parts:
            detail = ": " + " — ".join(parts)
    except Exception:
        pass
    return f"HTTP {response.status_code}{detail}"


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

    gen_cfg: dict = {
        "temperature": 0.0,
        "maxOutputTokens": 16384,
        "responseMimeType": "application/json",
    }
    if model.startswith("gemini-2.5"):
        gen_cfg["thinkingConfig"] = {"thinkingBudget": 0}

    payload = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": gen_cfg,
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
        raise GeminiVisionError(
            f"GEMINI_API_KEY không hợp lệ hoặc không có quyền truy cập model '{model}' ({_format_api_error(response, api_key)})."
        )
    if response.status_code >= 400:
        raise GeminiVisionError(f"Gemini Vision trả về lỗi {_format_api_error(response, api_key)}.")

    body = response.json()
    candidates = body.get("candidates") or []
    if not candidates:
        raise GeminiVisionError("Gemini Vision không trả về kết quả.")
    finish_reason = str(candidates[0].get("finishReason") or "").upper()
    content = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    if not text.strip():
        raise GeminiVisionError(f"Gemini Vision trả về nội dung rỗng (finishReason={finish_reason or 'UNKNOWN'}).")
    if finish_reason == "MAX_TOKENS":
        raise GeminiVisionError("Gemini Vision bị cắt ngắn phản hồi (MAX_TOKENS); hãy giảm GEMINI_OCR_BATCH_PAGES.")
    return _parse_json_payload(text)


def _exam_prompt(subject: str, batch_page_count: int) -> str:
    return (
        "Bạn là hệ thống số hóa đề thi trắc nghiệm THPT Việt Nam (cấu trúc 1 đáp án A/B/C/D trước 2025).\n"
        f"Môn học: {subject}. Lô này gồm {batch_page_count} trang ảnh đề thi theo đúng thứ tự [Trang 1]..[Trang {batch_page_count}].\n\n"
        "QUY TẮC BẮT BUỘC:\n"
        "1. Đọc CHÍNH XÁC từng câu hỏi IN trong đề và giữ nguyên số thứ tự câu gốc (ví dụ 'Câu 16' -> number=16, TUYỆT ĐỐI không tự đánh lại số).\n"
        "2. BỎ QUA HOÀN TOÀN mọi nét bút chì/bút bi viết tay của thí sinh: nét khoanh tròn đáp án A/B/C/D, số nháp bên lề (ví dụ '64'), dấu gạch chéo.\n"
        "3. Mọi công thức Toán/Lý/Hóa/Sinh (phân số, lũy thừa, căn thức, tích phân, khoảng vô cực, ký hiệu tập hợp, phương trình hóa học) BẮT BUỘC viết bằng LaTeX hợp lệ cho KaTeX nằm trong dấu \\(...\\) và ESCAPE dấu gạch chéo kép trong JSON (\\\\). Ví dụ: \\\\(y' = \\\\frac{4^{x+1}}{x+1}\\\\), \\\\(y = (x - 1)^{\\\\frac{3}{2}}\\\\), \\\\(\\\\forall x \\\\in \\\\mathbb{R}\\\\), \\\\((-\\\\infty; +\\\\infty)\\\\).\n"
        "4. Tách chính xác 4 phương án A, B, C, D (chỉ nội dung phương án, KHÔNG lặp chữ 'A.'/'B.' ở đầu text).\n"
        "5. HÌNH MINH HỌA SẠCH (TUYỆT ĐỐI KHÔNG CẮT ẢNH ĐỀ GỐC): Nếu câu hỏi thực sự có hình vẽ IN đi kèm (đồ thị hàm số, bảng biến thiên, hình không gian/hình phẳng, mạch điện, biểu đồ, bảng số liệu, sơ đồ, phả hệ), đặt has_figure=true, chọn figure_kind trong ['graph','table','circuit','structure','figure'], và VẼ LẠI hình minh họa đó thành mã SVG vector sạch trong trường figure_svg (<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 420 260\" width=\"420\" height=\"260\">...</svg>) với nền trắng, chỉ dùng thẻ <svg>,<g>,<path>,<line>,<polyline>,<polygon>,<rect>,<circle>,<ellipse>,<text>,<tspan>,<defs>,<marker>. TUYỆT ĐỐI KHÔNG đưa đề bài, KHÔNG đưa phương án A/B/C/D, KHÔNG vẽ nét bút chì/khoanh tròn của thí sinh vào SVG. Nếu câu hỏi chỉ là chữ & công thức (không có hình vẽ riêng), đặt has_figure=false và figure_svg=null.\n"
        "6. Với môn Tiếng Anh có đoạn đọc (Read the following...), điền vào mảng passages với start_question và end_question.\n"
        "7. Nếu đọc được mã đề (ví dụ 'Mã đề 102', 'Mã đề 401'), ghi vào exam_code.\n\n"
        "Trả về DUY NHẤT JSON hợp lệ theo cấu trúc:\n"
        "{\n"
        '  "exam_code": "string hoặc rỗng",\n'
        '  "passages": [{"text": "...", "start_question": 1, "end_question": 6, "page_index": 1}],\n'
        '  "questions": [\n'
        "    {\n"
        '      "number": 16,\n'
        '      "page_index": 1,\n'
        '      "stem": "Trên khoảng \\\\((-\\\\infty; +\\\\infty)\\\\), đạo hàm của hàm số \\\\(y = 4^x\\\\) là",\n'
        '      "options": {"A": "\\\\(y\' = \\\\frac{4^{x+1}}{x+1}\\\\)", "B": "\\\\(y\' = \\\\frac{4^x}{\\\\ln 4}\\\\)", "C": "\\\\(y\' = x4^{x-1}\\\\)", "D": "\\\\(y\' = 4^x \\\\ln 4\\\\)"},\n'
        '      "has_figure": false,\n'
        '      "figure_kind": "figure",\n'
        '      "figure_svg": null\n'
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
    """Extract structured questions, LaTeX formulas, passages, and clean vector SVGs via batched Gemini Vision calls."""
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
            text = _repair_latex_control_chars(str(p.get("text") or "").strip())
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
            stem = _repair_latex_control_chars(str(q.get("stem") or "").strip())
            raw_opts = q.get("options") or {}
            options: list[dict] = []
            if isinstance(raw_opts, dict):
                for letter in "ABCD":
                    val = _repair_latex_control_chars(str(raw_opts.get(letter) or "").strip())
                    val = re.sub(rf"^{letter}\s*[.)]\s*", "", val).strip()
                    options.append({"id": letter, "text": val or f"[Kiểm tra phương án {letter}]"})
            elif isinstance(raw_opts, list):
                by_id = {}
                for item in raw_opts:
                    if isinstance(item, dict) and str(item.get("id", "")).upper() in {"A", "B", "C", "D"}:
                        by_id[str(item["id"]).upper()] = _repair_latex_control_chars(str(item.get("text") or "").strip())
                for letter in "ABCD":
                    options.append({"id": letter, "text": by_id.get(letter) or f"[Kiểm tra phương án {letter}]"})
            else:
                options = [{"id": letter, "text": f"[Kiểm tra phương án {letter}]"} for letter in "ABCD"]

            try:
                rel_pg = int(q.get("page_index") or 1)
            except (TypeError, ValueError):
                rel_pg = 1
            abs_page = page_offset + max(1, min(len(batch), rel_pg))

            cleaned_svg = clean_reconstructed_svg(q.get("figure_svg"))
            svg_text, svg_w, svg_h = cleaned_svg if cleaned_svg is not None else (None, None, None)

            kind = str(q.get("figure_kind") or "figure").strip().lower()
            if kind not in {"figure", "graph", "circuit", "structure", "table"}:
                kind = "figure"

            merged_questions[num] = {
                "number": num,
                "page": abs_page,
                "stem": stem or f"Câu {num}",
                "options": options,
                "has_figure": bool(q.get("has_figure")) or svg_text is not None,
                "figure_kind": kind,
                "figure_svg": svg_text,
                "figure_width": svg_w,
                "figure_height": svg_h,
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
