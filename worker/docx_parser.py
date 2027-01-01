"""Zero-RPD DOCX exam & answer-key parser with Word OMML -> LaTeX and embedded figure extraction.

Pure Python standard library (zipfile + xml.etree.ElementTree) plus Pillow.
Never uses external network calls or AI quota.
"""

from __future__ import annotations

import base64
import io
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

MAX_DOCX_BYTES = 15 * 1024 * 1024
MAX_UNCOMPRESSED_BYTES = 45 * 1024 * 1024
MAX_MEDIA_FILES = 200
MAX_ASSET_WIDTH = 1200

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
V_NS = "urn:schemas-microsoft-com:vml"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"

QUESTION_PREFIX_RE = re.compile(r"(?i)^\s*[.•·\-*]?\s*(?:Câu|Question)\s+(\d+)\s*[.:]?")

UNICODE_TO_LATEX = {
    "∀": r"\forall ",
    "∃": r"\exists ",
    "∈": r"\in ",
    "∉": r"\notin ",
    "∞": r"\infty ",
    "≤": r"\le ",
    "≥": r"\ge ",
    "≠": r"\ne ",
    "≈": r"\approx ",
    "±": r"\pm ",
    "∓": r"\mp ",
    "×": r"\times ",
    "·": r"\cdot ",
    "÷": r"\div ",
    "ℝ": r"\mathbb{R}",
    "ℤ": r"\mathbb{Z}",
    "ℕ": r"\mathbb{N}",
    "ℚ": r"\mathbb{Q}",
    "ℂ": r"\mathbb{C}",
    "π": r"\pi ",
    "α": r"\alpha ",
    "β": r"\beta ",
    "γ": r"\gamma ",
    "δ": r"\delta ",
    "Δ": r"\Delta ",
    "λ": r"\lambda ",
    "μ": r"\mu ",
    "ω": r"\omega ",
    "Ω": r"\Omega ",
    "φ": r"\varphi ",
    "θ": r"\theta ",
    "→": r"\to ",
    "⇒": r"\Rightarrow ",
    "⇔": r"\Leftrightarrow ",
    "⊂": r"\subset ",
    "⊆": r"\subseteq ",
    "∪": r"\cup ",
    "∩": r"\cap ",
    "∅": r"\emptyset ",
    "−": "-",
    "–": "-",
    "—": "-",
}

NARY_OPERATORS = {
    "∫": r"\int",
    "∬": r"\iint",
    "∮": r"\oint",
    "∑": r"\sum",
    "∏": r"\prod",
    "⋃": r"\bigcup",
    "⋂": r"\bigcap",
}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def is_docx_bytes(data: bytes) -> bool:
    """Return True if bytes represent a ZIP archive containing word/document.xml."""
    if not data or len(data) > MAX_DOCX_BYTES or not data.startswith(b"PK\x03\x04"):
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            return "word/document.xml" in zf.namelist()
    except zipfile.BadZipFile:
        return False


def _read_bounded(zf: zipfile.ZipFile, name: str, limit: int = MAX_UNCOMPRESSED_BYTES) -> bytes:
    info = zf.getinfo(name)
    if info.file_size > limit:
        raise ValueError(f"Thành phần {name} trong file DOCX vượt giới hạn dung lượng.")
    with zf.open(info, "r") as fh:
        raw = fh.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"Thành phần {name} trong file DOCX vượt giới hạn dung lượng.")
    return raw


def _escape_math_text(text: str) -> str:
    out = []
    for ch in text:
        out.append(UNICODE_TO_LATEX.get(ch, ch))
    return "".join(out)


