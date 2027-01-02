"""Layout-first image preprocessing and modular local OCR pipeline.

Designed for both TestTap's 4 GB RAM VPS (OpenCV headless + Pillow, zero extra
model downloads) and richer Desktop local runs (optional RapidOCR ONNX detector,
VietOCR ONNX Vietnamese recognizer, and selective RapidLaTeXOCR math recognizer).
"""

from __future__ import annotations

import importlib.util
import math
from typing import Any, Callable

import cv2
import numpy as np
from PIL import Image

MAX_WORK_PIXELS = 20_000_000
STEM_SUBJECTS = {"math", "physics", "chemistry", "biology"}

_RAPIDOCR_DET_CACHE: Any = None
_RAPIDOCR_DET_TRIED = False


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def local_ocr_capabilities() -> dict[str, bool]:
    """Report installed local layout/OCR accelerators without triggering downloads."""
    from .rich_ocr_bridge import is_rich_ocr_available

    return {
        "opencv": True,
        "rapidocr_det": _has_module("rapidocr") or _has_module("rapidocr_onnxruntime"),
        "onnxruntime": _has_module("onnxruntime"),
        "vietocr": _has_module("vietocr"),
        "rapid_latex_ocr": _has_module("rapid_latex_ocr"),
        "pix2text_rich_ocr": is_rich_ocr_available(),
    }


def _pil_to_rgb_np(image: Image.Image) -> np.ndarray:
    return np.asarray(image.convert("RGB"), dtype=np.uint8)


def remove_colored_annotations(rgb: np.ndarray) -> np.ndarray:
    """Erase saturated ballpoint/highlighter pen marks (blue/red/green) while keeping black print & warm-lit paper."""
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        return rgb

    # White-balance relative to bright paper background first so warm indoor lighting
    # (yellowish/cream paper tint) is neutral instead of triggering false saturation hits.
    flat = rgb.reshape(-1, 3)
    step = max(1, flat.shape[0] // 20000)
    sample = flat[::step]
    paper_bg = np.percentile(sample, 80, axis=0).astype(np.float32)
    paper_bg = np.maximum(paper_bg, 80.0)
    wb = np.clip((rgb.astype(np.float32) / paper_bg) * 245.0, 0, 255).astype(np.uint8)

    hsv = cv2.cvtColor(wb, cv2.COLOR_RGB2HSV)
    sat = hsv[:, :, 1]
    val = hsv[:, :, 2]
    ch_max = wb.max(axis=2).astype(np.int16)
    ch_min = wb.min(axis=2).astype(np.int16)
    chroma = ch_max - ch_min

    # Strictly target vivid chromatic pen ink (blue/red/green ballpoint), never neutral paper or black ink.
    pen_mask = (sat >= 85) & (val >= 40) & (chroma >= 45)
    pen_ratio = float(np.count_nonzero(pen_mask)) / float(max(1, pen_mask.size))
    # Safety guard: student pen circles never cover >12% of a page; abort if background tint leaked through.
    if pen_ratio == 0.0 or pen_ratio > 0.12:
        return rgb

    mask_u8 = pen_mask.astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    dilated = cv2.dilate(mask_u8, kernel, iterations=1)

    # Protect dark neutral printed ink touching a colored circle so letters stay intact.
    dark_neutral = (ch_max < 95) & (chroma < 30)
    erase_mask = (dilated > 0) & (~dark_neutral)
    out = rgb.copy()
    out[erase_mask] = 255
    return out


def estimate_skew_angle(gray: np.ndarray, *, max_angle: float = 8.0) -> float:
    """Estimate page skew angle (degrees) via horizontal projection variance on text strokes."""
    h, w = gray.shape[:2]
    if h < 80 or w < 80:
        return 0.0
    scale = min(1.0, 640.0 / max(w, h))
    small = cv2.resize(gray, (max(40, int(w * scale)), max(40, int(h * scale))), interpolation=cv2.INTER_AREA)
    # Binarize dark text strokes against light background.
    _, binary = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    ink_ratio = float(np.count_nonzero(binary)) / float(binary.size)
    if ink_ratio < 0.005 or ink_ratio > 0.55:
        return 0.0

    sh, sw = binary.shape[:2]
    center = (sw / 2.0, sh / 2.0)

    def score(angle: float) -> float:
        mat = cv2.getRotationMatrix2D(center, angle, 1.0)
        rot = cv2.warpAffine(binary, mat, (sw, sh), flags=cv2.INTER_NEAREST, borderValue=0)
        proj = rot.sum(axis=1, dtype=np.float64)
        return float(np.var(proj))

    # Coarse sweep (1.0 deg) then fine sweep (0.25 deg) around best angle.
    coarse_angles = [float(a) for a in range(-int(max_angle), int(max_angle) + 1)]
    best_angle = max(coarse_angles, key=score)
    fine_angles = [best_angle + step * 0.25 for step in range(-3, 4) if abs(best_angle + step * 0.25) <= max_angle]
    best_fine = max(fine_angles, key=score)
    # Require meaningful variance improvement over 0 deg to avoid rotating straight pages.
    base_score = score(0.0)
    best_score = score(best_fine)
    if abs(best_fine) < 0.5 or best_score <= base_score * 1.03:
        return 0.0
    return best_fine


def deskew_array(arr: np.ndarray, angle: float) -> np.ndarray:
    """Rotate image by `angle` degrees around center with white background padding."""
    if abs(angle) < 0.5:
        return arr
    h, w = arr.shape[:2]
    mat = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle, 1.0)
    border = (255, 255, 255) if arr.ndim == 3 else 255
    return cv2.warpAffine(
        arr,
        mat,
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=border,
    )


