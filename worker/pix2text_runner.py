"""Standalone Pix2Text worker executed inside the isolated `.venv-ocr` environment.

Invoked by `worker.rich_ocr_bridge.recognize_pages_with_pix2text` via subprocess so
heavy neural models (DocLayout-YOLO, EasyOCR vi/en, MFD/MFR-1.5 ONNX) stay strictly
isolated from the slim 4 GB RAM VPS runtime and release 100% of RAM on exit.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

JSON_START = "TESTTAP_PIX2TEXT_JSON_START"
JSON_END = "TESTTAP_PIX2TEXT_JSON_END"


def _extract_bbox(raw_box: Any) -> tuple[float, float, float, float]:
    """Normalize Pix2Text element.box (4-float sequence or 4x2 polygon) to (x0, y0, x1, y1)."""
    if raw_box is None:
        return (0.0, 0.0, 10.0, 10.0)
    # 4-element [xmin, ymin, xmax, ymax]
    try:
        if len(raw_box) == 4 and not hasattr(raw_box[0], "__len__"):
            x0, y0, x1, y1 = (float(raw_box[0]), float(raw_box[1]), float(raw_box[2]), float(raw_box[3]))
            return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
    except Exception:
        pass
    # Polygon [[x, y], ...]
    try:
        xs = [float(pt[0]) for pt in raw_box]
        ys = [float(pt[1]) for pt in raw_box]
        if xs and ys:
            return (min(xs), min(ys), max(xs), max(ys))
    except Exception:
        pass
    return (0.0, 0.0, 10.0, 10.0)


def _elements_to_reading_order_text(elements: list[Any]) -> str:
    """Drop FIGURE/ABANDON blocks and sort remaining blocks strictly top-to-bottom, left-to-right."""
    kept: list[dict[str, Any]] = []
    for el in elements or []:
        etype = str(getattr(el, "type", "")).upper()
        if any(skip in etype for skip in ("FIGURE", "ABANDON", "HEADER", "FOOTER")):
            continue
        text = str(getattr(el, "text", "") or "").strip()
        if not text:
            continue
        x0, y0, x1, y1 = _extract_bbox(getattr(el, "box", None))
        kept.append({
            "type": etype,
            "text": text,
            "x0": x0,
            "y0": y0,
            "x1": x1,
            "y1": y1,
            "h": max(10.0, y1 - y0),
        })

    if not kept:
        return ""

    kept.sort(key=lambda item: (item["y0"], item["x0"]))
    rows: list[list[dict[str, Any]]] = []
    for item in kept:
        item_yc = 0.5 * (item["y0"] + item["y1"])
        placed = False
        for row in rows:
            ry0 = min(r["y0"] for r in row)
            ry1 = max(r["y1"] for r in row)
            row_yc = 0.5 * (ry0 + ry1)
            row_h = max(10.0, ry1 - ry0)
            overlap = min(ry1, item["y1"]) - max(ry0, item["y0"])
            # Require close vertical centers and non-overlapping x-ranges to avoid merging stacked lines.
            x_overlap = any(min(r["x1"], item["x1"]) - max(r["x0"], item["x0"]) > 12.0 for r in row)
            if (not x_overlap) and overlap > 0.35 * min(item["h"], row_h) and abs(item_yc - row_yc) <= 0.45 * max(item["h"], row_h):
                row.append(item)
                placed = True
                break
        if not placed:
            rows.append([item])

    rows.sort(key=lambda row: min(item["y0"] for item in row))
    lines: list[str] = []
    for row in rows:
        row.sort(key=lambda item: item["x0"])
        parts: list[str] = []
        for item in row:
            t = item["text"]
            if "FORMULA" in item["type"] and not t.startswith("$"):
                t = f"${t}$"
            parts.append(t)
        joined = " ".join(p for p in parts if p).strip()
        if joined:
            lines.append(joined)
    return "\n".join(lines)


def recognize_directory(input_dir: Path, *, subject: str = "math", resized_shape: int = 1200) -> list[dict[str, Any]]:
    """Run Pix2Text (DocLayout + multilingual text + MFD/MFR LaTeX) across all PNGs in `input_dir`."""
    from PIL import Image
    from pix2text import Pix2Text

    image_paths = sorted(p for p in input_dir.iterdir() if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"})
    if not image_paths:
        return []

    langs = ("en",) if subject == "english" else ("vi", "en")
    p2t = Pix2Text.from_config(
        total_configs={
            "text_formula": {
                "languages": langs,
            }
        }
    )

    results: list[dict[str, Any]] = []
    total = len(image_paths)
    for idx, img_path in enumerate(image_paths, start=1):
        print(f"PROGRESS:{idx}:{total}", file=sys.stderr, flush=True)
        with Image.open(img_path) as opened:
            rgb = opened.convert("RGB")
        try:
            try:
                doc = p2t.recognize_page(
                    rgb,
                    page_number=idx,
                    resized_shape=resized_shape,
                    mfr_batch_size=4,
                    return_text=False,
                )
            except TypeError:
                doc = p2t.recognize_page(
                    rgb,
                    page_number=idx,
                    resized_shape=resized_shape,
                    return_text=False,
                )
            text = _elements_to_reading_order_text(getattr(doc, "elements", []) or [])
        finally:
            rgb.close()
        results.append({"page": idx, "text": text})
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TestTap isolated Pix2Text page OCR runner.")
    parser.add_argument("--input-dir", required=True, help="Directory of ordered page PNG/JPG images.")
    parser.add_argument("--subject", default="math", help="Target exam subject (math, english, physics, ...).")
    parser.add_argument("--resized-shape", type=int, default=1200, help="Pix2Text input width.")
    args = parser.parse_args(argv)

    pages = recognize_directory(Path(args.input_dir), subject=args.subject, resized_shape=args.resized_shape)
    payload = json.dumps({"engine": "pix2text", "pages": pages}, ensure_ascii=False)
    print(f"\n{JSON_START}\n{payload}\n{JSON_END}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