def omml_to_latex(node: ET.Element) -> str:
    """Convert a Word OMML (<m:oMath> / <m:oMathPara> / child) element into KaTeX-compatible LaTeX."""
    name = _local(node.tag)

    if name == "t":
        return _escape_math_text(node.text or "")

    if name == "r":
        return "".join(omml_to_latex(child) for child in node if _local(child.tag) == "t")

    if name in {"oMath", "oMathPara", "e", "num", "den", "sub", "sup", "deg", "lim", "fName"}:
        return "".join(omml_to_latex(child) for child in node)

    if name == "f":
        num = node.find(f"{{{M_NS}}}num")
        den = node.find(f"{{{M_NS}}}den")
        num_s = omml_to_latex(num).strip() if num is not None else ""
        den_s = omml_to_latex(den).strip() if den is not None else ""
        return rf"\frac{{{num_s}}}{{{den_s}}}"

    if name == "sSup":
        base = node.find(f"{{{M_NS}}}e")
        sup = node.find(f"{{{M_NS}}}sup")
        b = omml_to_latex(base).strip() if base is not None else ""
        s = omml_to_latex(sup).strip() if sup is not None else ""
        return f"{b}^{{{s}}}" if s else b

    if name == "sSub":
        base = node.find(f"{{{M_NS}}}e")
        sub = node.find(f"{{{M_NS}}}sub")
        b = omml_to_latex(base).strip() if base is not None else ""
        s = omml_to_latex(sub).strip() if sub is not None else ""
        return f"{b}_{{{s}}}" if s else b

    if name == "sSubSup":
        base = node.find(f"{{{M_NS}}}e")
        sub = node.find(f"{{{M_NS}}}sub")
        sup = node.find(f"{{{M_NS}}}sup")
        b = omml_to_latex(base).strip() if base is not None else ""
        sb = omml_to_latex(sub).strip() if sub is not None else ""
        sp = omml_to_latex(sup).strip() if sup is not None else ""
        res = b
        if sb:
            res += f"_{{{sb}}}"
        if sp:
            res += f"^{{{sp}}}"
        return res

    if name == "rad":
        deg = node.find(f"{{{M_NS}}}deg")
        base = node.find(f"{{{M_NS}}}e")
        d = omml_to_latex(deg).strip() if deg is not None else ""
        b = omml_to_latex(base).strip() if base is not None else ""
        return rf"\sqrt[{d}]{{{b}}}" if d else rf"\sqrt{{{b}}}"

    if name == "nary":
        pr = node.find(f"{{{M_NS}}}naryPr")
        chr_el = pr.find(f"{{{M_NS}}}chr") if pr is not None else None
        op_char = chr_el.attrib.get(f"{{{M_NS}}}val", "∫") if chr_el is not None else "∫"
        op = NARY_OPERATORS.get(op_char, r"\int")
        sub = node.find(f"{{{M_NS}}}sub")
        sup = node.find(f"{{{M_NS}}}sup")
        body = node.find(f"{{{M_NS}}}e")
        sb = omml_to_latex(sub).strip() if sub is not None else ""
        sp = omml_to_latex(sup).strip() if sup is not None else ""
        b = omml_to_latex(body).strip() if body is not None else ""
        parts = [op]
        if sb:
            parts.append(f"_{{{sb}}}")
        if sp:
            parts.append(f"^{{{sp}}}")
        if b:
            parts.append(f" {b}")
        return "".join(parts)

    if name == "d":
        pr = node.find(f"{{{M_NS}}}dPr")
        beg_el = pr.find(f"{{{M_NS}}}begChr") if pr is not None else None
        end_el = pr.find(f"{{{M_NS}}}endChr") if pr is not None else None
        sep_el = pr.find(f"{{{M_NS}}}sepChr") if pr is not None else None
        beg = beg_el.attrib.get(f"{{{M_NS}}}val", "(") if beg_el is not None else "("
        end = end_el.attrib.get(f"{{{M_NS}}}val", ")") if end_el is not None else ")"
        sep = sep_el.attrib.get(f"{{{M_NS}}}val", "|") if sep_el is not None else "|"
        items = [omml_to_latex(child).strip() for child in node if _local(child.tag) == "e"]
        if beg == "{" and end == "" and len(items) >= 1:
            return r"\begin{cases}" + r" \\ ".join(items) + r"\end{cases}"
        beg_tex = r"\{" if beg == "{" else beg
        end_tex = r"\}" if end == "}" else end
        return f"{beg_tex}{sep.join(items)}{end_tex}"

    if name in {"limLow", "limUpp"}:
        base = node.find(f"{{{M_NS}}}e")
        lim = node.find(f"{{{M_NS}}}lim")
        b = omml_to_latex(base).strip() if base is not None else ""
        l = omml_to_latex(lim).strip() if lim is not None else ""
        if b.lower() == "lim":
            b = r"\lim"
        return f"{b}_{{{l}}}" if name == "limLow" else f"{b}^{{{l}}}"

    if name == "func":
        fname = node.find(f"{{{M_NS}}}fName")
        body = node.find(f"{{{M_NS}}}e")
        f_s = omml_to_latex(fname).strip() if fname is not None else ""
        b_s = omml_to_latex(body).strip() if body is not None else ""
        return f"{f_s} {b_s}".strip()

    if name == "acc":
        pr = node.find(f"{{{M_NS}}}accPr")
        chr_el = pr.find(f"{{{M_NS}}}chr") if pr is not None else None
        mark = chr_el.attrib.get(f"{{{M_NS}}}val", "") if chr_el is not None else ""
        body = node.find(f"{{{M_NS}}}e")
        b = omml_to_latex(body).strip() if body is not None else ""
        if mark in {"→", "\u20d7", "\u20d1"}:
            return rf"\vec{{{b}}}"
        if mark in {"^", "\u0302"}:
            return rf"\hat{{{b}}}"
        return rf"\overline{{{b}}}"

    if name == "bar":
        body = node.find(f"{{{M_NS}}}e")
        b = omml_to_latex(body).strip() if body is not None else ""
        return rf"\overline{{{b}}}"

    if name == "m":
        rows = []
        for mr in node.findall(f"{{{M_NS}}}mr"):
            cells = [omml_to_latex(e).strip() for e in mr.findall(f"{{{M_NS}}}e")]
            rows.append(" & ".join(cells))
        return r"\begin{matrix}" + r" \\ ".join(rows) + r"\end{matrix}"

    if name == "eqArr":
        rows = [omml_to_latex(e).strip() for e in node.findall(f"{{{M_NS}}}e")]
        return r"\begin{aligned}" + r" \\ ".join(rows) + r"\end{aligned}"

    # Generic fallback for wrappers (box, groupChr, borderBox, etc.)
    return "".join(omml_to_latex(child) for child in node if not _local(child.tag).endswith("Pr"))


