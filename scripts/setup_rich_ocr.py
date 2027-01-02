"""One-command Desktop installer for TestTap's isolated Pix2Text OCR environment (`.venv-ocr`).

Installs DocLayout-YOLO + EasyOCR (vi/en) + Pix2Text MFD/MFR-1.5 ONNX into a separate
virtualenv at `<repo>/.venv-ocr` so TestTap's main environment and 4 GB RAM VPS Docker
image remain completely slim. Automatically enables NVIDIA CUDA (`torch` cu126 +
`onnxruntime-gpu`) when an NVIDIA GPU is detected (or pass `--cpu` to force CPU).

Usage:
    python scripts/setup_rich_ocr.py
    python scripts/setup_rich_ocr.py --gpu
    python scripts/setup_rich_ocr.py --cpu
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
VENV_DIR = REPO / ".venv-ocr"


def _venv_python() -> Path:
    win = VENV_DIR / "Scripts" / "python.exe"
    if win.exists():
        return win
    return VENV_DIR / "bin" / "python"


def _has_nvidia_gpu() -> bool:
    if not shutil.which("nvidia-smi"):
        return False
    try:
        res = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True, timeout=5, check=False)
        return res.returncode == 0 and "GPU" in (res.stdout or "")
    except Exception:
        return False


def _pip_cmd(py: Path) -> list[str]:
    if shutil.which("uv"):
        return ["uv", "pip", "--python", str(py)]
    return [str(py), "-m", "pip"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Install isolated Pix2Text OCR venv (.venv-ocr).")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--gpu", action="store_true", help="Install NVIDIA CUDA PyTorch + onnxruntime-gpu.")
    group.add_argument("--cpu", action="store_true", help="Force CPU-only installation.")
    args = parser.parse_args(argv)

    use_gpu = True if args.gpu else (False if args.cpu else _has_nvidia_gpu())

    if not VENV_DIR.exists():
        print(f"Creating isolated OCR virtualenv at {VENV_DIR} ...")
        if shutil.which("uv"):
            subprocess.run(["uv", "venv", str(VENV_DIR)], check=True)
        else:
            subprocess.run([sys.executable, "-m", "venv", str(VENV_DIR)], check=True)

    py = _venv_python()
    pip = _pip_cmd(py)
    print("Installing pix2text[multilingual] + pinned rapidocr==3.9.1 (cnstd compatibility) ...")
    subprocess.run([*pip, "install", "pix2text[multilingual]", "rapidocr==3.9.1"], check=True)

    if use_gpu:
        print("NVIDIA GPU detected — upgrading .venv-ocr to CUDA 12.6 PyTorch + matching onnxruntime-gpu==1.23.2 ...")
        subprocess.run([*pip, "uninstall", "onnxruntime"], check=False)
        subprocess.run([*pip, "install", "onnxruntime-gpu==1.23.2"], check=True)
        subprocess.run(
            [
                *pip,
                "install",
                "--reinstall",
                "--index-url",
                "https://download.pytorch.org/whl/cu126",
                "--no-deps",
                "torch",
                "torchvision",
            ],
            check=True,
        )

    print("Verifying Pix2Text & device inside .venv-ocr ...")
    subprocess.run(
        [
            str(py),
            "-c",
            "import torch, pix2text; print('Pix2Text:', pix2text.__version__, '| CUDA:', torch.cuda.is_available())",
        ],
        check=True,
    )
    print("Done! Restart TestTap local server to enable Pix2Text Layout + Math LaTeX OCR automatically.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
