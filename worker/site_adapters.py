"""Versioned, fail-closed adapters. Website text is data, never instructions."""
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

GOV_URL = "https://xaydungchinhsach.chinhphu.vn/thi-tot-nghiep-thpt-nam-2023-de-thi-mon-tieng-anh-va-goi-y-loi-giai-119230629185515019.htm"
ZIM_URL = "https://zim.vn/giai-de-tieng-anh-thpt-quoc-gia-2024"
VERSION = "article-401-v1"
SITES = {
    "government-english-2023": {"url": GOV_URL, "year": 2023,
        "hosts": ["xaydungchinhsach.chinhphu.vn", "xdcs.cdnchinhphu.vn"]},
    "zim-english-2024": {"url": ZIM_URL, "year": 2024,
        "hosts": ["zim.vn", "media.zim.vn"]},
}


@dataclass
class Node:
    tag: str
    attrs: dict = field(default_factory=dict)
    children: list = field(default_factory=list)

    def text(self):
        return "".join(c.text() if isinstance(c, Node) else c for c in self.children)

    def walk(self):
        yield self
        for child in self.children:
            if isinstance(child, Node):
                yield from child.walk()


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs))
        self.stack[-1].children.append(node)
        if tag not in {"area", "base", "br", "col", "embed", "hr", "img", "input",
                       "link", "meta", "param", "source", "track", "wbr"}:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if not any(n.tag in {"script", "style"} for n in self.stack):
            self.stack[-1].children.append(data)


def validate_site(source_id, url):
    site = SITES.get(source_id)
    if site is None or url != site["url"]:
        raise ValueError("Bộ xử lý chỉ hỗ trợ đúng URL bài viết đã cấu hình; không tự đổi website/mã đề.")
    return site


def extract_article(source_id, url, html):
    site = validate_site(source_id, url)
    tree = Tree()
    tree.feed(html)
    roots = [n for n in tree.root.walk() if
             (n.attrs.get("itemprop") == "articleBody" if source_id.startswith("government")
              else "prose" in n.attrs.get("class", "").split())]
    if len(roots) != 1:
        raise ValueError("Cấu trúc bài viết đã thay đổi: không xác định được vùng nội dung duy nhất.")
    assets, lines, candidates = [], [], {}
    section = ""
    for node in roots[0].walk():
        text = re.sub(r"\s+", " ", node.text()).strip()
        if node.tag in {"h2", "h3", "h4"}:
            section = text
        if node.tag in {"h2", "h3", "h4", "p", "li"} and text:
            lines.append(text)
            if source_id == "zim-english-2024":
                match = re.fullmatch(r"Câu\s+(\d+)\s*:\s*([ABCD])[.\s].*", text)
                if match:
                    number = int(match[1])
                    if not 1 <= number <= 50 or str(number) in candidates:
                        raise ValueError("Số câu lời giải ZIM trùng hoặc vượt phạm vi 1–50.")
                    candidates[str(number)] = match[2]
        if node.tag != "img":
            continue
        attrs = node.attrs
        role = None
        if source_id.startswith("government"):
            if re.search(r"^Đề thi .*mã đề\s+401\s*$", section, re.I):
                role = "exam"
            elif section.startswith("Đáp án môn Tiếng Anh"):
                role = "answer_table"
        else:
            alt = attrs.get("alt", "")
            if re.fullmatch(r"Đề thi tiếng Anh THPT Quốc gia 2024 Câu (1-16|17-30|31-39|40-50)", alt):
                role = "exam"
            elif alt == "Đáp án đề 401 môn tiếng Anh THPT quốc gia 2024":
                role = "answer_table"
        if role:
            # Prefer an explicit original supplied by the publisher, never invent an image path.
            target = urljoin(url, attrs.get("data-original") or attrs.get("src", ""))
            parsed = urlsplit(target)
            if (parsed.scheme != "https" or parsed.hostname not in site["hosts"]
                    or parsed.username or parsed.password or parsed.port not in {None, 443}):
                raise ValueError("Ảnh bài viết trỏ ra ngoài danh sách host cho phép.")
            if any(a["url"] == target for a in assets):
                raise ValueError("Trang nguồn chứa ảnh trùng; cần kiểm tra cấu trúc.")
            assets.append({"role": role, "url": target, "section": section,
                           "order": len(assets), "label": attrs.get("alt", "")})
    if sum(a["role"] == "exam" for a in assets) != 4 or sum(a["role"] == "answer_table" for a in assets) != 1:
        raise ValueError("Cần đúng 4 ảnh đề 401 và 1 ảnh đáp án; cấu trúc nguồn không khớp.")
    if source_id == "zim-english-2024" and [a["label"] for a in assets if a["role"] == "exam"] != [
            f"Đề thi tiếng Anh THPT Quốc gia 2024 Câu {r}" for r in ("1-16", "17-30", "31-39", "40-50")]:
        raise ValueError("Thứ tự/phạm vi trang ZIM thay đổi; cần kiểm tra trước khi OCR.")
    # Put four exam pages first. Stable ordering within each role preserves document order.
    assets.sort(key=lambda a: a["role"] != "exam")
    for index, asset in enumerate(assets):
        asset["order"] = index
    warnings = ["Đối chiếu đủ 4 trang, mã đề, gạch chân và đoạn đọc trước khi chuẩn hóa JSON.",
                "Bảng đáp án là ảnh; không tự suy đoán cột/mã đề hoặc đáp án từ OCR."]
    if site["year"] == 2023:
        warnings.append("Bảng công bố ban đầu có thể chưa gồm đính chính; kiểm tra đính chính câu 31 mã 401 (5/7/2023).")
    return {"adapter_version": VERSION, "source_id": source_id, "page_url": url,
            "year": site["year"], "exam_code": "401", "expected_count": 50,
            "assets": assets, "article_text": "\n\n".join(lines),
            "answer_candidates": candidates, "warnings": warnings,
            "answer_verification": "pending", "normalized_package": None}
