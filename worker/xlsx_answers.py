"""Minimal, stdlib-only XLSX multi-code answer table parser with zip-bomb bounds."""
import io
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

MAX_XLSX_BYTES = 10_000_000
MAX_UNCOMPRESSED_BYTES = 30_000_000
MAX_SHEETS = 12
NS = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _col_index(cell_ref: str) -> int:
    match = re.match(r"([A-Z]+)", cell_ref or "")
    if not match:
        return 0
    total = 0
    for ch in match.group(1):
        total = total * 26 + (ord(ch) - ord("A") + 1)
    return total - 1


def _read_bounded(zf: zipfile.ZipFile, name: str, limit: int) -> bytes:
    info = zf.getinfo(name)
    if info.file_size > limit:
        raise ValueError("Tệp XLSX vượt giới hạn kích thước giải nén.")
    data = zf.read(name)
    if len(data) > limit:
        raise ValueError("Tệp XLSX vượt giới hạn kích thước giải nén.")
    return data


def _shared_strings(zf: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    raw = _read_bounded(zf, "xl/sharedStrings.xml", MAX_UNCOMPRESSED_BYTES)
    root = ET.fromstring(raw)
    values = []
    for si in root.findall("main:si", NS):
        parts = [node.text or "" for node in si.findall(".//main:t", NS)]
        values.append("".join(parts))
    return values


def _sheet_rows(zf: zipfile.ZipFile, sheet_path: str, shared: list[str]) -> list[list[str]]:
    raw = _read_bounded(zf, sheet_path, MAX_UNCOMPRESSED_BYTES)
    root = ET.fromstring(raw)
    rows = []
    for row in root.findall(".//main:sheetData/main:row", NS):
        cells: dict[int, str] = {}
        for cell in row.findall("main:c", NS):
            col = _col_index(cell.attrib.get("r", ""))
            kind = cell.attrib.get("t", "")
            if kind == "inlineStr":
                text = "".join(t.text or "" for t in cell.findall(".//main:t", NS))
            else:
                v = cell.find("main:v", NS)
                if v is None or v.text is None:
                    text = ""
                elif kind == "s":
                    idx = int(v.text)
                    text = shared[idx] if 0 <= idx < len(shared) else ""
                else:
                    text = v.text
            cells[col] = text.strip()
        if cells:
            width = max(cells) + 1
            rows.append([cells.get(i, "") for i in range(width)])
        else:
            rows.append([])
    return rows


def _normalize_code(value: str) -> str:
    cleaned = re.sub(r"(?i)^\s*(?:mã\s*đề(?:\s*thi)?|exam\s*code|đề)\s*[:：#-]?\s*", "", (value or "").strip())
    return cleaned.strip()


def _parse_int(value: str) -> int | None:
    cleaned = re.sub(r"(?i)^(?:câu|question|q)\s*", "", (value or "").strip()).rstrip(".:")
    if re.fullmatch(r"\d+(?:\.0+)?", cleaned):
        return int(float(cleaned))
    return None


def parse_xlsx_answers(path_or_bytes, exam_code: str) -> tuple[dict[int, tuple[str, int]], list[str]]:
    """Extract {question_number: (answer_letter, sheet_index)} for exam_code from an XLSX table."""
    if isinstance(path_or_bytes, (bytes, bytearray)):
        data = bytes(path_or_bytes)
    else:
        data = Path(path_or_bytes).read_bytes()
    if len(data) > MAX_XLSX_BYTES or not data.startswith(b"PK\x03\x04"):
        raise ValueError("File XLSX vượt 10 MB hoặc không đúng định dạng ZIP/XLSX.")

    answers: dict[int, tuple[str, int]] = {}
    duplicates: set[int] = set()
    issues: list[str] = []
    matched_code = False
    target_code = _normalize_code(exam_code).lower()

    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        total_uncompressed = sum(info.file_size for info in zf.infolist())
        if total_uncompressed > MAX_UNCOMPRESSED_BYTES:
            raise ValueError("Nội dung giải nén XLSX vượt 30 MB.")
        shared = _shared_strings(zf)
        sheets = sorted(name for name in zf.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name))
        if not sheets or len(sheets) > MAX_SHEETS:
            raise ValueError("Số sheet XLSX không hợp lệ (1–12).")

        for sheet_num, sheet_path in enumerate(sheets, 1):
            rows = _sheet_rows(zf, sheet_path, shared)
            code_col: int | None = None
            question_col: int | None = None
            for row in rows:
                if code_col is None:
                    for col_idx, cell in enumerate(row):
                        if _normalize_code(cell).lower() == target_code and target_code:
                            code_col = col_idx
                            matched_code = True
                            break
                    if code_col is not None:
                        for col_idx, cell in enumerate(row):
                            if col_idx == code_col:
                                continue
                            if re.search(r"(?i)(?:câu|stt|question)", cell):
                                question_col = col_idx
                                break
                        if question_col is None and code_col > 0:
                            question_col = 0
                        continue
                else:
                    if question_col is None or code_col >= len(row) or question_col >= len(row):
                        continue
                    q_num = _parse_int(row[question_col])
                    ans = row[code_col].strip().upper()
                    if q_num is not None and ans in {"A", "B", "C", "D"}:
                        if q_num in answers:
                            issues.append(f"q{q_num}: duplicate_answer")
                            duplicates.add(q_num)
                        answers[q_num] = (ans, sheet_num)

    if not matched_code:
        issues.append("answers: missing_or_mismatched_exam_code")
        answers.clear()
    for q_num in duplicates:
        answers.pop(q_num, None)
    return answers, sorted(set(issues))