def normalize_illumination(gray: np.ndarray) -> np.ndarray:
    """Suppress uneven phone-camera shadows and boost local text contrast without harsh binarization."""
    h, w = gray.shape[:2]
    if h < 32 or w < 32:
        return gray
    # Estimate smooth paper background via large median/blur kernel and normalize only if shadowed.
    bg_k = max(21, (min(h, w) // 24) | 1)
    bg_k = min(bg_k, 101)
    bg = cv2.GaussianBlur(gray, (bg_k, bg_k), 0)
    bg_std = float(np.std(bg))
    work = gray
    if bg_std > 12.0:
        # Divide out slow shadow gradient while keeping bright paper white.
        norm = np.clip((gray.astype(np.float32) / np.maximum(bg.astype(np.float32), 24.0)) * 245.0, 0, 255).astype(np.uint8)
        work = norm
    clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
    enhanced = clahe.apply(work)
    # Mild blend keeps crisp strokes without amplifying paper grain.
    return cv2.addWeighted(work, 0.55, enhanced, 0.45, 0)


def detect_figure_regions(gray: np.ndarray) -> list[dict[str, int]]:
    """Detect non-text graphic blocks (graphs, geometry figures, large tables) to mask before OCR."""
    h, w = gray.shape[:2]
    if h < 160 or w < 160:
        return []
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    # Remove thin isolated noise pixels.
    num_labels, _labels, stats, _centroids = cv2.connectedComponentsWithStats(binary, connectivity=8)

    regions: list[dict[str, int]] = []
    min_w = max(90, int(w * 0.12))
    min_h = max(75, int(h * 0.07))
    max_w = int(w * 0.92)
    max_h = int(h * 0.75)

    for label in range(1, num_labels):
        x = int(stats[label, cv2.CC_STAT_LEFT])
        y = int(stats[label, cv2.CC_STAT_TOP])
        bw = int(stats[label, cv2.CC_STAT_WIDTH])
        bh = int(stats[label, cv2.CC_STAT_HEIGHT])
        area = int(stats[label, cv2.CC_STAT_AREA])
        if bw < min_w or bh < min_h or bw > max_w or bh > max_h:
            continue
        box_area = bw * bh
        density = area / float(max(1, box_area))
        # Graphs, axes, polygons, and variation tables have large connected bounding boxes
        # with sparse-to-moderate ink density (unlike solid page borders or tiny characters).
        if not (0.012 <= density <= 0.45):
            continue
        regions.append({"x1": x, "y1": y, "x2": x + bw, "y2": y + bh})

    # Merge overlapping figure boxes.
    merged: list[dict[str, int]] = []
    for box in sorted(regions, key=lambda r: (r["y1"], r["x1"])):
        hit = False
        for cur in merged:
            if (
                box["x1"] <= cur["x2"] + 16
                and box["x2"] >= cur["x1"] - 16
                and box["y1"] <= cur["y2"] + 16
                and box["y2"] >= cur["y1"] - 16
            ):
                cur["x1"] = min(cur["x1"], box["x1"])
                cur["y1"] = min(cur["y1"], box["y1"])
                cur["x2"] = max(cur["x2"], box["x2"])
                cur["y2"] = max(cur["y2"], box["y2"])
                hit = True
                break
        if not hit:
            merged.append(box)
    return merged


def erase_vertical_rules(gray: np.ndarray) -> np.ndarray:
    """Erase long vertical border/column separator lines that OCR misreads as '|'."""
    h, w = gray.shape[:2]
    if h < 120 or w < 120:
        return gray
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    min_line_h = max(80, int(h * 0.18))
    v_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, min_line_h))
    v_lines = cv2.morphologyEx(binary, cv2.MORPH_OPEN, v_kernel)
    if not np.any(v_lines):
        return gray
    # Slightly widen only detected long vertical lines so border residue vanishes.
    v_dil = cv2.dilate(v_lines, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 3)), iterations=1)
    out = gray.copy()
    out[v_dil > 0] = 255
    return out


