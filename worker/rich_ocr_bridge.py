"""Subprocess bridge to the optional isolated `.venv-ocr` Pix2Text engine (Layout + Vietnamese + 2D Math LaTeX).

Keeps TestTap's main environment and 4 GB RAM VPS Docker image completely slim (stdlib +
Pillow only here). When `.venv-ocr` (or `TESTTAP_RICH_OCR_PYTHON`) is installed locally
on Desktop, TestTap automatically uses DocLayout-YOLO + EasyOCR vi/en + MFD/MFR-1.5 LaTeX
for offline/no-API exam image OCR, then frees 100% of neural model RAM on subprocess exit.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
RUNNER_SCRIPT = Path(__file__).resolve().with_name("pix2text_runner.py")
JSON_START = "TESTTAP_PIX2TEXT_JSON_START"
JSON_END = "TESTTAP_PIX2TEXT_JSON_END"

RICH_OCR_ENGINE_LABEL = "Pix2Text (DocLayout-YOLO + EasyOCR vi/en + MFR-1.5 LaTeX)"
_RICH_OCR_LOCK = threading.Lock()

ProgressCallback = Callable[[str, int], None]


def _kill_process_tree(proc: subprocess.Popen[str]) -> None:
    """Force-terminate the subprocess and any child Python process (essential for Windows venv launcher stubs)."""
    pid = getattr(proc, "pid", None)
    if os.name == "nt" and pid:
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
                check=False,
            )
            return
        except Exception:
            pass
    try:
        proc.kill()
    except Exception:
        pass


def rich_ocr_python(repo_root: Path | None = None) -> Path | None:
    """Locate the optional isolated `.venv-ocr` Python executable if present and enabled."""
    if (os.environ.get("TESTTAP_DISABLE_RICH_OCR") or "").strip().lower() in {"1", "true", "yes"}:
        return None
    override = (os.environ.get("TESTTAP_RICH_OCR_PYTHON") or "").strip()
    if override:
        cand = Path(override)
        return cand if cand.is_file() else None
    root = repo_root or REPO_ROOT
    for rel in (
        Path(".venv-ocr/Scripts/python.exe"),
        Path(".venv-ocr/bin/python"),
        Path(".venv-ocr/bin/python3"),
    ):
        cand = root / rel
        if cand.is_file():
            return cand
    return None


def _has_pix2text_installed(py_exe: Path) -> bool:
    """Fast filesystem check that `pix2text` is installed inside the isolated venv (no subprocess overhead)."""
    venv_dir = py_exe.parent.parent
    candidates = [
        venv_dir / "Lib" / "site-packages" / "pix2text",
    ]
    lib_dir = venv_dir / "lib"
    if lib_dir.is_dir():
        for child in lib_dir.iterdir():
            candidates.append(child / "site-packages" / "pix2text")
    return any(p.is_dir() for p in candidates)


def is_rich_ocr_available(repo_root: Path | None = None) -> bool:
    """Return True when the isolated Pix2Text OCR environment is installed and ready."""
    py_exe = rich_ocr_python(repo_root)
    if py_exe is None:
        return False
    # If explicitly overridden via env var to a custom wrapper/Python, trust existence if site-packages check fails
    if (os.environ.get("TESTTAP_RICH_OCR_PYTHON") or "").strip():
        return True
    return _has_pix2text_installed(py_exe)


def _strip_latex_style_wrappers(expr: str) -> str:
    """Unwrap styling macros around option letters like \\mathbf{A}, {\\bf B}, \\mathbb{C. ...}, \\mathsf{A. y}."""
    s = expr.strip()
    # Unwrap styling macro wrapping an entire option expression: `\mathbb{C . -2+2024i}` -> `C. -2+2024i`
    s = re.sub(
        r"\\(?:mathbf|textbf|mathbb|mathrm|mathsf|text)\s*\{\s*([A-D])\s*([.,:])\s*([^{}]+)\}",
        r"\1\2 \3",
        s,
    )
    s = re.sub(r"\\(?:mathbf|textbf|mathbb|mathrm|mathsf|text)\s*\{\s*([A-D])\s*([.,:]?)\s*\}", r"\1\2", s)
    s = re.sub(r"\{\s*\\bf\s+([A-D])\s*([.,:]?)\s*\}", r"\1\2", s)
    s = re.sub(r"^\\(?:bf|mathbf|mathsf|mathrm|mathbb)\s+(?=[A-D]\s*[.,):])", "", s)
    # Collapse excessive spaced digits inside math: "2 0 2 4" -> "2024", "3 6 a" -> "36a"
    for _ in range(4):
        s = re.sub(r"(?<=\d)\s+(?=\d)", "", s)
    s = re.sub(r"(?<=\d)\s+([a-zA-Z])\b", r"\1", s)
    # Trim degenerate MFR repetition tails (e.g. `\cdot` repeated > 6 times)
    s = re.sub(r"(?:\\cdot\s*){6,}.*$", "", s)
    return s.strip()


def _unwrap_option_matrix(inner: str) -> str | None:
    """If a display math array/matrix/aligned block actually lays out A/B/C/D options, flatten them cleanly."""
    env_match = re.match(
        r"^\\begin\{(?:array|matrix|aligned|cases)\}(?:\s*\{[^}]*\})?\s*(.*?)\s*\\end\{(?:array|matrix|aligned|cases)\}$",
        inner.strip(),
        re.S,
    )
    if not env_match:
        return None
    body = env_match.group(1)
    # Only unwrap if it contains at least one explicit option marker (A., B., C., D.)
    cleaned_body = _strip_latex_style_wrappers(body)
    if not re.search(r"(?:^|[\s{&\\])([A-D])\s*[.,)]", cleaned_body):
        return None
    cells = [c.strip() for row in re.split(r"\\\\", cleaned_body) for c in row.split("&")]
    parts: list[str] = []
    for cell in cells:
        c = cell.strip()
        while c.startswith("{") and c.endswith("}") and len(c) >= 2:
            c = c[1:-1].strip()
        c = re.sub(r"\\(?:qquad|quad|;|!|,|~)\s*", " ", c).strip()
        c = _strip_latex_style_wrappers(c)
        if not c:
            continue
        opt_m = re.match(r"^(?:\\left\s*)?\(?([A-D])\)?\s*[.,):]\s*(.+)$", c, re.S)
        if opt_m:
            letter = opt_m.group(1)
            val = opt_m.group(2).strip()
            parts.append(f"{letter}. \\({val}\\)" if val else f"{letter}.")
        else:
            parts.append(f"\\({c}\\)")
    return "   ".join(parts) if parts else None


def _convert_math_block(inner: str) -> str:
    """Convert one Pix2Text math segment (`$...$` or `$$...$$`) to TestTap KaTeX `\\(...\\)`."""
    raw = _strip_latex_style_wrappers(inner)
    if not raw:
        return ""
    unwrapped = _unwrap_option_matrix(raw)
    if unwrapped is not None:
        return unwrapped
    # If a formula block starts with an option marker like "A. (0; 5)" or "C. -2+2024i.",
    # move the option marker OUTSIDE `\(...\)` so `_parse_options` detects A/B/C/D reliably!
    opt_lead = re.match(r"^(?:\\left\s*)?\(?([A-D])\)?\s*[.,):]\s*(.+)$", raw, re.S)
    if opt_lead:
        letter = opt_lead.group(1)
        rest = opt_lead.group(2).strip()
        if not rest:
            return f"{letter}."
        return f"{letter}. \\({rest}\\)"
    # Pure standalone option letter styled in math (e.g. `$\mathbf{B}$`)
    if re.fullmatch(r"\(?([A-D])\)?[.,:]?", raw):
        letter = re.sub(r"[^A-D]", "", raw)
        return f"{letter}."
    return f"\\({raw}\\)"


def convert_pix2text_markdown_to_katex(raw_text: str) -> str:
    """Convert Pix2Text markdown output (`$...$`, `$$...$$`, figure refs) into clean TestTap text + KaTeX."""
    if not raw_text:
        return ""
    # 1. Remove any markdown figure placeholders (TestTap policy: never attach raw exam crops).
    out = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", raw_text)
    # 2. Strip markdown heading hashes (`## KỲ THI...` -> `KỲ THI...`).
    out = re.sub(r"(?m)^#{1,6}\s+", "", out)
    # 3. Convert display math `$$ ... $$` first, then inline `$ ... $`.
    out = re.sub(r"\$\$(.*?)\$\$", lambda m: " " + _convert_math_block(m.group(1)) + " ", out, flags=re.S)
    out = re.sub(r"(?<!\\)\$(?!\$)(.+?)(?<!\\)\$", lambda m: _convert_math_block(m.group(1)), out, flags=re.S)
    # 4. Repair bare LaTeX option markers emitted outside `$` (e.g. `\mathbf{A} . ( 0 ; 5 )`).
    out = re.sub(r"\\(?:mathbf|textbf|mathbb|mathrm|mathsf)\s*\{\s*([A-D])\s*\}\s*[.,:]?", r"\1.", out)
    # 5. Repair common Vietnamese EasyOCR question-prefix typos (`Cẳu 7:`, `Câụ 6:`, `Câu ll:`).
    out = re.sub(r"(?im)(^|\n|\s)C[âầấẩẫậăằắẳẵặa][uụùúủũ]\s+ll\s*([.:;])", r"\1Câu 11\2", out)
    out = re.sub(r"(?im)(^|\n|\s)C[âầấẩẫậăằắẳẵặ][uụùúủũ]\s*(\d{1,3})\s*([.:;])", r"\1Câu \2:", out)
    out = re.sub(r"(?im)(^|\n|\s)C[âầấẩẫậăằắẳẵặ][uụùúủũ]\s*\\\(\s*(\d{1,3})\s*[:;.]?\s*\\\)", r"\1Câu \2:", out)
    # 6. Normalize option markers left slightly garbled by pen circles or missing dots:
    #    `( ( A ) 24`, `( B . )`, `A \(2+2024i\)`, `c. \((-\infty; 2)\)`, `A, (0; 5)`.
    out = re.sub(r"(?m)(^|\s)\(\s*\(?\s*([A-D])\s*[.)]?\s*\)\s*", r"\1\2. ", out)
    out = re.sub(r"(?m)(^|\s)([A-D])\s*,\s*(?=\\\(|[0-9\-])", r"\1\2. ", out)
    out = re.sub(r"(?m)(^|\s)([A-D])\s+(?=\\\()", r"\1\2. ", out)
    out = re.sub(r"(?m)(^|\s)c\s*[.]\s*(?=\\\(|[0-9\-])", r"\1C. ", out)
    # Clean whitespace while keeping line breaks.
    lines = [re.sub(r"[ \t]{2,}", " ", line).strip() for line in out.splitlines()]
    return "\n".join(line for line in lines if line)


def recognize_pages_with_pix2text(
    page_images: list[Image.Image],
    *,
    subject: str = "math",
    on_progress: ProgressCallback | None = None,
    progress_start: int = 15,
    progress_end: int = 80,
    timeout_per_page: int = 180,
    stall_timeout: int = 90,
    repo_root: Path | None = None,
) -> list[str]:
    """Run isolated Pix2Text OCR on `page_images` with real watchdog timeout and per-block progress."""
    if not page_images:
        return []
    py_exe = rich_ocr_python(repo_root)
    if py_exe is None:
        raise RuntimeError("Chưa cài môi trường Pix2Text OCR cục bộ (.venv-ocr).")
    if not RUNNER_SCRIPT.is_file():
        raise RuntimeError(f"Thiếu script runner Pix2Text: {RUNNER_SCRIPT}")

    total = len(page_images)
    with _RICH_OCR_LOCK:
        with tempfile.TemporaryDirectory(prefix="testtap-p2t-") as tmpdir:
            tmp = Path(tmpdir)
            for idx, img in enumerate(page_images, start=1):
                img.convert("RGB").save(tmp / f"page_{idx:04d}.png", format="PNG")

            if on_progress is not None:
                on_progress(f"Đang nạp mô hình Pix2Text (DocLayout + Toán LaTeX) cho {total} trang…", progress_start)

            env = os.environ.copy()
            env["PYTHONIOENCODING"] = "utf-8"
            env["PYTHONUTF8"] = "1"
            cmd = [str(py_exe), str(RUNNER_SCRIPT), "--input-dir", str(tmp), "--subject", subject]
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
            )

            assert proc.stderr is not None and proc.stdout is not None
            stdout_chunks: list[str] = []
            stderr_lines: list[str] = []
            state = {
                "last_activity": time.monotonic(),
                "device_tag": "",
            }
            state_lock = threading.Lock()

            def _drain_stdout() -> None:
                assert proc.stdout is not None
                stdout_chunks.append(proc.stdout.read())

            def _drain_stderr() -> None:
                assert proc.stderr is not None
                for line in proc.stderr:
                    stderr_lines.append(line)
                    stripped = line.strip()
                    with state_lock:
                        state["last_activity"] = time.monotonic()
                        if stripped.startswith("DEVICE:"):
                            raw_dev = stripped[len("DEVICE:") :].split("|", 1)[0].strip()
                            state["device_tag"] = "GPU" if raw_dev.startswith("cuda") else "CPU"
                        dev_tag = state["device_tag"]

                    m_blk = re.match(r"^PROGRESS:(\d+):(\d+):(\d+):(\d+)$", stripped)
                    if m_blk and on_progress is not None:
                        cur_pg, tot_pg = int(m_blk.group(1)), max(1, int(m_blk.group(2)))
                        cur_blk, tot_blk = int(m_blk.group(3)), max(1, int(m_blk.group(4)))
                        frac = ((cur_pg - 1) + (cur_blk / tot_blk)) / tot_pg
                        pct = progress_start + int(frac * max(1, progress_end - progress_start))
                        tag_str = f" ({dev_tag})" if dev_tag else ""
                        if cur_blk == 0:
                            on_progress(
                                f"Đang tách bố cục Pix2Text{tag_str} trang {cur_pg}/{tot_pg}…",
                                pct,
                            )
                        else:
                            on_progress(
                                f"Đang nhận dạng Pix2Text{tag_str} trang {cur_pg}/{tot_pg} · khối {cur_blk}/{tot_blk}…",
                                pct,
                            )
                        continue

                    m_pg = re.match(r"^PROGRESS:(\d+):(\d+)$", stripped)
                    if m_pg and on_progress is not None:
                        cur_pg, tot_pg = int(m_pg.group(1)), max(1, int(m_pg.group(2)))
                        pct = progress_start + int(((cur_pg - 1) / tot_pg) * max(1, progress_end - progress_start))
                        tag_str = f" ({dev_tag})" if dev_tag else ""
                        on_progress(
                            f"Đang nhận dạng Pix2Text{tag_str} trang {cur_pg}/{tot_pg}…",
                            pct,
                        )

            out_thread = threading.Thread(target=_drain_stdout, daemon=True)
            err_thread = threading.Thread(target=_drain_stderr, daemon=True)
            out_thread.start()
            err_thread.start()

            start_mono = time.monotonic()
            max_total_sec = max(1, int(timeout_per_page) * total)
            max_stall_sec = max(1, int(stall_timeout))
            timed_out_reason = ""

            try:
                while proc.poll() is None:
                    now = time.monotonic()
                    with state_lock:
                        idle_sec = now - state["last_activity"]
                    total_sec = now - start_mono
                    if total_sec > max_total_sec:
                        timed_out_reason = f"Pix2Text OCR vượt quá tổng thời gian chờ ({max_total_sec}s)."
                        _kill_process_tree(proc)
                        break
                    if idle_sec > max_stall_sec:
                        timed_out_reason = f"Pix2Text OCR không có tiến triển mới sau {max_stall_sec}s."
                        _kill_process_tree(proc)
                        break
                    time.sleep(0.25)
                rc = proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                _kill_process_tree(proc)
                rc = -1
                if not timed_out_reason:
                    timed_out_reason = f"Pix2Text OCR vượt quá tổng thời gian chờ ({max_total_sec}s)."
            finally:
                out_thread.join(timeout=5)
                err_thread.join(timeout=5)
                for pipe in (proc.stdout, proc.stderr):
                    if pipe is not None:
                        try:
                            pipe.close()
                        except Exception:
                            pass

            if timed_out_reason:
                raise RuntimeError(timed_out_reason)

            stdout_text = "".join(stdout_chunks)
            if rc != 0:
                tail = "".join(stderr_lines[-12:]).strip()
                raise RuntimeError(f"Pix2Text OCR lỗi (mã {rc}): {tail[:400]}")

            start_idx = stdout_text.find(JSON_START)
            end_idx = stdout_text.find(JSON_END)
            if start_idx == -1 or end_idx == -1 or end_idx <= start_idx:
                raise RuntimeError("Pix2Text OCR không trả về dữ liệu JSON hợp lệ.")

            payload_raw = stdout_text[start_idx + len(JSON_START) : end_idx].strip()
            payload = json.loads(payload_raw)
            pages = payload.get("pages") or []
            if len(pages) != total:
                raise RuntimeError(f"Pix2Text trả về {len(pages)}/{total} trang không khớp.")

            return [convert_pix2text_markdown_to_katex(str(item.get("text") or "")) for item in pages]