def _load_image_rels(zf: zipfile.ZipFile) -> dict[str, str]:
    rels_name = "word/_rels/document.xml.rels"
    if rels_name not in zf.namelist():
        return {}
    root = ET.fromstring(_read_bounded(zf, rels_name, 5 * 1024 * 1024))
    mapping: dict[str, str] = {}
    for rel in root.findall(f"{{{REL_NS}}}Relationship"):
        rid = rel.attrib.get("Id", "")
        target = rel.attrib.get("Target", "")
        if not rid or not target or target.startswith(("http://", "https://", "file:", "/")):
            continue
        resolved = posixpath.normpath(posixpath.join("word", target))
        if resolved.startswith("word/media/") and resolved in zf.namelist():
            mapping[rid] = resolved
    return mapping


def _prepare_embedded_media(zf: zipfile.ZipFile, member: str) -> dict | None:
    raw = _read_bounded(zf, member, 5 * 1024 * 1024)
    try:
        with Image.open(io.BytesIO(raw)) as img:
            if getattr(img, "n_frames", 1) != 1:
                return None
            rgb = img.convert("RGB") if img.mode not in {"RGB", "RGBA"} else img.copy()
    except Exception:
        return None
    try:
        if rgb.width < 24 or rgb.height < 20:
            return None
        if rgb.width > MAX_ASSET_WIDTH:
            ratio = MAX_ASSET_WIDTH / rgb.width
            rgb = rgb.resize((MAX_ASSET_WIDTH, max(20, int(round(rgb.height * ratio)))), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        rgb.save(buf, format="PNG", optimize=True)
        encoded = buf.getvalue()
        mime = "image/png"
        if len(encoded) > 1_500_000:
            buf = io.BytesIO()
            rgb.convert("RGB").save(buf, format="JPEG", quality=85, optimize=True)
            encoded = buf.getvalue()
            mime = "image/jpeg"
        return {
            "mime": mime,
            "data_base64": base64.b64encode(encoded).decode("ascii"),
            "width": rgb.width,
            "height": rgb.height,
        }
    finally:
        rgb.close()


def _extract_paragraph(p: ET.Element, rels: dict[str, str]) -> tuple[str, list[str]]:
    parts: list[str] = []
    media_members: list[str] = []

    def walk(el: ET.Element) -> None:
        name = _local(el.tag)
        if name in {"oMath", "oMathPara"}:
            tex = re.sub(r"\s{2,}", " ", omml_to_latex(el)).strip()
            if tex:
                parts.append(rf"\({tex}\)")
            return
        if name == "t" and el.tag == f"{{{W_NS}}}t":
            if el.text:
                parts.append(el.text)
            return
        if name == "tab":
            parts.append(" ")
            return
        if name in {"br", "cr"}:
            parts.append("\n")
            return
        if name == "blip":
            rid = el.attrib.get(f"{{{R_NS}}}embed", "")
            if rid in rels:
                media_members.append(rels[rid])
            return
        if name == "imagedata" and el.tag == f"{{{V_NS}}}imagedata":
            rid = el.attrib.get(f"{{{R_NS}}}id", "")
            if rid in rels:
                media_members.append(rels[rid])
            return
        for child in el:
            walk(child)

    walk(p)
    text = "".join(parts)
    text = re.sub(r"[ \t]+", " ", text).strip()
    return text, media_members


def parse_docx_bytes(path_or_bytes: bytes | bytearray | Path | str) -> dict:
    """Parse a DOCX file into normalized text (with LaTeX equations) and per-question embedded images."""
    if isinstance(path_or_bytes, (bytes, bytearray)):
        data = bytes(path_or_bytes)
    else:
        data = Path(path_or_bytes).read_bytes()

    if not data or len(data) > MAX_DOCX_BYTES or not data.startswith(b"PK\x03\x04"):
        raise ValueError("File DOCX vượt 15 MiB hoặc không đúng định dạng ZIP/DOCX.")

    lines: list[str] = []
    question_media_members: dict[int, list[str]] = {}
    warnings: list[str] = []
    current_q: int | None = None

    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        total_uncompressed = sum(info.file_size for info in zf.infolist())
        if total_uncompressed > MAX_UNCOMPRESSED_BYTES:
            raise ValueError("Nội dung giải nén DOCX vượt giới hạn 45 MiB.")
        if "word/document.xml" not in zf.namelist():
            raise ValueError("File DOCX thiếu word/document.xml.")
        media_count = sum(1 for name in zf.namelist() if name.startswith("word/media/"))
        if media_count > MAX_MEDIA_FILES:
            raise ValueError(f"File DOCX chứa quá nhiều ảnh nhúng (tối đa {MAX_MEDIA_FILES}).")

        rels = _load_image_rels(zf)
        doc_root = ET.fromstring(_read_bounded(zf, "word/document.xml"))
        body = doc_root.find(f"{{{W_NS}}}body")
        if body is None:
            raise ValueError("File DOCX không có nội dung body.")

        for child in body:
            tag = _local(child.tag)
            if tag == "p":
                text, media = _extract_paragraph(child, rels)
                if text:
                    q_match = QUESTION_PREFIX_RE.match(text)
                    if q_match:
                        current_q = int(q_match.group(1))
                    lines.append(text)
                if media and current_q is not None:
                    question_media_members.setdefault(current_q, []).extend(media)
            elif tag == "tbl":
                for tr in child.findall(f"{{{W_NS}}}tr"):
                    cells = []
                    row_media: list[str] = []
                    for tc in tr.findall(f"{{{W_NS}}}tc"):
                        cell_parts = []
                        for p in tc.findall(f"{{{W_NS}}}p"):
                            t, m = _extract_paragraph(p, rels)
                            if t:
                                cell_parts.append(t)
                            row_media.extend(m)
                        cells.append(" ".join(cell_parts).strip())
                    row_text = " | ".join(c for c in cells if c)
                    if row_text:
                        q_match = QUESTION_PREFIX_RE.match(row_text)
                        if q_match:
                            current_q = int(q_match.group(1))
                        lines.append(row_text)
                    if row_media and current_q is not None:
                        question_media_members.setdefault(current_q, []).extend(row_media)

        media_cache: dict[str, dict | None] = {}
        question_images: dict[int, list[dict]] = {}
        for q_num, members in question_media_members.items():
            seen = set()
            prepared_list = []
            for member in members:
                if member in seen:
                    continue
                seen.add(member)
                if member not in media_cache:
                    media_cache[member] = _prepare_embedded_media(zf, member)
                if media_cache[member] is not None:
                    prepared_list.append(media_cache[member])
            if prepared_list:
                question_images[q_num] = prepared_list

    return {
        "text": "\n".join(lines).strip(),
        "question_images": question_images,
        "warnings": warnings,
    }