def preprocess_for_vision(image: Image.Image, *, strip_colored_pen: bool = True) -> tuple[Image.Image, dict[str, Any]]:
    """Light, lossless-friendly cleanup before Gemini Vision (deskew + optional colored-pen removal)."""
    rgb = _pil_to_rgb_np(image)
    meta: dict[str, Any] = {"skew_angle": 0.0, "pen_cleaned": False, "figure_regions": []}
    if strip_colored_pen:
        cleaned = remove_colored_annotations(rgb)
        meta["pen_cleaned"] = not np.array_equal(cleaned, rgb)
        rgb = cleaned
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    angle = estimate_skew_angle(gray)
    if abs(angle) >= 0.5:
        rgb = deskew_array(rgb, angle)
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        meta["skew_angle"] = round(angle, 2)
    meta["figure_regions"] = detect_figure_regions(gray)
    return Image.fromarray(rgb, mode="RGB"), meta


def preprocess_for_local_ocr(
    image: Image.Image,
    *,
    mask_figures: bool = True,
    strip_colored_pen: bool = True,
    strip_vertical_rules: bool = True,
) -> tuple[Image.Image, float, dict[str, Any]]:
    """Full layout-first cleanup for local OCR: pen removal, deskew, shadow fix, figure masking, upscale."""
    rgb = _pil_to_rgb_np(image)
    meta: dict[str, Any] = {"skew_angle": 0.0, "pen_cleaned": False, "figure_regions": []}
    if strip_colored_pen:
        cleaned = remove_colored_annotations(rgb)
        meta["pen_cleaned"] = not np.array_equal(cleaned, rgb)
        rgb = cleaned

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    angle = estimate_skew_angle(gray)
    if abs(angle) >= 0.5:
        gray = deskew_array(gray, angle)
        meta["skew_angle"] = round(angle, 2)

    gray = normalize_illumination(gray)

    figures = detect_figure_regions(gray)
    meta["figure_regions"] = figures
    if mask_figures and figures:
        masked = gray.copy()
        h, w = masked.shape[:2]
        for box in figures:
            pad = 4
            x1 = max(0, box["x1"] - pad)
            y1 = max(0, box["y1"] - pad)
            x2 = min(w, box["x2"] + pad)
            y2 = min(h, box["y2"] + pad)
            masked[y1:y2, x1:x2] = 255
        gray = masked

    if strip_vertical_rules:
        gray = erase_vertical_rules(gray)

    h, w = gray.shape[:2]
    scale = 1.0
    if w < 1800 and int(w * 1.5) * int(h * 1.5) <= MAX_WORK_PIXELS // 2:
        scale = 1.5
        gray = cv2.resize(
            gray,
            (int(round(w * scale)), int(round(h * scale))),
            interpolation=cv2.INTER_CUBIC,
        )
    # Mild unsharp mask sharpens small superscripts/subscripts without creating ringing.
    blur = cv2.GaussianBlur(gray, (0, 0), 1.0)
    sharp = cv2.addWeighted(gray, 1.35, blur, -0.35, 0)
    return Image.fromarray(sharp, mode="L"), scale, meta


