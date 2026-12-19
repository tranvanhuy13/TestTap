"""Build standalone, editable SVG handoff screens using TestTap's existing tokens.

This creates local import assets only; it does not write a Figma file.
"""
from pathlib import Path
from html import escape
import json
from datetime import date, timedelta
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/design/account-statistics"
TOKENS = {"brand": "#0b6b50", "brand-dark": "#07503d", "tint": "#edf7f1", "text": "#202923",
          "muted": "#66706b", "canvas": "#f6f8f6", "line": "#e2e7e3", "red": "#a33030", "red-tint": "#fff0ed"}
# Existing Lucide BookOpen, Search, ChevronDown, ArrowRight and AlertCircle paths.
ICONS = {
    "book": '<path d="M12 5v16"/><path d="M20.001 19A2 2 0 0 0 22 17V5a2 2 0 0 0-1.999-2L16 3.002A5 5 0 0 0 12 5a5 5 0 0 0-4-2H4a2 2 0 0 0-2 2v12a2 2 0 0 0 1.999 2H8a5 5 0 0 1 4 2 5 5 0 0 1 4-2z"/>',
    "search": '<path d="m21 21-4.34-4.34"/><circle cx="11" cy="11" r="8"/>',
    "down": '<path d="m6 9 6 6 6-6"/>',
    "arrow": '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
    "alert": '<circle cx="12" cy="12" r="10"/><path d="M12 8v4m0 4h.01"/>',
}


