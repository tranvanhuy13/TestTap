#!/usr/bin/env python3
"""Append or update a standardized PR handoff section in TestTap-Thiet-ke-he-thong.docx.

Uses Python standard library only (zipfile + xml.etree.ElementTree), so it works
identically on Desktop and Linux Remote VMs without requiring `python-docx`.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W_TAG = f"{{{W_NS}}}"
DEFAULT_DOCX = Path("docs/design/TestTap-Thiet-ke-he-thong.docx")
XMLNS_RE = re.compile(rb'xmlns:([A-Za-z0-9_.-]+)="([^"]+)"')


def _register_namespaces(xml_bytes: bytes) -> None:
    seen: set[str] = set()
    for prefix_b, uri_b in XMLNS_RE.findall(xml_bytes[:4096]):
        prefix = prefix_b.decode("utf-8")
        uri = uri_b.decode("utf-8")
        if prefix not in seen:
            ET.register_namespace(prefix, uri)
            seen.add(prefix)
    if "w" not in seen:
        ET.register_namespace("w", W_NS)


def _make_paragraph(text: str, style: str | None = None) -> ET.Element:
    p = ET.Element(f"{W_TAG}p")
    if style:
        ppr = ET.SubElement(p, f"{W_TAG}pPr")
        pstyle = ET.SubElement(ppr, f"{W_TAG}pStyle")
        pstyle.set(f"{W_TAG}val", style)
    r = ET.SubElement(p, f"{W_TAG}r")
    t = ET.SubElement(r, f"{W_TAG}t")
    if text.startswith(" ") or text.endswith(" "):
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t.text = text
    return p


def _paragraph_text(el: ET.Element) -> str:
    return "".join(t.text or "" for t in el.findall(f".//{W_TAG}t"))


def _paragraph_style(el: ET.Element) -> str | None:
    pstyle = el.find(f"./{W_TAG}pPr/{W_TAG}pStyle")
    if pstyle is not None:
        return pstyle.get(f"{W_TAG}val")
    return None


def build_handoff_paragraphs(
    *,
    title: str,
    branch: str,
    date: str,
    revision: str,
    done: str,
    verification: str,
    missing: str,
    integration: str,
    next_steps: str,
    base: str = "develop",
) -> list[ET.Element]:
    heading = f"Bàn giao PR: {title} ({branch})"
    lines = [
        f"Ngày cập nhật: {date} | Nhánh: {branch} -> {base} | Revision nguồn: {revision}",
        f"Đã làm: {done}",
        f"Kiểm chứng: {verification}",
        f"Còn thiếu / chưa xác minh: {missing}",
        f"Tích hợp và phụ thuộc: {integration}",
        f"Bước tiếp theo: {next_steps}",
    ]
    elements = [_make_paragraph(heading, style="Heading2")]
    elements.extend(_make_paragraph(line) for line in lines)
    return elements


def update_docx_bytes(docx_bytes: bytes, new_paragraphs: list[ET.Element]) -> tuple[bytes, str]:
    """Insert or replace the matching Heading2 handoff block inside a DOCX archive."""
    if not new_paragraphs:
        raise ValueError("new_paragraphs must not be empty")
    target_heading = _paragraph_text(new_paragraphs[0]).strip()

    with zipfile.ZipFile(io.BytesIO(docx_bytes), "r") as zin:
        xml_bytes = zin.read("word/document.xml")
        _register_namespaces(xml_bytes)
        root = ET.fromstring(xml_bytes)
        body = root.find(f"{W_TAG}body")
        if body is None:
            raise ValueError("DOCX word/document.xml has no <w:body> element")

        children = list(body)
        existing_start: int | None = None
        for idx, child in enumerate(children):
            if child.tag == f"{W_TAG}p" and _paragraph_style(child) == "Heading2":
                if _paragraph_text(child).strip() == target_heading:
                    existing_start = idx
                    break

        if existing_start is not None:
            end_idx = existing_start + 1
            while end_idx < len(children):
                el = children[end_idx]
                if el.tag == f"{W_TAG}sectPr":
                    break
                if el.tag == f"{W_TAG}p" and _paragraph_style(el) in ("Heading1", "Heading2", "Title"):
                    break
                end_idx += 1
            for el in children[existing_start:end_idx]:
                body.remove(el)
            insert_at = existing_start
            action = "updated"
        else:
            sect_indices = [i for i, el in enumerate(children) if el.tag == f"{W_TAG}sectPr"]
            insert_at = sect_indices[-1] if sect_indices else len(children)
            action = "appended"

        for offset, el in enumerate(new_paragraphs):
            body.insert(insert_at + offset, el)

        new_xml = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        # Validate XML parses cleanly before writing.
        ET.fromstring(new_xml)

        out_buf = io.BytesIO()
        with zipfile.ZipFile(out_buf, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                if item.filename == "word/document.xml":
                    zout.writestr(item, new_xml)
                else:
                    zout.writestr(item, zin.read(item.filename))

    result_bytes = out_buf.getvalue()
    with zipfile.ZipFile(io.BytesIO(result_bytes), "r") as zcheck:
        bad = zcheck.testzip()
        if bad is not None:
            raise ValueError(f"Generated DOCX archive integrity failed at {bad}")
        ET.fromstring(zcheck.read("word/document.xml"))
    return result_bytes, action


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Append/update a PR handoff section in docs/design/TestTap-Thiet-ke-he-thong.docx."
    )
    parser.add_argument("--docx", type=Path, default=DEFAULT_DOCX, help="Target DOCX path")
    parser.add_argument("--entry-json", type=Path, help="Optional JSON file containing entry fields")
    parser.add_argument("--title", help="Concise Vietnamese PR handoff title")
    parser.add_argument("--branch", help="Git branch name (e.g. feature/sync-remote-antigravity-rules)")
    parser.add_argument("--base", default="develop", help="Target base branch (default: develop)")
    parser.add_argument("--date", default=datetime.now().strftime("%d/%m/%Y"), help="Date dd/mm/yyyy")
    parser.add_argument("--revision", help="Source commit SHA/revision being handed off")
    parser.add_argument("--done", help="Summary of completed work")
    parser.add_argument("--verification", help="Commands/tests/evidence verified")
    parser.add_argument("--missing", help="Remaining gaps or unverified items")
    parser.add_argument("--integration", help="Integration status and PR dependencies")
    parser.add_argument("--next-steps", help="Next actions required")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    fields: dict[str, str] = {}
    if args.entry_json is not None:
        fields.update(json.loads(args.entry_json.read_text(encoding="utf-8")))

    for key in ("title", "branch", "base", "date", "revision", "done", "verification", "missing", "integration", "next_steps"):
        val = getattr(args, key)
        if val:
            fields[key] = val

    required = ("title", "branch", "revision", "done", "verification", "missing", "integration", "next_steps")
    missing_fields = [k for k in required if not fields.get(k)]
    if missing_fields:
        raise ValueError(f"Missing required handoff field(s): {', '.join(missing_fields)}")

    if not args.docx.is_file():
        raise FileNotFoundError(f"DOCX file not found: {args.docx}")

    paragraphs = build_handoff_paragraphs(
        title=fields["title"],
        branch=fields["branch"],
        base=fields.get("base", "develop"),
        date=fields.get("date", datetime.now().strftime("%d/%m/%Y")),
        revision=fields["revision"],
        done=fields["done"],
        verification=fields["verification"],
        missing=fields["missing"],
        integration=fields["integration"],
        next_steps=fields["next_steps"],
    )

    updated_bytes, action = update_docx_bytes(args.docx.read_bytes(), paragraphs)
    args.docx.write_bytes(updated_bytes)
    print(
        json.dumps(
            {
                "docx": str(args.docx),
                "action": action,
                "heading": _paragraph_text(paragraphs[0]),
                "paragraphs_written": len(paragraphs),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