def _get_rapidocr_detector() -> Any | None:
    global _RAPIDOCR_DET_CACHE, _RAPIDOCR_DET_TRIED
    if _RAPIDOCR_DET_TRIED:
        return _RAPIDOCR_DET_CACHE
    _RAPIDOCR_DET_TRIED = True
    try:
        from rapidocr import RapidOCR

        _RAPIDOCR_DET_CACHE = RapidOCR(params={"Global.use_det": True, "Global.use_cls": False, "Global.use_rec": False})
        return _RAPIDOCR_DET_CACHE
    except Exception:
        pass
    try:
        from rapidocr_onnxruntime import RapidOCR as RapidOCROnnx

        _RAPIDOCR_DET_CACHE = RapidOCROnnx(use_det=True, use_cls=False, use_rec=False)
        return _RAPIDOCR_DET_CACHE
    except Exception:
        return None


def detect_text_line_boxes(
    gray_image: Image.Image,
    *,
    use_rapidocr_det: bool = True,
) -> tuple[list[dict[str, int]], str]:
    """Detect text line bounding boxes in reading order via RapidOCR ONNX det or OpenCV fallback."""
    gray = np.asarray(gray_image.convert("L"), dtype=np.uint8)
    h, w = gray.shape[:2]
    if h < 16 or w < 16:
        return [], "opencv_layout"

    if use_rapidocr_det:
        detector = _get_rapidocr_detector()
        if detector is not None:
            try:
                bgr = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
                res = detector(bgr, use_det=True, use_cls=False, use_rec=False)
                polys = getattr(res, "boxes", None)
                if polys is None and isinstance(res, tuple):
                    polys = res[0]
                if polys is not None and len(polys) > 0:
                    boxes: list[dict[str, int]] = []
                    for poly in polys:
                        pts = np.asarray(poly, dtype=np.float32)
                        if pts.ndim == 2 and pts.shape[0] >= 4:
                            x1 = max(0, int(math.floor(float(pts[:, 0].min()))))
                            y1 = max(0, int(math.floor(float(pts[:, 1].min()))))
                            x2 = min(w, int(math.ceil(float(pts[:, 0].max()))))
                            y2 = min(h, int(math.ceil(float(pts[:, 1].max()))))
                            if x2 - x1 >= 8 and y2 - y1 >= 8:
                                boxes.append({"left": x1, "top": y1, "right": x2, "bottom": y2})
                    if boxes:
                        boxes.sort(key=lambda b: (b["top"] // max(12, h // 80), b["left"]))
                        return boxes, "rapidocr_det"
            except Exception:
                pass

    # Built-in zero-download OpenCV text-line detector.
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    kx = max(15, int(w * 0.022))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kx, 3))
    dilated = cv2.dilate(binary, kernel, iterations=1)
    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    for cnt in contours:
        x, y, bw, bh = cv2.boundingRect(cnt)
        if bw < 16 or bh < 4 or bh > int(h * 0.25):
            continue
        boxes.append({"left": int(x), "top": int(y), "right": int(x + bw), "bottom": int(y + bh)})
    boxes.sort(key=lambda b: (b["top"], b["left"]))
    # Merge tightly stacked horizontally-overlapping sub-lines (e.g. fraction numerator/bar/denominator).
    if len(boxes) >= 2:
        heights = sorted(b["bottom"] - b["top"] for b in boxes if b["bottom"] - b["top"] >= 8)
        med_h = float(heights[len(heights) // 2]) if heights else 18.0
        max_stack_gap = max(8, int(round(med_h * 0.65)))
        merged: list[dict[str, int]] = []
        for box in boxes:
            attached = False
            for cur in merged:
                overlap_x = min(cur["right"], box["right"]) - max(cur["left"], box["left"])
                min_w = min(cur["right"] - cur["left"], box["right"] - box["left"])
                gap_y = box["top"] - cur["bottom"]
                if overlap_x >= max(8, int(min_w * 0.4)) and -4 <= gap_y <= max_stack_gap:
                    cur["left"] = min(cur["left"], box["left"])
                    cur["top"] = min(cur["top"], box["top"])
                    cur["right"] = max(cur["right"], box["right"])
                    cur["bottom"] = max(cur["bottom"], box["bottom"])
                    attached = True
                    break
            if not attached:
                merged.append(box)
        boxes = [b for b in merged if (b["bottom"] - b["top"]) >= 8]
    return boxes, "opencv_layout"


def looks_like_math_line(crop_gray: np.ndarray, median_line_height: float) -> bool:
    """Heuristic selector for 2D math formula lines (stacked fractions, integrals, roots, tall sub/superscripts)."""
    h, w = crop_gray.shape[:2]
    if h < 12 or w < 20:
        return False
    # Tall line relative to normal Vietnamese text lines often indicates stacked fraction/integral.
    if median_line_height > 0 and h >= median_line_height * 1.45:
        return True
    # Check for a thin horizontal fraction bar in the middle vertical band with ink both above & below.
    _, binary = cv2.threshold(crop_gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    min_bar_w = max(16, int(h * 0.7))
    h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (min_bar_w, 1))
    bars = cv2.morphologyEx(binary, cv2.MORPH_OPEN, h_kernel)
    # Reject thick solid blocks (like bold underlines/rectangles) by keeping only thin horizontal strokes.
    thick_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (min_bar_w, max(6, int(h * 0.28))))
    thick = cv2.morphologyEx(binary, cv2.MORPH_OPEN, thick_kernel)
    thin_bars = cv2.subtract(bars, thick)
    mid_y1, mid_y2 = int(h * 0.25), int(h * 0.75)
    if mid_y2 <= mid_y1 or not np.any(thin_bars[mid_y1:mid_y2, :]):
        return False
    has_above = np.count_nonzero(binary[:mid_y1, :]) >= 8
    has_below = np.count_nonzero(binary[mid_y2:, :]) >= 8
    return bool(has_above and has_below)


def recognize_page_with_optional_onnx(
    image: Image.Image,
    *,
    subject: str = "math",
    line_recognizer: Callable[[Image.Image], str] | None = None,
    math_recognizer: Callable[[Image.Image], str] | None = None,
    use_rapidocr_det: bool = True,
) -> tuple[str, list[dict[str, Any]], dict[str, Any]] | None:
    """Run layout-first line detection + optional local ONNX recognizers (VietOCR / RapidLaTeXOCR).

    Returns None if no optional line recognizer is configured or installed, allowing callers
    to fall back cleanly to preprocessed Tesseract layout OCR.
    """
    if line_recognizer is None:
        return None
    processed, scale, meta = preprocess_for_local_ocr(image, mask_figures=True, strip_colored_pen=True)
    boxes, detector_name = detect_text_line_boxes(processed, use_rapidocr_det=use_rapidocr_det)
    meta["detector"] = detector_name
    if not boxes:
        return "", [], meta

    gray_np = np.asarray(processed, dtype=np.uint8)
    heights = sorted(b["bottom"] - b["top"] for b in boxes)
    median_h = float(heights[len(heights) // 2]) if heights else 24.0
    is_stem = subject in STEM_SUBJECTS

    out_lines: list[dict[str, Any]] = []
    for box in boxes:
        pad = 3
        y1 = max(0, box["top"] - pad)
        y2 = min(gray_np.shape[0], box["bottom"] + pad)
        x1 = max(0, box["left"] - pad)
        x2 = min(gray_np.shape[1], box["right"] + pad)
        crop_np = gray_np[y1:y2, x1:x2]
        crop_pil = Image.fromarray(crop_np, mode="L").convert("RGB")
        text = ""
        if is_stem and math_recognizer is not None and looks_like_math_line(crop_np, median_h):
            try:
                latex = (math_recognizer(crop_pil) or "").strip()
                if latex:
                    text = latex if latex.startswith(r"\(") else rf"\({latex}\)"
            except Exception:
                text = ""
        if not text:
            text = (line_recognizer(crop_pil) or "").strip()
        if text:
            out_lines.append({
                "text": text,
                "left": int(round(box["left"] / scale)),
                "top": int(round(box["top"] / scale)),
                "right": int(round(box["right"] / scale)),
                "bottom": int(round(box["bottom"] / scale)),
            })

    return "\n".join(line["text"] for line in out_lines), out_lines, meta