class Screen:
    def __init__(self, name, width, height):
        self.name, self.w, self.h = name, width, height
        self.mobile = width < 760
        self.pad = 20 if self.mobile else 48
        self.parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
                      f'<title id="title">{escape(name)}</title><desc id="desc">Thiết kế TestTap, dữ liệu tổng hợp; các lớp text và vector, không có ảnh raster.</desc>',
                      '<rect width="100%" height="100%" fill="#fff"/>']

    def group(self, name):
        self.parts.append(f'<g data-layer="{escape(name, quote=True)}">')

    def end(self):
        self.parts.append('</g>')

    def rect(self, x, y, w, h, fill="white", stroke=None, radius=8):
        fill = TOKENS.get(fill, fill)
        extra = f' stroke="{TOKENS.get(stroke, stroke)}"' if stroke else ''
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}"{extra}/>')

    def text(self, x, y, text, size=14, weight=400, color="text", anchor="start"):
        self.parts.append(f'<text x="{x}" y="{y}" font-family="Inter, Segoe UI, sans-serif" font-size="{size}" font-weight="{weight}" fill="{TOKENS.get(color, color)}" text-anchor="{anchor}">{escape(str(text))}</text>')

    def icon(self, name, x, y, size=20, color="brand"):
        self.parts.append(f'<g transform="translate({x} {y}) scale({size / 24})" fill="none" stroke="{TOKENS.get(color, color)}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</g>')

    def button(self, x, y, w, label, primary=False, disabled=False):
        self.rect(x, y, w, 44, "canvas" if disabled else "brand" if primary else "white", None if primary else "line", 6)
        self.text(x + w / 2, y + 28, label, 14, 600, "muted" if disabled else "white" if primary else "brand", "middle")

    def header(self, active, account="Học viên QA"):
        self.group("Header / TestTap shared navigation")
        p = self.pad
        self.icon("book", p, 29 if not self.mobile else 23, 26)
        self.text(p + 37, 51 if not self.mobile else 44, "TestTap.", 25, 700, "brand")
        if self.mobile:
            self.button(self.w - p - 116, 17, 116, account)
            x, y, line_y = p, 94, 116
        else:
            x, y, line_y = 320, 51, 88
            self.rect(self.w - 294, 30, 112, 26, "#fff9e8", "#e8dfbc", 4)
            self.text(self.w - 238, 47, "Bản thử nghiệm", 11, 400, "#756339", "middle")
            self.button(self.w - p - 118, 22, 118, account)
        for label, width in [("Thư viện đề", 112), ("Lịch sử", 92), ("Tiến bộ", 86)]:
            self.text(x, y, label, 14, 600 if active == label else 400, "brand" if active == label else "muted")
            if active == label:
                self.rect(x, line_y - 3, width - 30, 3, "brand", radius=0)
            x += width
        self.rect(0, line_y, self.w, 1, "line", radius=0)
        self.end()

    def heading(self, title, description, action):
        p, mobile = self.pad, self.mobile
        y = 157 if not mobile else 182
        self.group("Page heading")
        self.text(p, y - 25, "TIẾN BỘ TỪNG CHÚT" if title.startswith("Tiến") else "NHÌN LẠI CHẶNG ĐƯỜNG", 11, 600, "brand")
        self.text(p, y + 16, title, 30 if not mobile else 27, 700)
        if mobile:
            for i, line in enumerate(description):
                self.text(p, y + 49 + i * 21, line, 14, 400, "muted")
            self.button(p, y + 89, 176, action, True)
            bottom = y + 157
        else:
            self.text(p, y + 52, " ".join(description), 15, 400, "muted")
            self.button(self.w - p - 180, y + 8, 180, action, True)
            bottom = y + 94
        self.end()
        return bottom

    def filters(self, y):
        p = self.pad
        self.group("Filters / shared period and subject")
        width = (self.w - p * 2 - 14) / 2 if self.mobile else 200
        for x, label, value in [(p, "Thời gian", "30 ngày gần đây"), (p + width + (14 if self.mobile else 20), "Môn học", "Tất cả môn")]:
            self.text(x, y, label, 13, 500)
            self.rect(x, y + 12, width, 46, "white", "line", 6)
            self.text(x + 13, y + 40, value, 13)
            self.icon("down", x + width - 29, y + 26, 16, "muted")
        if self.mobile:
            self.text(p, y + 83, "Theo ngày Việt Nam (UTC+7), gồm hôm nay.", 12, 400, "muted")
            bottom = y + 108
        else:
            self.text(p + 456, y + 40, "Theo ngày Việt Nam (UTC+7), gồm hôm nay.", 13, 400, "muted")
            bottom = y + 88
        self.end()
        return bottom

    def footer(self):
        p = self.pad
        self.group("Footer / shared")
        self.rect(p, self.h - 76, self.w - 2 * p, 1, "line", radius=0)
        self.text(p, self.h - 39, "TestTap", 14, 700, "brand")
        self.text(p + 83, self.h - 39, "Một bài ngắn. Một bước tiến.", 11, 400, "muted")
        if not self.mobile:
            self.text(self.w - p, self.h - 39, "Luyện tập không cần tài khoản", 12, 400, "muted", "end")
        self.end()

    def save(self):
        self.parts.append('</svg>')
        path = OUT / (self.name + ".svg")
        path.write_text('\n'.join(self.parts), encoding="utf-8")
        root = ET.parse(path).getroot()
        ns = {"s": "http://www.w3.org/2000/svg"}
        assert not root.findall('.//s:image', ns)
        texts = root.findall('.//s:text', ns)
        assert len(texts) > 10
        return {"file": path.name, "width": self.w, "height": self.h, "textLayers": len(texts), "rasterImages": 0}


