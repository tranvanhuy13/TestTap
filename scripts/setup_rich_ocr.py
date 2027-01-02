"""One-command Desktop installer for TestTap's isolated Pix2Text OCR environment (`.venv-ocr`).

Installs DocLayout-YOLO + EasyOCR (vi/en) + Pix2Text MFD/MFR-1.5 ONNX into a separate
virtualenv at `<repo>/.venv-ocr` so TestTap's main environment and 4 GB RAM VPS Docker
image remain completely slim.

Usage:
    python scripts/setup_rich_ocr.py
"""

from __future__ import annotations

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


def main() -> int:
    if not VENV_DIR.exists():
        print(f"Creating isolated OCR virtualenv at {VENV_DIR} ...")
        subprocess.run([sys.executable, "-m", "venv", str(VENV_DIR)], check=True)

    py = _venv_python()
    print("Installing pix2text[multilingual] + pinned rapidocr==3.9.1 (cnstd compatibility) ...")
    subprocess.run([str(py), "-m", "pip", "install", "--upgrade", "pip"], check=True)
    subprocess.run([str(py), "-m", "pip", "install", "pix2text[multilingual]", "rapidocr==3.9.1"], check=True)

    print("Verifying Pix2Text import inside .venv-ocr ...")
    subprocess.run([str(py), "-c", "import pix2text; print('Pix2Text ready:', pix2text.__version__)"], check=True)
    print("Done! Restart TestTap local server to enable Pix2Text Layout + Math LaTeX OCR automatically.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
