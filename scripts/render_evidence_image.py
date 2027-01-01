#!/usr/bin/env python3
"""Render clean PNG verification evidence images for non-UI TestTap PR Artifacts.

Uses Pillow (already locked in pyproject.toml) with cross-platform font lookup
(Linux DejaVu/Liberation, Windows Consolas/Arial, macOS Menlo/Helvetica) and
automatic secret redaction.
"""

from __future__ import annotations

import argparse
import re
import sys
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES_MONO = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    "/usr/share/fonts/truetype/ubuntu/UbuntuMono-R.ttf",
    "C:/Windows/Fonts/consola.ttf",
    "C:/Windows/Fonts/cour.ttf",
    "/System/Library/Fonts/Menlo.ttc",
]

FONT_CANDIDATES_SANS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
]

SECRET_PATTERNS = [
    (re.compile(r"\b(gh[pousr]_[A-Za-z0-9_]{10,})\b"), "[REDACTED_GH_TOKEN]"),
    (re.compile(r"\b(github_pat_[A-Za-z0-9_]{10,})\b"), "[REDACTED_GH_PAT]"),
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/=-]{12,}", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(X-TestTap-Gateway:\s*)(\S+)", re.IGNORECASE), r"\1[REDACTED]"),
]


def redact_secrets(text: str) -> str:
    cleaned = text
    for pattern, repl in SECRET_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    return cleaned


def _load_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in candidates:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def render_evidence_png(
    *,
    title: str,
    subtitle: str,
    body_text: str,
    output_path: Path,
    width: int = 1400,
    max_cols: int = 112,
) -> Path:
    safe_title = redact_secrets(title).strip()
    safe_subtitle = redact_secrets(subtitle).strip()
    safe_body = redact_secrets(body_text).replace("\r\n", "\n").replace("\r", "\n")

    wrapped_lines: list[str] = []
    for raw_line in safe_body.splitlines():
        if not raw_line.strip():
            wrapped_lines.append("")
            continue
        wrapped_lines.extend(
            textwrap.wrap(
                raw_line,
                width=max_cols,
                replace_whitespace=False,
                drop_whitespace=False,
                break_long_words=True,
            )
            or [""]
        )
    if not wrapped_lines:
        wrapped_lines = ["(no output)"]

    title_font = _load_font(FONT_CANDIDATES_SANS, 26)
    sub_font = _load_font(FONT_CANDIDATES_MONO, 16)
    body_font = _load_font(FONT_CANDIDATES_MONO, 16)

    padding_x = 40
    header_h = 112
    line_h = 24
    bottom_pad = 40
    height = max(320, header_h + 24 + len(wrapped_lines) * line_h + bottom_pad)

    img = Image.new("RGB", (width, height), "#0F172A")
    draw = ImageDraw.Draw(img)

    # Header bar
    draw.rectangle([(0, 0), (width, header_h)], fill="#1E293B")
    draw.line([(0, header_h), (width, header_h)], fill="#334155", width=2)
    draw.text((padding_x, 24), safe_title, font=title_font, fill="#F8FAFC")
    draw.text((padding_x, 66), safe_subtitle, font=sub_font, fill="#94A3B8")

    # Body lines with gentle status highlighting
    y = header_h + 24
    for line in wrapped_lines:
        color = "#E2E8F0"
        upper = line.upper()
        if "PASS" in upper or "OK" == upper.strip() or "SUCCESS" in upper or line.lstrip().startswith("[x]"):
            color = "#86EFAC"
        elif "FAIL" in upper or "ERROR" in upper:
            color = "#FCA5A5"
        elif line.startswith("===") or line.startswith("##") or line.startswith("$ "):
            color = "#93C5FD"
        draw.text((padding_x, y), line, font=body_font, fill=color)
        y += line_h

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, format="PNG")
    return output_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Render verification output to PNG evidence.")
    parser.add_argument("--title", required=True, help="Header title for the evidence image")
    parser.add_argument("--subtitle", default="", help="Subtitle (revision, command, environment)")
    parser.add_argument("--input-file", type=Path, help="Input text file (reads stdin if omitted)")
    parser.add_argument("--output", type=Path, required=True, help="Output PNG path")
    parser.add_argument("--width", type=int, default=1400, help="Image width in pixels")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.input_file is not None:
        text = args.input_file.read_text(encoding="utf-8")
    else:
        text = sys.stdin.read()

    out = render_evidence_png(
        title=args.title,
        subtitle=args.subtitle,
        body_text=text,
        output_path=args.output,
        width=args.width,
    )
    print(f"Wrote evidence image: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