def progress(width=1440, state="populated"):
    mobile = width < 760
    height = 2160 if mobile else 1480
    if state != "populated":
        height = 1000
    s = Screen(f"progress-{width}-{state}", width, height)
    p, inner = s.pad, width - s.pad * 2
    s.header("Tiến bộ")
    y = s.heading("Tiến bộ học tập", ["Nhìn lại kết quả luyện tập", "của bạn qua từng bài."] if mobile else ["Nhìn lại kết quả luyện tập của bạn, theo môn và khoảng thời gian."], "Luyện thêm một bài")
    y = s.filters(y)
    if state != "populated":
        s.group("State / " + state)
        if state == "loading":
            s.text(p, y + 20, "Đang tải kết quả…", 14, 500, "muted")
            for i in range(4):
                w = (inner - 60) / 4
                s.rect(p + i * (w + 20), y + 52, w, 110, "canvas")
            s.rect(p, y + 196, inner, 260, "canvas")
        else:
            error = state == "error"
            s.rect(p, y + 20, inner, 330, "red-tint" if error else "canvas")
            s.icon("alert" if error else "book", width / 2 - 18, y + 70, 36, "red" if error else "brand")
            s.text(width / 2, y + 148, "Chưa tải được kết quả" if error else "Chưa có kết quả trong khoảng này", 24, 600, "red" if error else "text", "middle")
            s.text(width / 2, y + 187, "Kết nối có thể bị gián đoạn. Bạn có thể thử lại." if error else "Thử đổi bộ lọc hoặc hoàn thành một bài mới.", 14, 400, "muted", "middle")
            s.text(width / 2, y + 214, "Kết quả của bạn vẫn được lưu theo tài khoản." if error else "Chưa có dữ liệu khác với điểm bằng 0.", 14, 400, "muted", "middle")
            s.button(width / 2 - 94, y + 247, 188, "Thử lại" if error else "Chọn đề luyện tập", True)
        s.end()
        s.footer()
        return s.save()
    s.group("KPI summary")
    cell = (inner - (16 if mobile else 72)) / (2 if mobile else 4)
    kpis = [("Lượt đã kết thúc", "24", "lượt"), ("Điểm trung bình", "6,25", "/ 10"), ("Tổng thời gian", "120", "phút"), ("Câu đã luyện", "240", "câu")]
    for i, (label, value, unit) in enumerate(kpis):
        x = p + (i % 2 if mobile else i) * (cell + (16 if mobile else 24))
        yy = y + (i // 2 * 128 if mobile else 0)
        s.rect(x, yy, cell, 112, "tint")
        s.text(x + 20, yy + 30, label, 12, 500, "muted")
        s.text(x + 20, yy + 78, value, 32, 700, "brand")
        s.text(x + cell - 20, yy + 78, unit, 12, 500, "brand", "end")
    s.end()
    y += 284 if mobile else 148
    s.group("Score trend / eight attempts")
    chart_w = inner if mobile else inner - 368
    s.text(p, y + 22, "Điểm qua từng bài", 22, 600)
    s.text(p, y + 51, "8 lượt gần nhất, từ cũ đến mới. Thang điểm 0–10.", 12 if mobile else 13, 400, "muted")
    scores = [4, 5, 5.5, 6, 6.5, 7, 7.5, 8.5]
    for i, score in enumerate(scores):
        yy = y + 88 + i * 51
        label_w = 102 if mobile else 206
        track_x = p + label_w
        track_w = chart_w - label_w - (58 if mobile else 76)
        s.text(p, yy, f"Bài luyện {i + 1:02}", 12 if mobile else 14, 500)
        s.text(p, yy + 19, f"{10 + i}/12/2026", 12, 400, "muted")
        s.rect(track_x, yy - 8, track_w, 16, "tint", radius=3)
        s.rect(track_x, yy - 8, track_w * score / 10, 16, "brand", radius=3)
        s.text(p + chart_w, yy + 5, str(score).replace('.', ',') + " / 10", 12, 600, "brand", "end")
    s.end()
    dy, dx, dw = (y + 535, p, inner) if mobile else (y, p + chart_w + 32, 336)
    s.group("Answer distribution / counts and ratios")
    s.rect(dx, dy, dw, 398, "canvas")
    s.text(dx + 24, dy + 37, "Phân bố câu trả lời", 20, 600)
    s.text(dx + 24, dy + 66, "Trên tổng 240 câu đã luyện", 13, 400, "muted")
    for i, (label, count, rate) in enumerate([("Đúng", 150, 62.5), ("Sai", 60, 25), ("Bỏ trống", 30, 12.5)]):
        yy = dy + 112 + i * 76
        s.text(dx + 24, yy, label, 14, 600)
        s.text(dx + dw - 24, yy, f"{count} câu / {str(rate).replace('.', ',')}%", 13, 500, "muted", "end")
        s.rect(dx + 24, yy + 16, dw - 48, 7, "line", radius=3)
        s.rect(dx + 24, yy + 16, (dw - 48) * rate / 100, 7, "brand", radius=3)
    s.text(dx + 24, dy + 353, "Tỷ lệ đúng gộp: 62,5%", 15, 600, "brand")
    s.end()
    y = dy + 440 if mobile else y + 550
    s.group("Subject summary")
    s.text(p, y, "Kết quả theo môn", 22, 600)
    s.rect(p, y + 24, inner, 44, "canvas", radius=0)
    cols = [p + 12, p + inner * 0.39, p + inner * 0.68]
    for xx, label in zip(cols, ["Môn học", "Số lượt", "Điểm TB / 10"]):
        s.text(xx, y + 52, label, 11 if mobile else 13, 500, "muted")
    for xx, label in zip(cols, ["Tiếng Anh", "24", "6,25"]):
        s.text(xx, y + 105, label, 13 if mobile else 14, 500)
    s.rect(p, y + 128, inner, 1, "line", radius=0)
    s.end()
    y += 168
    s.group("Explanation and history action")
    lines = ["Mỗi lần làm lại tính là một lượt.", "Gồm bài tự đóng khi hết giờ.", "Điểm trung bình phản ánh bài đã luyện,", "chưa phải dự đoán điểm thi."] if mobile else ["Mỗi lần làm lại tính là một lượt, gồm cả bài tự đóng khi hết giờ.", "Các đề có số câu và độ khó khác nhau; điểm trung bình chưa phải dự đoán điểm thi."]
    for i, line in enumerate(lines):
        s.text(p, y + i * 23, line, 12 if mobile else 14, 400, "muted")
    s.button(p, y + len(lines) * 23 + 16, 192, "Xem lại bài đã làm")
    s.end()
    s.footer()
    return s.save()


def history(width):
    mobile = width < 760
    s = Screen(f"history-{width}", width, 4400 if mobile else 2580)
    p, inner = s.pad, width - 2 * s.pad
    s.header("Lịch sử")
    y = s.heading("Lịch sử làm bài", ["Những bài đã hoàn thành", "trong tài khoản của bạn."] if mobile else ["Những bài đã hoàn thành, được lưu theo tài khoản của bạn."], "Làm bài mới")
    y = s.filters(y)
    s.group("History search and progress navigation")
    search_w = inner - 112 if mobile else min(600, inner - 330)
    s.rect(p, y, search_w, 46, "white", "line", 6)
    s.icon("search", p + 14, y + 13, 20, "muted")
    s.text(p + 46, y + 29, "Tìm bài theo tên đề…", 13, 400, "muted")
    s.button(p + search_w + 12, y + 1, 100, "Tìm kiếm")
    if mobile:
        s.text(p, y + 81, "Xem tiến bộ theo bộ lọc", 14, 600, "brand")
        s.icon("arrow", p + 192, y + 65, 20)
        y += 121
    else:
        s.text(s.w - p - 237, y + 29, "Xem tiến bộ theo bộ lọc", 14, 600, "brand")
        s.icon("arrow", s.w - p - 21, y + 13, 20)
        y += 88
    s.end()
    titles = ["Đọc hiểu: Một lối sống xanh", "Ngữ pháp trong ngữ cảnh", "Từ vựng: Học tập mỗi ngày", "Đọc hiểu: Công nghệ và cuộc sống", "Ôn tập Tiếng Anh tổng hợp"]
    s.group("History / mobile cards" if mobile else "History / desktop table")
    if not mobile:
        s.rect(p, y, inner, 44, "canvas", radius=0)
        cols = [p + 16, p + inner * 0.44, p + inner * 0.62, p + inner * 0.74, p + inner * 0.87]
        for xx, label in zip(cols, ["Bài luyện tập", "Ngày nộp (UTC+7)", "Điểm / 10", "Thời gian", "Thao tác"]):
            s.text(xx, y + 28, label, 12, 500, "muted")
        for i in range(20):
            title = titles[i % len(titles)]
            yy = y + 88 + i * 87
            s.text(cols[0], yy, title, 14, 500)
            s.text(cols[0], yy + 24, "Tiếng Anh / 10 câu", 12, 400, "muted")
            s.text(cols[1], yy + 4, (date(2026, 12, 18) - timedelta(days=i)).strftime("%d/%m/%Y, 12:00"), 13, 400, "muted")
            s.rect(cols[2] - 8, yy - 18, 64, 32, "tint", radius=5)
            s.text(cols[2] + 24, yy + 3, str(8.5 - (i % 5) * .5).replace('.', ','), 14, 600, "brand", "middle")
            s.text(cols[3], yy + 4, f"{5 + i % 5:02}:20", 13, 400, "muted")
            s.text(cols[4], yy + 4, "Xem kết quả", 13, 600, "brand")
            s.rect(p, yy + 44, inner, 1, "line", radius=0)
        y += 20 * 87 + 133
    else:
        for i in range(20):
            title = titles[i % len(titles)]
            yy = y + i * 176
            s.rect(p, yy, inner, 160, "white", "line")
            shown = [title] if len(title) < 30 else [title[:title.rfind(' ', 0, 29)], title[title.rfind(' ', 0, 29) + 1:]]
            for n, line in enumerate(shown):
                s.text(p + 16, yy + 28 + n * 22, line, 14, 600)
            s.text(p + 16, yy + 82, (date(2026, 12, 18) - timedelta(days=i)).strftime("%d/%m/%Y, 12:00 (UTC+7)"), 12, 400, "muted")
            s.text(p + 16, yy + 113, f"{str(8.5 - (i % 5) * .5).replace('.', ',')} / 10 điểm", 14, 600, "brand")
            s.text(p + inner - 16, yy + 113, "05:20 phút", 12, 400, "muted", "end")
            s.text(p + 16, yy + 143, "Xem kết quả và lời giải", 13, 600, "brand")
        y += 20 * 176 + 20
    s.end()
    s.group("Pagination and retention note")
    s.button(p, y, 104, "Trang trước", disabled=True)
    s.text(s.w / 2, y + 28, "1–20 / 24 lượt", 11 if mobile else 13, 400, "muted", "middle")
    s.button(s.w - p - 104, y, 104, "Trang sau")
    for i, line in enumerate(["Tự động lưu sau khi kết thúc bài.", "Bài làm khách không tự chuyển vào tài khoản."]):
        s.text(p, y + 93 + i * 22, line, 12 if mobile else 13, 400, "muted")
    s.end()
    s.footer()
    return s.save()


def login():
    s = Screen("session-expired-390", 390, 1000)
    s.header("Tiến bộ", account="Đăng nhập")
    s.group("Session expired / account guard")
    s.text(20, 169, "TÀI KHOẢN TESTTAP", 11, 600, "brand")
    s.text(20, 211, "Đăng ký / Đăng nhập", 27, 700)
    for i, line in enumerate(["Phiên đăng nhập đã hết hạn.", "Đăng nhập lại để xem tiến bộ của bạn."]):
        s.text(20, 252 + i * 24, line, 14, 400, "muted")
    s.rect(20, 319, 350, 155, "tint")
    s.text(40, 351, "Bạn vẫn có thể làm bài ngay.", 15, 600, "brand")
    for i, line in enumerate(["Khách được làm bài và xem kết quả.", "Lịch sử và thống kê cần tài khoản.", "Bài khách không tự chuyển vào tài khoản."]):
        s.text(40, 389 + i * 24, line, 12, 400, "muted")
    s.button(20, 502, 350, "Tiếp tục với Google")
    s.button(20, 564, 350, "Tiếp tục làm bài khách")
    s.text(20, 655, "Sau đăng nhập, quay lại trang Tiến bộ.", 13, 400, "muted")
    s.end()
    s.footer()
    return s.save()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = [progress(1440), progress(1280), progress(390), history(1440), history(390),
                progress(1440, "loading"), progress(1440, "empty"), progress(1440, "error"), login()]
    (OUT / "manifest.json").write_text(json.dumps({"status": "local-svg-handoff-not-synced-to-figma", "tokens": TOKENS, "screens": manifest}, ensure_ascii=False, indent=2) + '\n', encoding="utf-8")
    print(json.dumps({"screens": len(manifest), "textLayers": sum(x["textLayers"] for x in manifest), "rasterImages": 0}))


if __name__ == "__main__":
    main()
