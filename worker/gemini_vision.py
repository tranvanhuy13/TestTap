"""Optional batched Gemini Vision extractor for photographed / 2D-math THPT exams.

Security, accuracy, integrity & quota design:
- Reads GEMINI_API_KEY exclusively from server environment variables; never logs keys.
- Sends key via `x-goog-api-key` header (never in URL query string).
- Cleans skewed pages & colored student pen circles before encoding at crisp high resolution
  (up to 2200px, JPEG q=95 with 4:4:4 subsampling=0) so exponents, subscripts, minus signs,
  and Vietnamese diacritics remain sharp.
- Splits extraction into 2 clean phases with Gemini `responseSchema` Structured Outputs:
    Phase 1: Structured text, KaTeX LaTeX, passages, and `has_figure` flags (compact JSON).
    Phase 2: Standalone clean vector SVG reconstruction ONLY for questions with `has_figure=true`
             (never cropping raw exam photos to prevent circled-answer leakage).
- Model waterfall (Layer 2.5): never retries HTTP 429 on the same model; instead advances once
  to the next separate-quota fallback model (default: gemini-2.5-flash -> gemini-2.5-flash-lite).
- Resilient batching: if a multi-page batch fails with non-quota errors (e.g. MAX_TOKENS or
  invalid JSON), splits into single pages so good pages are preserved instead of discarding the
  whole exam back to local OCR.
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import xml.etree.ElementTree as ET
from typing import Any, Callable

import httpx
from PIL import Image

from .layout_ocr import preprocess_for_vision

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_FALLBACK_MODELS = ("gemini-2.5-flash-lite",)
DEFAULT_BATCH_PAGES = 2
STEM_DEFAULT_BATCH_PAGES = 1
MAX_BATCHES = 20
MAX_IMAGE_WIDTH = 2200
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
STEM_SUBJECTS = {"math", "physics", "chemistry", "biology"}

EXAM_PHASE1_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "exam_code": {"type": "STRING"},
        "passages": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "text": {"type": "STRING"},
                    "start_question": {"type": "INTEGER"},
                    "end_question": {"type": "INTEGER"},
                    "page_index": {"type": "INTEGER"},
                },
                "required": ["text", "start_question", "end_question", "page_index"],
            },
        },
        "questions": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "number": {"type": "INTEGER"},
                    "page_index": {"type": "INTEGER"},
                    "stem": {"type": "STRING"},
                    "options": {
                        "type": "OBJECT",
                        "properties": {
                            "A": {"type": "STRING"},
                            "B": {"type": "STRING"},
                            "C": {"type": "STRING"},
                            "D": {"type": "STRING"},
                        },
                        "required": ["A", "B", "C", "D"],
                    },
                    "has_figure": {"type": "BOOLEAN"},
                    "figure_kind": {
                        "type": "STRING",
                        "enum": ["figure", "graph", "circuit", "structure", "table"],
                    },
                },
                "required": ["number", "page_index", "stem", "options", "has_figure"],
            },
        },
    },
    "required": ["exam_code", "passages", "questions"],
}

FIGURE_SVG_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "figures": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "number": {"type": "INTEGER"},
                    "figure_kind": {
                        "type": "STRING",
                        "enum": ["figure", "graph", "circuit", "structure", "table"],
                    },
                    "figure_svg": {"type": "STRING"},
                },
                "required": ["number", "figure_svg"],
            },
        },
    },
    "required": ["figures"],
}

ANSWER_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "exam_code": {"type": "STRING"},
        "answers": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "number": {"type": "INTEGER"},
                    "choice": {"type": "STRING", "enum": ["A", "B", "C", "D"]},
                },
                "required": ["number", "choice"],
            },
        },
    },
    "required": ["exam_code", "answers"],
}


class GeminiVisionError(RuntimeError):
    """Base error for Gemini Vision extraction failures."""


class GeminiQuotaError(GeminiVisionError):
    """Raised on HTTP 429 so callers never retry the same model."""


def is_gemini_configured() -> bool:
    return bool((os.environ.get("GEMINI_API_KEY") or "").strip())


def _is_valid_model_name(name: str) -> bool:
    return bool(re.fullmatch(r"[a-zA-Z0-9._-]{3,64}", name or ""))


def gemini_model_name() -> str:
    raw = (os.environ.get("GEMINI_OCR_MODEL") or DEFAULT_GEMINI_MODEL).strip()
    return raw if _is_valid_model_name(raw) else DEFAULT_GEMINI_MODEL


def gemini_model_waterfall() -> list[str]:
    """Return ordered list of distinct models: primary first, then separate-quota fallback models."""
    primary = gemini_model_name()
    raw_fallbacks = os.environ.get("GEMINI_OCR_FALLBACK_MODELS")
    if raw_fallbacks is None:
        candidates = [primary, *DEFAULT_FALLBACK_MODELS]
    else:
        parsed = [m.strip() for m in raw_fallbacks.split(",") if m.strip()]
        candidates = [primary, *parsed]
    ordered: list[str] = []
    for name in candidates:
        if _is_valid_model_name(name) and name not in ordered:
            ordered.append(name)
    return ordered or [DEFAULT_GEMINI_MODEL]


def _batch_size(*, subject: str = "english") -> int:
    raw = (os.environ.get("GEMINI_OCR_BATCH_PAGES") or "").strip()
    try:
        val = int(raw)
        if 1 <= val <= 6:
            return val
    except ValueError:
        pass
    # Dense 2D-math/STEM pages get 1 page/call by default for higher accuracy and zero MAX_TOKENS truncation.
    return STEM_DEFAULT_BATCH_PAGES if subject in STEM_SUBJECTS else DEFAULT_BATCH_PAGES


def _configured_thinking_budget() -> int:
    raw = (os.environ.get("GEMINI_OCR_THINKING_BUDGET") or "").strip()
    try:
        val = int(raw)
        if 0 <= val <= 4096:
            return val
    except ValueError:
        pass
    return 0


def _encode_page_for_vision(
    img: Image.Image,
    *,
    strip_colored_pen: bool = True,
    max_width: int = MAX_IMAGE_WIDTH,
    lossless: bool = False,
) -> tuple[str, str]:
    """Clean skew/pen marks and encode crisply (JPEG q=95 4:4:4 or lossless PNG) for fine math symbols."""
    cleaned, _meta = preprocess_for_vision(img, strip_colored_pen=strip_colored_pen)
    rgb = cleaned.convert("RGB")
    if rgb.width > max_width:
        ratio = max_width / rgb.width
        rgb = rgb.resize((max_width, max(64, int(round(rgb.height * ratio)))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    if lossless:
        rgb.save(buf, format="PNG", optimize=True)
        return "image/png", base64.b64encode(buf.getvalue()).decode("ascii")
    # subsampling=0 disables 4:2:0 chroma blur, keeping thin superscripts, minus signs, and diacritics crisp.
    rgb.save(buf, format="JPEG", quality=95, subsampling=0, optimize=True)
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
    response_schema: dict[str, Any] | None = None,
    strip_colored_pen: bool = True,
    lossless: bool = False,
    thinking_budget: int | None = None,
) -> dict:
    parts: list[dict] = [{"text": prompt}]
    for idx, img in enumerate(images_list, 1):
        mime, b64 = _encode_page_for_vision(img, strip_colored_pen=strip_colored_pen, lossless=lossless)
        parts.append({"text": f"[Trang {idx} trong lô này]"})
        parts.append({"inline_data": {"mime_type": mime, "data": b64}})

    gen_cfg: dict[str, Any] = {
        "temperature": 0.0,
        "maxOutputTokens": 16384,
        "responseMimeType": "application/json",
    }
    if response_schema is not None:
        gen_cfg["responseSchema"] = response_schema
    if model.startswith("gemini-2.5"):
        budget = _configured_thinking_budget() if thinking_budget is None else int(thinking_budget)
        gen_cfg["thinkingConfig"] = {"thinkingBudget": max(0, budget)}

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
        raise GeminiQuotaError(
            f"Model '{model}' chạm giới hạn hạn mức (HTTP 429)."
        )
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


def _exam_phase1_prompt(subject: str, batch_page_count: int) -> str:
    return (
        "Bạn là hệ thống số hóa đề thi trắc nghiệm THPT Việt Nam (cấu trúc 1 đáp án A/B/C/D trước 2025).\n"
        f"Môn học: {subject}. Lô này gồm {batch_page_count} trang ảnh đề thi theo đúng thứ tự [Trang 1]..[Trang {batch_page_count}].\n\n"
        "QUY TẮC BẮT BUỘC (PHA 1 — CHỈ ĐỌC CHỮ, SỐ & CÔNG THỨC, CHƯA VẼ SVG):\n"
        "1. Đọc CHÍNH XÁC từng câu hỏi IN trong đề và giữ nguyên số thứ tự câu gốc (ví dụ 'Câu 16' -> number=16, TUYỆT ĐỐI không tự đánh lại số).\n"
        "2. KIỂM TRA KỸ MẶT CHỮ, DẤU TIẾNG VIỆT VÀ CON SỐ/BIẾN TOÁN HỌC:\n"
        "   - Phân biệt chính xác chữ biến và chữ số theo ngữ cảnh: ví dụ số phức z (không nhầm thành 2), đơn vị ảo i (không nhầm thành í/1), 6a (không nhầm thành 60), dấu trừ - và dấu +, chỉ số mũ x^2, y^2, z^2, 36a^3, 4a^2.\n"
        "   - BỎ QUA HOÀN TOÀN mọi nét bút chì/bút bi viết tay của thí sinh: nét khoanh tròn đáp án A/B/C/D, số nháp bên lề, dấu gạch chéo.\n"
        "   - KHÔNG đọc chữ/số trên trục tọa độ của hình vẽ/đồ thị làm nội dung đề bài.\n"
        "3. Mọi công thức Toán/Lý/Hóa/Sinh (phân số, lũy thừa, căn thức, tích phân, khoảng vô cực, ký hiệu tập hợp, phương trình hóa học) BẮT BUỘC viết bằng LaTeX hợp lệ cho KaTeX nằm trong dấu \\(...\\). Ví dụ: \\(y' = \\frac{4^{x+1}}{x+1}\\), \\(y = (x - 1)^{\\frac{3}{2}}\\), \\(\\forall x \\in \\mathbb{R}\\), \\((-\\infty; +\\infty)\\).\n"
        "4. Tách chính xác 4 phương án A, B, C, D (chỉ nội dung phương án, KHÔNG lặp chữ 'A.'/'B.' ở đầu text).\n"
        "5. Nếu câu hỏi thực sự có hình vẽ IN đi kèm (đồ thị hàm số, bảng biến thiên, hình không gian/phẳng, mạch điện, biểu đồ, bảng số liệu, sơ đồ, phả hệ), đặt has_figure=true và chọn figure_kind phù hợp trong ['graph','table','circuit','structure','figure']. Nếu câu chỉ có chữ & công thức, đặt has_figure=false.\n"
        "6. Với môn Tiếng Anh có đoạn đọc (Read the following...), điền vào mảng passages với start_question và end_question.\n"
        "7. Nếu đọc được mã đề (ví dụ 'Mã đề 102', 'Mã đề 401'), ghi vào exam_code.\n"
    )


def _figure_phase2_prompt(subject: str, items: list[dict[str, Any]]) -> str:
    bullet_lines = "\n".join(
        f"- Câu {item['number']} (loại {item['figure_kind']}): {item['stem'][:160]}"
        for item in items
    )
    return (
        f"Bạn là hệ thống vẽ lại hình minh họa vector SVG sạch cho đề thi THPT môn {subject}.\n"
        "Từ ảnh trang đề đính kèm, HÃY CHỈ VẼ LẠI hình vẽ IN (đồ thị, bảng biến thiên, hình học, mạch điện, sơ đồ) cho các câu sau:\n"
        f"{bullet_lines}\n\n"
        "QUY TẮC BẮT BUỘC CHO MỖI SVG:\n"
        "1. Nền trắng (#ffffff), thẻ gốc <svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 420 260\" width=\"420\" height=\"260\">...</svg>.\n"
        "2. Chỉ dùng thẻ <svg>,<g>,<path>,<line>,<polyline>,<polygon>,<rect>,<circle>,<ellipse>,<text>,<tspan>,<defs>,<marker>. Không dùng <script>, <style>, <image>.\n"
        "3. Ghi chính xác các mốc tọa độ, nhãn trục, cực trị, giá trị in trên hình gốc.\n"
        "4. TUYỆT ĐỐI KHÔNG đưa đề bài, KHÔNG đưa phương án A/B/C/D, KHÔNG vẽ nét bút chì/khoanh tròn của thí sinh vào SVG.\n"
    )


def _reread_suspect_prompt(subject: str, targets: list[dict[str, Any]]) -> str:
    lines = "\n".join(
        f"- Câu {t['number']} (nghi lỗi: {', '.join(t['reasons'])})"
        for t in targets
    )
    return (
        f"Bạn đang kiểm định lại các câu bị nghi nhận diện sai chữ/số/công thức trong đề thi THPT môn {subject}.\n"
        "Từ ảnh trang đề độ phân giải cao đính kèm, HÃY ĐỌC LẠI CỰC KỲ CHÍNH XÁC CHỈ CÁC CÂU SAU:\n"
        f"{lines}\n\n"
        "Kiểm tra từng ký tự: phân biệt z/2, i/í/1, a/0, dấu trừ/cộng, số mũ, phân số, khoảng vô cực, và bỏ qua hoàn toàn nét khoanh bút của thí sinh.\n"
        "Trả về JSON theo schema câu hỏi chuẩn (chỉ gồm các câu được yêu cầu ở trên)."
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
    )


def _invoke_with_optional_kwargs(
    invoke: Callable[..., dict],
    prompt: str,
    images_list: list[Image.Image],
    *,
    api_key: str,
    model: str,
    response_schema: dict[str, Any] | None = None,
    strip_colored_pen: bool = True,
    lossless: bool = False,
    thinking_budget: int | None = None,
) -> dict:
    """Pass structured-output kwargs to _call_gemini_json while staying compatible with custom test callers."""
    if invoke is _call_gemini_json:
        return _call_gemini_json(
            prompt,
            images_list,
            api_key=api_key,
            model=model,
            response_schema=response_schema,
            strip_colored_pen=strip_colored_pen,
            lossless=lossless,
            thinking_budget=thinking_budget,
        )
    return invoke(prompt, images_list, api_key=api_key, model=model)


def _invoke_with_model_waterfall(
    invoke: Callable[..., dict],
    prompt: str,
    images_list: list[Image.Image],
    *,
    api_key: str,
    models: list[str],
    start_idx: int = 0,
    response_schema: dict[str, Any] | None = None,
    strip_colored_pen: bool = True,
    lossless: bool = False,
    thinking_budget: int | None = None,
) -> tuple[dict, int, str, list[str]]:
    """Call Gemini without retrying HTTP 429 on the same model; advance to next waterfall model instead."""
    notes: list[str] = []
    last_quota_err: GeminiQuotaError | None = None
    for idx in range(start_idx, len(models)):
        model = models[idx]
        try:
            data = _invoke_with_optional_kwargs(
                invoke,
                prompt,
                images_list,
                api_key=api_key,
                model=model,
                response_schema=response_schema,
                strip_colored_pen=strip_colored_pen,
                lossless=lossless,
                thinking_budget=thinking_budget,
            )
            return data, idx, model, notes
        except GeminiQuotaError as err:
            last_quota_err = err
            if idx + 1 < len(models):
                notes.append(
                    f"Model {model} chạm hạn mức (HTTP 429); tự động chuyển sang model dự phòng {models[idx + 1]}."
                )
                continue
            raise
    assert last_quota_err is not None
    raise last_quota_err


def _normalize_question_entry(q: dict, *, page_offset: int, batch_len: int) -> dict | None:
    if not isinstance(q, dict):
        return None
    try:
        num = int(q.get("number"))
    except (TypeError, ValueError):
        return None
    if not (1 <= num <= 200):
        return None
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
    abs_page = page_offset + max(1, min(batch_len, rel_pg))

    cleaned_svg = clean_reconstructed_svg(q.get("figure_svg"))
    svg_text, svg_w, svg_h = cleaned_svg if cleaned_svg is not None else (None, None, None)

    kind = str(q.get("figure_kind") or "figure").strip().lower()
    if kind not in {"figure", "graph", "circuit", "structure", "table"}:
        kind = "figure"

    return {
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


def _reconstruct_figures_phase2(
    page_images: list[Image.Image],
    questions_by_num: dict[int, dict],
    *,
    subject: str,
    api_key: str,
    models: list[str],
    model_idx: int,
    invoke: Callable[..., dict],
) -> tuple[int, int, list[str], list[str]]:
    """Phase 2: Reconstruct clean standalone SVGs ONLY for questions flagged `has_figure=true` without an SVG."""
    by_page: dict[int, list[dict]] = {}
    for num in sorted(questions_by_num):
        q = questions_by_num[num]
        if q.get("has_figure") and not q.get("figure_svg"):
            pg = int(q.get("page") or 1)
            if 1 <= pg <= len(page_images):
                by_page.setdefault(pg, []).append(q)

    api_calls = 0
    used_models: list[str] = []
    notes: list[str] = []
    if not by_page:
        return api_calls, model_idx, used_models, notes

    for pg in sorted(by_page):
        items = by_page[pg][:4]
        try:
            data, model_idx, active_model, wf_notes = _invoke_with_model_waterfall(
                invoke,
                _figure_phase2_prompt(subject, items),
                [page_images[pg - 1]],
                api_key=api_key,
                models=models,
                start_idx=model_idx,
                response_schema=FIGURE_SVG_RESPONSE_SCHEMA,
                # Keep original diagram ink colors intact when reconstructing figures.
                strip_colored_pen=False,
            )
            api_calls += 1
            if active_model not in used_models:
                used_models.append(active_model)
            notes.extend(wf_notes)
            for fig in data.get("figures") or []:
                if not isinstance(fig, dict):
                    continue
                try:
                    num = int(fig.get("number"))
                except (TypeError, ValueError):
                    continue
                if num not in questions_by_num:
                    continue
                cleaned = clean_reconstructed_svg(fig.get("figure_svg"))
                if cleaned is not None:
                    svg_text, svg_w, svg_h = cleaned
                    questions_by_num[num]["figure_svg"] = svg_text
                    questions_by_num[num]["figure_width"] = svg_w
                    questions_by_num[num]["figure_height"] = svg_h
                    kind = str(fig.get("figure_kind") or "").strip().lower()
                    if kind in {"figure", "graph", "circuit", "structure", "table"}:
                        questions_by_num[num]["figure_kind"] = kind
        except GeminiQuotaError:
            notes.append(f"Chạm hạn mức Gemini (HTTP 429) khi vẽ lại SVG trang {pg}; giữ nguyên toàn bộ văn bản & công thức đã đọc.")
            break
        except GeminiVisionError as err:
            notes.append(f"Không vẽ lại được SVG trang {pg} ({err}); giữ nguyên toàn bộ văn bản & công thức đã đọc.")
            continue
    return api_calls, model_idx, used_models, notes


def reread_suspect_questions_with_gemini(
    page_images: list[Image.Image],
    suspects: list[dict[str, Any]],
    *,
    subject: str = "math",
    max_pages: int = 2,
    caller: Callable[..., dict] | None = None,
) -> tuple[dict[int, dict], int, list[str]]:
    """Targeted Pass 2 re-read for specific suspect questions at high/lossless resolution."""
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if (not api_key and caller is None) or not suspects or not page_images:
        return {}, 0, []
    models = gemini_model_waterfall()
    invoke = caller or _call_gemini_json

    by_page: dict[int, list[dict[str, Any]]] = {}
    for item in suspects:
        pg = int(item.get("page") or 1)
        if 1 <= pg <= len(page_images):
            by_page.setdefault(pg, []).append(item)

    repaired: dict[int, dict] = {}
    api_calls = 0
    notes: list[str] = []
    model_idx = 0

    for pg in sorted(by_page)[:max_pages]:
        targets = by_page[pg]
        target_nums = {int(t["number"]) for t in targets}
        try:
            data, model_idx, _active_model, wf_notes = _invoke_with_model_waterfall(
                invoke,
                _reread_suspect_prompt(subject, targets),
                [page_images[pg - 1]],
                api_key=api_key,
                models=models,
                start_idx=model_idx,
                response_schema=EXAM_PHASE1_RESPONSE_SCHEMA,
                strip_colored_pen=True,
                lossless=True,
                thinking_budget=512 if _configured_thinking_budget() == 0 else _configured_thinking_budget(),
            )
            api_calls += 1
            notes.extend(wf_notes)
            for raw_q in data.get("questions") or []:
                norm = _normalize_question_entry(raw_q, page_offset=pg - 1, batch_len=1)
                if norm is not None and norm["number"] in target_nums:
                    repaired[norm["number"]] = norm
        except GeminiQuotaError:
            notes.append("Chạm hạn mức Gemini (HTTP 429) khi kiểm định lại câu nghi ngờ; giữ kết quả vòng 1.")
            break
        except GeminiVisionError as err:
            notes.append(f"Không kiểm định lại được câu nghi ngờ trang {pg} ({err}).")
            continue
    return repaired, api_calls, notes


def extract_exam_with_gemini(
    page_images: list[Image.Image],
    *,
    subject: str = "math",
    on_progress: Callable[[str, int], None] | None = None,
    progress_start: int = 35,
    progress_end: int = 82,
    caller: Callable[..., dict] | None = None,
) -> dict:
    """Extract structured questions, LaTeX formulas, passages, and clean vector SVGs via 2-phase Gemini Vision."""
    api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not api_key and caller is None:
        raise GeminiVisionError("Chưa cấu hình GEMINI_API_KEY.")
    models = gemini_model_waterfall()
    batch_sz = _batch_size(subject=subject)
    invoke = caller or _call_gemini_json

    batches = [page_images[i : i + batch_sz] for i in range(0, len(page_images), batch_sz)]
    if len(batches) > MAX_BATCHES:
        raise GeminiVisionError(f"Số trang vượt giới hạn tối đa ({MAX_BATCHES * batch_sz} trang) cho Vision AI.")

    merged_questions: dict[int, dict] = {}
    merged_passages: list[dict] = []
    detected_code = ""
    api_calls = 0
    model_idx = 0
    models_used: list[str] = []
    notes: list[str] = []
    failed_pages: list[dict[str, Any]] = []
    last_error: Exception | None = None

    def _merge_batch_data(data: dict, *, page_offset: int, batch_len: int) -> None:
        nonlocal detected_code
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
                pg = page_offset + max(1, min(batch_len, int(p.get("page_index") or 1)))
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
            norm = _normalize_question_entry(q, page_offset=page_offset, batch_len=batch_len)
            if norm is not None and norm["number"] not in merged_questions:
                merged_questions[norm["number"]] = norm

    phase1_end = progress_start + int((progress_end - progress_start) * 0.8)
    for b_idx, batch in enumerate(batches):
        if on_progress is not None:
            pct = progress_start + int((b_idx / max(1, len(batches))) * (phase1_end - progress_start))
            on_progress(f"Đang phân tích đề bằng Gemini Vision (lô {b_idx + 1}/{len(batches)})…", pct)
        page_offset = b_idx * batch_sz
        try:
            data, model_idx, active_model, wf_notes = _invoke_with_model_waterfall(
                invoke,
                _exam_phase1_prompt(subject, len(batch)),
                batch,
                api_key=api_key,
                models=models,
                start_idx=model_idx,
                response_schema=EXAM_PHASE1_RESPONSE_SCHEMA,
                strip_colored_pen=True,
            )
            api_calls += 1
            if active_model not in models_used:
                models_used.append(active_model)
            notes.extend(wf_notes)
            _merge_batch_data(data, page_offset=page_offset, batch_len=len(batch))
        except GeminiQuotaError as err:
            last_error = err
            for offset_i in range(len(batch)):
                failed_pages.append({"page": page_offset + offset_i + 1, "reason": str(err)})
            # Stop immediately if every model in the waterfall exhausted quota.
            for rem_idx in range(b_idx + 1, len(batches)):
                rem_offset = rem_idx * batch_sz
                for offset_i in range(len(batches[rem_idx])):
                    failed_pages.append({"page": rem_offset + offset_i + 1, "reason": str(err)})
            break
        except GeminiVisionError as err:
            last_error = err
            # Resilient recovery: split failed multi-page batch into single pages so good pages survive.
            if len(batch) > 1:
                notes.append(f"Lô trang {page_offset + 1}–{page_offset + len(batch)} gặp lỗi ({err}); tự tách đọc từng trang lẻ.")
                for offset_i, single_img in enumerate(batch):
                    abs_pg = page_offset + offset_i + 1
                    try:
                        single_data, model_idx, active_model, wf_notes = _invoke_with_model_waterfall(
                            invoke,
                            _exam_phase1_prompt(subject, 1),
                            [single_img],
                            api_key=api_key,
                            models=models,
                            start_idx=model_idx,
                            response_schema=EXAM_PHASE1_RESPONSE_SCHEMA,
                            strip_colored_pen=True,
                        )
                        api_calls += 1
                        if active_model not in models_used:
                            models_used.append(active_model)
                        notes.extend(wf_notes)
                        _merge_batch_data(single_data, page_offset=abs_pg - 1, batch_len=1)
                    except GeminiQuotaError as q_err:
                        last_error = q_err
                        failed_pages.append({"page": abs_pg, "reason": str(q_err)})
                        break
                    except GeminiVisionError as p_err:
                        last_error = p_err
                        failed_pages.append({"page": abs_pg, "reason": str(p_err)})
            else:
                failed_pages.append({"page": page_offset + 1, "reason": str(err)})

    if not merged_questions:
        if isinstance(last_error, GeminiQuotaError):
            raise last_error
        if isinstance(last_error, GeminiVisionError):
            raise last_error
        raise GeminiVisionError("Gemini Vision không trích xuất được câu hỏi nào từ ảnh đề thi.")

    # Phase 2: Reconstruct clean SVGs ONLY for figure-bearing questions lacking an SVG.
    if on_progress is not None and any(q.get("has_figure") and not q.get("figure_svg") for q in merged_questions.values()):
        on_progress("Đang vẽ lại hình minh họa vector SVG sạch (pha 2)…", phase1_end + 4)
    svg_calls, model_idx, svg_models, svg_notes = _reconstruct_figures_phase2(
        page_images,
        merged_questions,
        subject=subject,
        api_key=api_key,
        models=models,
        model_idx=model_idx,
        invoke=invoke,
    )
    api_calls += svg_calls
    for m in svg_models:
        if m not in models_used:
            models_used.append(m)
    notes.extend(svg_notes)

    return {
        "exam_code": detected_code,
        "passages": merged_passages,
        "questions": [merged_questions[n] for n in sorted(merged_questions)],
        "model": models_used[0] if models_used else models[0],
        "models_used": models_used or [models[0]],
        "api_calls": api_calls,
        "failed_pages": failed_pages,
        "notes": notes,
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
    models = gemini_model_waterfall()
    invoke = caller or _call_gemini_json
    batch = answer_images[:4]
    data, _idx, _active_model, _notes = _invoke_with_model_waterfall(
        invoke,
        _answer_prompt(exam_code, len(batch)),
        batch,
        api_key=api_key,
        models=models,
        response_schema=ANSWER_RESPONSE_SCHEMA,
        strip_colored_pen=True,
    )
    answers: dict[int, str] = {}
    raw_answers = data.get("answers")
    if isinstance(raw_answers, dict):
        for k, v in raw_answers.items():
            try:
                num = int(str(k).strip())
            except ValueError:
                continue
            ch = str(v or "").strip().upper()
            if 1 <= num <= 200 and ch in {"A", "B", "C", "D"}:
                answers[num] = ch
    elif isinstance(raw_answers, list):
        for item in raw_answers:
            if not isinstance(item, dict):
                continue
            try:
                num = int(item.get("number"))
            except (TypeError, ValueError):
                continue
            ch = str(item.get("choice") or "").strip().upper()
            if 1 <= num <= 200 and ch in {"A", "B", "C", "D"}:
                answers[num] = ch
    detected_code = str(data.get("exam_code") or "").strip()
    return answers, detected_code, 1
