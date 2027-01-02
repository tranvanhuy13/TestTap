"""Standalone Pix2Text worker executed inside the isolated `.venv-ocr` environment.

Invoked by `worker.rich_ocr_bridge.recognize_pages_with_pix2text` via subprocess so
heavy neural models (DocLayout-YOLO, EasyOCR vi/en, MFD/MFR-1.5 ONNX) stay strictly
isolated from the slim 4 GB RAM VPS runtime and release 100% of RAM/VRAM on exit.

Key stability & speed safeguards:
- Auto-detects NVIDIA CUDA GPU (preloading torch/NVIDIA CUDA DLLs on Windows so
  `onnxruntime-gpu` activates `CUDAExecutionProvider` seamlessly), with clean CPU fallback.
- Caps MFR-1.5 decoding (`max_new_tokens=128`, `no_repeat_ngram_size=6`) to prevent
  `O(N^2)` `use_cache=False` 512-token repetition hangs on noisy/pen-marked crops.
- Uses `mfr_batch_size=1` on CPU (prevents 1 slow formula from dragging 3 others through
  padded matmuls) and `mfr_batch_size=4` on CUDA GPU.
- Disables unused `TableOCR` (`enable_table=False`) and skips `FIGURE`/`ABANDON` regions
  before OCR.
- Emits per-block progress (`PROGRESS:page:total:block:total_blocks`) on stderr so
  `/admin/crawl` updates smoothly and watchdogs detect real stalls immediately.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

JSON_START = "TESTTAP_PIX2TEXT_JSON_START"
JSON_END = "TESTTAP_PIX2TEXT_JSON_END"

DEFAULT_MFR_REC_CONFIG: dict[str, Any] = {
    "max_new_tokens": 128,
    "no_repeat_ngram_size": 6,
}


def _extract_bbox(raw_box: Any) -> tuple[float, float, float, float]:
    """Normalize Pix2Text element.box (4-float sequence or 4x2 polygon) to (x0, y0, x1, y1)."""
    if raw_box is None:
        return (0.0, 0.0, 10.0, 10.0)
    try:
        if len(raw_box) == 4 and not hasattr(raw_box[0], "__len__"):
            x0, y0, x1, y1 = (float(raw_box[0]), float(raw_box[1]), float(raw_box[2]), float(raw_box[3]))
            return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
    except Exception:
        pass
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
        if any(skip in etype for skip in ("FIGURE", "ABANDON", "HEADER", "FOOTER", "IGNORED")):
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


def _preload_windows_cuda_dlls() -> None:
    """Expose bundled PyTorch / NVIDIA CUDA & cuDNN DLL directories before importing onnxruntime."""
    if os.name != "nt":
        return
    venv_dir = Path(sys.executable).resolve().parent.parent
    site_pkgs = venv_dir / "Lib" / "site-packages"
    dll_dirs: list[Path] = []
    torch_lib = site_pkgs / "torch" / "lib"
    if torch_lib.is_dir():
        dll_dirs.append(torch_lib)
    nvidia_dir = site_pkgs / "nvidia"
    if nvidia_dir.is_dir():
        for child in nvidia_dir.iterdir():
            for sub in ("bin", "lib"):
                cand = child / sub
                if cand.is_dir():
                    dll_dirs.append(cand)
    if dll_dirs:
        existing_path = os.environ.get("PATH", "")
        prefixes = [str(d) for d in dll_dirs if str(d) not in existing_path]
        if prefixes:
            os.environ["PATH"] = os.pathsep.join(prefixes) + os.pathsep + existing_path
        add_dll = getattr(os, "add_dll_directory", None)
        if callable(add_dll):
            for d in dll_dirs:
                try:
                    add_dll(str(d))
                except OSError:
                    pass


def resolve_runtime_profile(requested_device: str | None = None) -> dict[str, Any]:
    """Select optimal device ('cuda' vs 'cpu'), MFR batch size, and resized_shape without crashing."""
    req = (requested_device or os.environ.get("TESTTAP_RICH_OCR_DEVICE") or "auto").strip().lower()
    _preload_windows_cuda_dlls()

    cuda_available = False
    gpu_name = ""
    if req != "cpu":
        try:
            import torch

            if torch.cuda.is_available():
                cuda_available = True
                try:
                    gpu_name = str(torch.cuda.get_device_name(0) or "CUDA GPU")
                except Exception:
                    gpu_name = "CUDA GPU"
        except Exception:
            cuda_available = False

    if cuda_available:
        try:
            import onnxruntime as ort

            preload = getattr(ort, "preload_dlls", None)
            if callable(preload):
                preload(cuda=True, cudnn=True)
            providers = set(ort.get_available_providers() or [])
            ort_cuda = "CUDAExecutionProvider" in providers
        except Exception:
            ort_cuda = False
        return {
            "device": "cuda",
            "gpu_name": gpu_name,
            "ort_cuda": ort_cuda,
            "mfr_batch_size": 4 if ort_cuda else 1,
            "resized_shape": 1024 if ort_cuda else 768,
            "rec_config": dict(DEFAULT_MFR_REC_CONFIG),
        }

    return {
        "device": "cpu",
        "gpu_name": "",
        "ort_cuda": False,
        "mfr_batch_size": 1,
        "resized_shape": 768,
        "rec_config": dict(DEFAULT_MFR_REC_CONFIG),
    }


def _recognize_page_with_block_progress(
    p2t: Any,
    rgb: Any,
    *,
    page_idx: int,
    total_pages: int,
    resized_shape: int,
    mfr_batch_size: int,
    rec_config: dict[str, Any],
) -> str:
    """Run DocLayout once, skip figures, recognize each block with capped MFR decoding, and emit live progress."""
    from types import SimpleNamespace
    from pix2text.layout_parser import ElementType
    from pix2text.utils import add_img_margin, box2list

    print(f"PROGRESS:{page_idx}:{total_pages}:0:1", file=sys.stderr, flush=True)
    layout_out, _ = p2t.layout_parser.parse(
        rgb.copy(),
        resized_shape=resized_shape,
        table_as_image=True,
    )

    valid_blocks: list[tuple[Any, list[int]]] = []
    for box_info in layout_out or []:
        itype = box_info.get("type")
        etype_str = str(itype).upper()
        if itype == ElementType.IGNORED or any(
            skip in etype_str for skip in ("FIGURE", "ABANDON", "HEADER", "FOOTER", "IGNORED")
        ):
            continue
        box = box2list(box_info["position"])
        if box[2] - box[0] < 8 or box[3] - box[1] < 8:
            continue
        valid_blocks.append((itype, box))

    total_blocks = max(1, len(valid_blocks))
    elements: list[Any] = []
    formula_rec_kwargs = {"rec_config": dict(rec_config)}

    for blk_idx, (itype, box) in enumerate(valid_blocks, start=1):
        print(f"PROGRESS:{page_idx}:{total_pages}:{blk_idx}:{total_blocks}", file=sys.stderr, flush=True)
        crop = rgb.crop(box)
        crop_w, _ = crop.size
        text = ""
        if itype == ElementType.FORMULA:
            try:
                res = p2t.text_formula_ocr.recognize_formula(
                    crop,
                    batch_size=1,
                    return_text=True,
                    rec_config=dict(rec_config),
                )
                text = str(res or "").strip()
            except Exception:
                text = ""
        elif itype in (ElementType.TEXT, ElementType.TITLE, ElementType.PLAIN_TEXT):
            blk_shape = resized_shape
            while crop_w > 1.5 * blk_shape and blk_shape < 1536:
                blk_shape = min(int(1.5 * blk_shape), 1536)
            padded = add_img_margin(crop, left_right_margin=30, top_bottom_margin=30)
            contain_formula = itype == ElementType.TEXT
            try:
                out = p2t.text_formula_ocr.recognize(
                    padded,
                    resized_shape=blk_shape,
                    mfr_batch_size=mfr_batch_size,
                    contain_formula=contain_formula,
                    formula_rec_kwargs=formula_rec_kwargs,
                    return_text=True,
                )
                text = str(out or "").strip()
            except Exception:
                text = ""
        else:
            # TABLE fallback (table_as_image=True normally maps tables to FIGURE, handle safely if emitted)
            continue

        if text:
            elements.append(SimpleNamespace(type=str(itype), text=text, box=box))

    return _elements_to_reading_order_text(elements)


def recognize_directory(
    input_dir: Path,
    *,
    subject: str = "math",
    resized_shape: int = 0,
    device: str = "auto",
) -> list[dict[str, Any]]:
    """Run Pix2Text (DocLayout + multilingual text + MFD/MFR LaTeX) across all PNGs in `input_dir`."""
    profile = resolve_runtime_profile(device)
    active_device = profile["device"]
    active_shape = resized_shape if resized_shape > 0 else int(profile["resized_shape"])
    mfr_batch_size = int(profile["mfr_batch_size"])
    rec_config = dict(profile["rec_config"])

    dev_label = f"{active_device}:{profile['gpu_name']}" if profile["gpu_name"] else active_device
    print(f"DEVICE:{dev_label}|ort_cuda={profile['ort_cuda']}|batch={mfr_batch_size}|shape={active_shape}", file=sys.stderr, flush=True)

    from PIL import Image
    from pix2text import Pix2Text

    image_paths = sorted(p for p in input_dir.iterdir() if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"})
    if not image_paths:
        return []

    langs = ("en",) if subject == "english" else ("vi", "en")
    mfr_more_cfg: dict[str, Any] = {}
    if profile["ort_cuda"]:
        mfr_more_cfg["provider"] = "CUDAExecutionProvider"
    p2t = Pix2Text.from_config(
        total_configs={
            "text_formula": {
                "languages": langs,
                "mfr_config": {"more_model_configs": mfr_more_cfg} if mfr_more_cfg else {},
            }
        },
        enable_table=False,
        device=active_device,
    )

    results: list[dict[str, Any]] = []
    total = len(image_paths)
    for idx, img_path in enumerate(image_paths, start=1):
        with Image.open(img_path) as opened:
            rgb = opened.convert("RGB")
        try:
            text = _recognize_page_with_block_progress(
                p2t,
                rgb,
                page_idx=idx,
                total_pages=total,
                resized_shape=active_shape,
                mfr_batch_size=mfr_batch_size,
                rec_config=rec_config,
            )
        finally:
            rgb.close()
        results.append({"page": idx, "text": text})
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TestTap isolated Pix2Text page OCR runner.")
    parser.add_argument("--input-dir", required=True, help="Directory of ordered page PNG/JPG images.")
    parser.add_argument("--subject", default="math", help="Target exam subject (math, english, physics, ...).")
    parser.add_argument("--resized-shape", type=int, default=0, help="Pix2Text input width (0 = auto by GPU/CPU).")
    parser.add_argument("--device", default="auto", help="Execution device: auto, cuda, or cpu.")
    args = parser.parse_args(argv)

    pages = recognize_directory(
        Path(args.input_dir),
        subject=args.subject,
        resized_shape=args.resized_shape,
        device=args.device,
    )
    payload = json.dumps({"engine": "pix2text", "pages": pages}, ensure_ascii=False)
    print(f"\n{JSON_START}\n{payload}\n{JSON_END}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
