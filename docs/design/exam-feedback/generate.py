"""Generate editable local SVG UI designs for TestTap post-submission feedback.

Pure SVG vectors + <text> layers (no raster <image>, no embedded <script>),
matching design tokens from frontend/src/styles.css.
"""
from html import escape
import json
from pathlib import Path
import xml.etree.ElementTree as ET

OUT = Path(__file__).resolve().parent

TOKENS = {
    "brand": "#0b6b50",
    "brand-dark": "#07503d",
    "tint": "#edf7f1",
    "text": "#202923",
    "muted": "#66706b",
    "canvas": "#f6f8f6",
    "line": "#e2e7e3",
    "red": "#a33030",
    "red-tint": "#fff0ed",
    "amber": "#c88a12",
    "amber-tint": "#fef6e4",
}

FONT = "Inter, Segoe UI, Arial, sans-serif"


class SvgBuilder:
    def __init__(self, title: str, width: int, height: int):
        self.width = width
        self.height = height
        self.parts: list[str] = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img">',
            f"  <title>{escape(title)}</title>",
        ]
        self.rect(0, 0, width, height, fill="#ffffff", stroke="none", r=0)

    def raw(self, snippet: str):
        self.parts.append("  " + snippet)

    def rect(self, x, y, w, h, fill="#ffffff", stroke=TOKENS["line"], r=8, sw=1, dash=None):
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        stroke_attr = f' stroke="{stroke}" stroke-width="{sw}"' if stroke != "none" else ""
        self.raw(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}"{stroke_attr}{dash_attr}/>')

    def line(self, x1, y1, x2, y2, stroke=TOKENS["line"], sw=1):
        self.raw(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{stroke}" stroke-width="{sw}"/>')

    def circle(self, cx, cy, r, fill="#ffffff", stroke="none", sw=1):
        stroke_attr = f' stroke="{stroke}" stroke-width="{sw}"' if stroke != "none" else ""
        self.raw(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}"{stroke_attr}/>')

    def text(self, x, y, s, size=14, color=TOKENS["text"], weight=400, anchor="start", letter_spacing=None):
        ls = f' letter-spacing="{letter_spacing}"' if letter_spacing is not None else ""
        anc = f' text-anchor="{anchor}"' if anchor != "start" else ""
        self.raw(
            f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" '
            f'font-weight="{weight}" fill="{color}"{anc}{ls}>{escape(s)}</text>'
        )

    def button(self, x, y, w, h, label, variant="secondary"):
        if variant == "primary":
            fill, stroke, color = TOKENS["brand"], TOKENS["brand"], "#ffffff"
        elif variant == "ghost":
            fill, stroke, color = "transparent", "none", TOKENS["muted"]
        elif variant == "disabled":
            fill, stroke, color = "#95bdb0", "#95bdb0", "#ffffff"
        else:
            fill, stroke, color = "#ffffff", "#d5ddd6", "#35453b"
        self.rect(x, y, w, h, fill=fill, stroke=stroke, r=6)
        self.text(x + w / 2, y + h / 2 + 5, label, size=14, color=color, weight=600, anchor="middle")

    def pill(self, x, y, w, h, label, selected=False, tone="brand"):
        if selected:
            if tone == "amber":
                fill, stroke, color = TOKENS["amber-tint"], TOKENS["amber"], "#7a5208"
            else:
                fill, stroke, color = TOKENS["tint"], TOKENS["brand"], TOKENS["brand"]
        else:
            fill, stroke, color = "#ffffff", "#d5ddd6", "#35453b"
        self.rect(x, y, w, h, fill=fill, stroke=stroke, r=h // 2, sw=1.5 if selected else 1)
        prefix = "✓  " if selected else ""
        self.text(x + w / 2, y + h / 2 + 5, prefix + label, size=13, color=color, weight=600 if selected else 500, anchor="middle")

    def star(self, cx, cy, size=15, filled=False):
        # 5-point star centered at (cx, cy)
        import math
        pts = []
        for i in range(10):
            angle = math.radians(-90 + i * 36)
            rad = size if i % 2 == 0 else size * 0.45
            pts.append(f"{cx + rad * math.cos(angle):.1f},{cy + rad * math.sin(angle):.1f}")
        fill = TOKENS["amber"] if filled else "#ffffff"
        stroke = TOKENS["amber"] if filled else "#b9c4be"
        self.raw(f'<polygon points="{" ".join(pts)}" fill="{fill}" stroke="{stroke}" stroke-width="1.6" stroke-linejoin="round"/>')

    def star_row(self, x, y, rating: int, slot=46, gap=8):
        for i in range(1, 6):
            sx = x + (i - 1) * (slot + gap)
            is_filled = i <= rating
            bg = TOKENS["amber-tint"] if is_filled else "#ffffff"
            bd = "#ebd08a" if is_filled else TOKENS["line"]
            self.rect(sx, y, slot, 44, fill=bg, stroke=bd, r=8)
            self.star(sx + slot / 2, y + 22, size=12, filled=is_filled)

    def radio_option(self, x, y, w, label, selected=False):
        fill = TOKENS["tint"] if selected else "#ffffff"
        stroke = TOKENS["brand"] if selected else "#d5ddd6"
        self.rect(x, y, w, 44, fill=fill, stroke=stroke, r=8, sw=1.5 if selected else 1)
        self.circle(x + 22, y + 22, 8, fill="#ffffff", stroke=TOKENS["brand"] if selected else "#9aa8a0", sw=1.6)
        if selected:
            self.circle(x + 22, y + 22, 4.2, fill=TOKENS["brand"])
        self.text(x + 40, y + 27, label, size=13, color=TOKENS["brand"] if selected else TOKENS["text"], weight=600 if selected else 500)

    def desktop_header(self, width: int):
        pad = 48
        self.rect(0, 0, width, 86, fill="#ffffff", stroke="none", r=0)
        self.line(0, 86, width, 86, TOKENS["line"])
        # Brand mark (BookOpen simplified icon)
        self.rect(pad, 31, 24, 24, fill=TOKENS["tint"], stroke=TOKENS["brand"], r=5, sw=1.5)
        self.line(pad + 12, 34, pad + 12, 52, TOKENS["brand"], 1.5)
        self.text(pad + 34, 51, "TestTap", size=24, color=TOKENS["brand"], weight=800)
        self.circle(pad + 134, 49, 3, fill="#8bb39b")
        # Nav items
        nav_x = pad + 210
        self.text(nav_x, 48, "Thư viện đề", size=14, color=TOKENS["muted"], weight=500)
        self.text(nav_x + 116, 48, "Lịch sử", size=14, color=TOKENS["muted"], weight=500)
        self.text(nav_x + 200, 48, "Tiến bộ", size=14, color=TOKENS["muted"], weight=500)
        # Right actions
        self.rect(width - pad - 310, 29, 134, 28, fill="#faf6e4", stroke="#eee9d1", r=5)
        self.text(width - pad - 243, 47, "Dữ liệu minh họa", size=11, color="#797340", weight=600, anchor="middle")
        self.button(width - pad - 156, 21, 156, 44, "Đăng nhập Google", "secondary")

    def mobile_header(self):
        self.rect(0, 0, 390, 68, fill="#ffffff", stroke="none", r=0)
        self.line(0, 68, 390, 68, TOKENS["line"])
        self.rect(20, 22, 22, 22, fill=TOKENS["tint"], stroke=TOKENS["brand"], r=5, sw=1.5)
        self.line(31, 25, 31, 41, TOKENS["brand"], 1.5)
        self.text(50, 40, "TestTap", size=21, color=TOKENS["brand"], weight=800)
        self.button(262, 14, 108, 40, "Đăng nhập", "secondary")

    def result_heading_and_summary(self, width: int, y_start: int = 122) -> int:
        pad = 48
        cw = width - pad * 2
        self.text(pad, y_start, "THÊM MỘT BƯỚC TIẾN", size=11, color=TOKENS["brand"], weight=700, letter_spacing="1.1")
        self.text(pad, y_start + 34, "Kết quả và lời giải", size=30, color=TOKENS["text"], weight=700)
        self.text(pad, y_start + 60, "Đề minh họa Tiếng Anh THPT — Mã đề 001 (Lần nộp bài đầu tiên)", size=14, color=TOKENS["muted"])
        # Completed pill on right
        self.rect(width - pad - 148, y_start + 14, 148, 34, fill=TOKENS["tint"], stroke=TOKENS["tint"], r=17)
        self.text(width - pad - 74, y_start + 36, "✓  Đã hoàn thành", size=13, color=TOKENS["brand"], weight=600, anchor="middle")

        # Result summary bar
        sy = y_start + 84
        self.rect(pad, sy, cw, 112, fill=TOKENS["canvas"], stroke=TOKENS["line"], r=8)
        # Col 1: score
        self.text(pad + 28, sy + 52, "32", size=36, color=TOKENS["brand"], weight=800)
        self.text(pad + 76, sy + 52, "/ 40", size=20, color=TOKENS["muted"], weight=600)
        self.text(pad + 28, sy + 76, "câu trả lời đúng · Điểm: 8,0 / 10", size=13, color=TOKENS["muted"])
        self.line(pad + 300, sy + 20, pad + 300, sy + 92, TOKENS["line"])
        # Col 2: incorrect / unanswered
        self.text(pad + 328, sy + 50, "6 / 2", size=26, color=TOKENS["text"], weight=700)
        self.text(pad + 328, sy + 76, "sai / chưa trả lời", size=13, color=TOKENS["muted"])
        self.line(pad + 500, sy + 20, pad + 500, sy + 92, TOKENS["line"])
        # Col 3: elapsed
        self.text(pad + 528, sy + 50, "41:18", size=26, color=TOKENS["text"], weight=700)
        self.text(pad + 528, sy + 76, "thời gian làm bài", size=13, color=TOKENS["muted"])
        # Actions right
        self.button(width - pad - 376, sy + 34, 212, 44, "Đăng nhập để lưu lịch sử", "primary")
        self.button(width - pad - 152, sy + 34, 128, 44, "Làm bài tiếp →", "secondary")
        return sy + 136

    def review_workspace_preview(self, width: int, y_start: int):
        pad = 48
        cw = width - pad * 2
        left_w = 248
        gap = 24
        mid_w = int((cw - left_w - gap * 2) * 0.56)
        right_w = cw - left_w - gap * 2 - mid_w
        h = 310

        # Left: Question index
        self.rect(pad, y_start, left_w, h, fill="#ffffff", stroke=TOKENS["line"], r=8)
        self.text(pad + 20, y_start + 34, "Danh sách câu", size=16, color=TOKENS["text"], weight=700)
        self.pill(pad + 20, y_start + 52, 92, 30, "Tất cả (40)", selected=True)
        self.pill(pad + 120, y_start + 52, 62, 30, "Sai (6)", selected=False)
        for row in range(3):
            for col in range(5):
                idx = row * 5 + col + 1
                bx = pad + 20 + col * 42
                by = y_start + 98 + row * 42
                if idx in (3, 7, 12):
                    bf, bs, bc = TOKENS["red-tint"], "#e7b4b0", TOKENS["red"]
                elif idx == 10:
                    bf, bs, bc = TOKENS["canvas"], TOKENS["line"], TOKENS["muted"]
                else:
                    bf, bs, bc = TOKENS["tint"], "#b9dec8", TOKENS["brand"]
                self.rect(bx, by, 34, 34, fill=bf, stroke=TOKENS["brand"] if idx == 1 else bs, r=6, sw=2 if idx == 1 else 1)
                self.text(bx + 17, by + 22, f"{idx:02d}", size=12, color=bc, weight=600, anchor="middle")
        self.text(pad + 20, y_start + 252, "Đúng: xanh · Sai: đỏ", size=12, color=TOKENS["muted"])
        self.text(pad + 20, y_start + 272, "Bỏ trống: nền xám", size=12, color=TOKENS["muted"])

        # Middle: Question review
        mx = pad + left_w + gap
        self.rect(mx, y_start, mid_w, h, fill="#ffffff", stroke=TOKENS["line"], r=8)
        self.text(mx + 24, y_start + 32, "CÂU 1 / 40", size=11, color=TOKENS["brand"], weight=700, letter_spacing="1.0")
        self.text(mx + 24, y_start + 60, "The word 'preserve' in paragraph 2 is closest in meaning to _____.", size=15, color=TOKENS["text"], weight=600)
        self.text(mx + 24, y_start + 88, "✓ Bạn đã trả lời đúng", size=13, color=TOKENS["brand"], weight=600)
        opts = [("A", "protect", True), ("B", "replace", False), ("C", "remove", False), ("D", "forget", False)]
        for i, (ltr, txt, ok) in enumerate(opts):
            oy = y_start + 108 + i * 44
            self.rect(mx + 24, oy, mid_w - 48, 36, fill=TOKENS["tint"] if ok else "#ffffff", stroke=TOKENS["brand"] if ok else TOKENS["line"], r=6)
            self.text(mx + 42, oy + 23, f"{ltr}.  {txt}", size=13, color=TOKENS["brand"] if ok else TOKENS["text"], weight=600 if ok else 400)
            if ok:
                self.text(mx + mid_w - 42, oy + 23, "Đáp án", size=12, color=TOKENS["brand"], weight=600, anchor="end")

        # Right: Explanation
        rx = mx + mid_w + gap
        self.rect(rx, y_start, right_w, h, fill=TOKENS["canvas"], stroke=TOKENS["line"], r=8)
        self.text(rx + 22, y_start + 34, "Hiểu vì sao đáp án đúng", size=16, color=TOKENS["text"], weight=700)
        self.rect(rx + 22, y_start + 52, right_w - 44, 118, fill="#ffffff", stroke=TOKENS["line"], r=6)
        self.text(rx + 36, y_start + 76, "ĐÁP ÁN A", size=11, color=TOKENS["brand"], weight=700)
        self.text(rx + 36, y_start + 102, "“Preserve” nghĩa là bảo tồn, gìn giữ,", size=13, color=TOKENS["text"])
        self.text(rx + 36, y_start + 124, "đồng nghĩa gần nhất với “protect”.", size=13, color=TOKENS["text"])
        self.text(rx + 36, y_start + 150, "Các phương án còn lại đều mang nghĩa khác.", size=12, color=TOKENS["muted"])
        self.button(rx + 22, y_start + 244, 162, 44, "Câu tiếp theo →", "secondary")

    def save(self, filename: str) -> dict:
        self.parts.append("</svg>")
        path = OUT / filename
        content = "\n".join(self.parts) + "\n"
        path.write_text(content, encoding="utf-8")
        root = ET.parse(path).getroot()
        ns = {"s": "http://www.w3.org/2000/svg"}
        assert not root.findall(".//s:image", ns), f"Unexpected <image> in {filename}"
        assert not root.findall(".//s:script", ns), f"Unexpected <script> in {filename}"
        return {
            "file": filename,
            "width": self.width,
            "height": self.height,
            "textLayers": len(root.findall(".//s:text", ns)),
            "rasterImages": 0,
        }


def build_desktop_1440_expanded() -> dict:
    w, h = 1440, 1260
    s = SvgBuilder("TestTap — Kết quả và thẻ đánh giá mở rộng (1440px, 4 sao)", w, h)
    s.desktop_header(w)
    fy = s.result_heading_and_summary(w)

    pad = 48
    cw = w - pad * 2
    card_h = 472
    s.rect(pad, fy, cw, card_h, fill="#ffffff", stroke=TOKENS["brand"], r=8, sw=1.5)
    # Left accent bar
    s.rect(pad, fy, 6, card_h, fill=TOKENS["brand"], stroke="none", r=3)

    # Top row inside card
    s.text(pad + 28, fy + 32, "GÓP Ý NHANH SAU LẦN NỘP BÀI ĐẦU TIÊN", size=11, color=TOKENS["brand"], weight=700, letter_spacing="1.0")
    s.text(pad + 28, fy + 62, "Trải nghiệm làm bài vừa rồi của bạn thế nào?", size=20, color=TOKENS["text"], weight=700)
    s.text(pad + 28, fy + 86, "Chỉ mất khoảng 10 giây — chọn sao và các mục có sẵn, không bắt buộc gõ nhận xét. Hỗ trợ cả khách chưa đăng nhập.", size=13, color=TOKENS["muted"])
    s.button(w - pad - 136, fy + 24, 112, 44, "Để lần sau", "ghost")

    # Star rating row
    s.star_row(pad + 28, fy + 106, rating=4)
    s.rect(pad + 306, fy + 112, 186, 32, fill=TOKENS["amber-tint"], stroke="#ebd08a", r=16)
    s.text(pad + 399, fy + 133, "4 / 5 sao · Tốt, dễ sử dụng", size=13, color="#7a5208", weight=600, anchor="middle")
    s.text(pad + 508, fy + 133, "Bấm phím ← / → để đổi mức sao", size=12, color=TOKENS["muted"])

    s.line(pad + 28, fy + 168, w - pad - 28, fy + 168, TOKENS["line"])

    # Question 1 (multi-select chips, 4-5 star branch)
    s.text(pad + 28, fy + 196, "1. Điểm nào bạn hài lòng nhất? (Chọn tối đa 3 mục — tùy chọn)", size=14, color=TOKENS["text"], weight=600)
    chips_row1 = [
        ("Giao diện làm bài dễ nhìn", 218, True),
        ("Đồng hồ và chuyển câu mượt", 224, False),
        ("Lời giải chi tiết, dễ hiểu", 206, True),
        ("Nội dung đề sát đề THPT", 198, False),
        ("Không cần đăng nhập vẫn làm được", 262, False),
    ]
    cx = pad + 28
    for label, cw_pill, sel in chips_row1:
        s.pill(cx, fy + 210, cw_pill, 40, label, selected=sel)
        cx += cw_pill + 12

    # Question 2 (single-choice radio)
    s.text(pad + 28, fy + 280, "2. Bạn có muốn tiếp tục luyện tập trên TestTap không? (Tùy chọn)", size=14, color=TOKENS["text"], weight=600)
    radios = [("Chắc chắn có", True), ("Có thể", False), ("Chưa rõ", False), ("Không", False)]
    rx = pad + 28
    for label, sel in radios:
        s.radio_option(rx, fy + 294, 186, label, selected=sel)
        rx += 198

    # Optional short comment
    s.text(pad + 28, fy + 368, "Nhận xét bổ sung (không bắt buộc)", size=13, color=TOKENS["muted"], weight=600)
    s.text(w - pad - 28, fy + 368, "58 / 300 ký tự", size=12, color=TOKENS["muted"], anchor="end")
    s.rect(pad + 28, fy + 378, cw - 332, 46, fill=TOKENS["canvas"], stroke=TOKENS["line"], r=6)
    s.text(pad + 44, fy + 406, "Lời giải đọc hiểu rõ ràng, nên thêm giải thích từ vựng khó.", size=14, color=TOKENS["text"])

    # Submit action
    s.button(w - pad - 284, fy + 378, 152, 46, "Gửi đánh giá", "primary")
    s.button(w - pad - 120, fy + 378, 92, 46, "Bỏ qua", "secondary")

    # Cooldown transparency footnote
    s.text(pad + 28, fy + 450, "Không lưu thông tin cá nhân nhạy cảm · Sau khi gửi, hệ thống tạm ẩn lời mời đánh giá trong 30 ngày (và ít nhất 5 lượt nộp bài mới).", size=12, color=TOKENS["muted"])

    # Review workspace below
    s.review_workspace_preview(w, fy + card_h + 28)

    # Footer note
    s.text(pad, h - 24, "Thiết kế SVG local • Không phải ảnh ứng dụng chạy thật • Tương thích bàn phím và vùng bấm >= 44 px", size=12, color=TOKENS["muted"])
    return s.save("feedback-result-1440-expanded.svg")


def build_desktop_1280_initial() -> dict:
    w, h = 1280, 1040
    s = SvgBuilder("TestTap — Kết quả và lời mời đánh giá thu gọn lần đầu (1280px)", w, h)
    s.desktop_header(w)
    fy = s.result_heading_and_summary(w)

    pad = 48
    cw = w - pad * 2
    card_h = 114
    s.rect(pad, fy, cw, card_h, fill=TOKENS["tint"], stroke="#c6e2d2", r=8, sw=1)
    s.rect(pad, fy, 6, card_h, fill=TOKENS["brand"], stroke="none", r=3)

    s.text(pad + 28, fy + 34, "LẦN NỘP BÀI ĐẦU TIÊN TRÊN TESTTAP", size=11, color=TOKENS["brand"], weight=700, letter_spacing="1.0")
    s.text(pad + 28, fy + 62, "Bạn thấy trải nghiệm làm bài vừa rồi thế nào?", size=18, color=TOKENS["text"], weight=700)
    s.text(pad + 28, fy + 88, "Chọn từ 1 đến 5 sao để mở nhanh câu hỏi góp ý (không cản xem đáp án bên dưới).", size=13, color=TOKENS["muted"])

    # Star row right side
    s.star_row(w - pad - 420, fy + 35, rating=0)
    s.button(w - pad - 134, fy + 35, 110, 44, "Để lần sau", "secondary")

    # Review workspace visible immediately below without scrolling far
    s.review_workspace_preview(w, fy + card_h + 28)

    # Cooldown callout strip at bottom
    by = fy + card_h + 368
    s.rect(pad, by, cw, 78, fill=TOKENS["canvas"], stroke=TOKENS["line"], r=8)
    s.text(pad + 24, by + 30, "Quy tắc hiển thị & Cooldown đề xuất:", size=13, color=TOKENS["text"], weight=700)
    s.text(pad + 24, by + 54, "Chỉ hiện từ sau lần nộp bài đầu tiên · Bấm “Để lần sau” ẩn 7 ngày (lần 2: 30 ngày, lần 3: 90 ngày) · Đã gửi ẩn 30 ngày + 5 lượt nộp mới.", size=13, color=TOKENS["muted"])

    s.text(pad, h - 24, "Thiết kế SVG local (1280×1040) • Trạng thái thu gọn mặc định trước khi người dùng chọn sao", size=12, color=TOKENS["muted"])
    return s.save("feedback-result-1280-initial.svg")


def build_desktop_1280_low_rating() -> dict:
    w, h = 1280, 1180
    s = SvgBuilder("TestTap — Nhánh đánh giá thấp 2 sao (1280px)", w, h)
    s.desktop_header(w)
    fy = s.result_heading_and_summary(w)

    pad = 48
    cw = w - pad * 2
    card_h = 472
    s.rect(pad, fy, cw, card_h, fill="#ffffff", stroke=TOKENS["amber"], r=8, sw=1.5)
    s.rect(pad, fy, 6, card_h, fill=TOKENS["amber"], stroke="none", r=3)

    s.text(pad + 28, fy + 32, "GÓP Ý CẢI THIỆN — NHÁNH 1–3 SAO", size=11, color="#8a5d07", weight=700, letter_spacing="1.0")
    s.text(pad + 28, fy + 62, "Rất tiếc vì trải nghiệm chưa như mong đợi", size=20, color=TOKENS["text"], weight=700)
    s.text(pad + 28, fy + 86, "Chọn nhanh vấn đề bạn gặp phải để TestTap ưu tiên sửa — hoàn toàn không cần đăng nhập.", size=13, color=TOKENS["muted"])
    s.button(w - pad - 136, fy + 24, 112, 44, "Để lần sau", "ghost")

    s.star_row(pad + 28, fy + 106, rating=2)
    s.rect(pad + 306, fy + 112, 168, 32, fill=TOKENS["amber-tint"], stroke="#ebd08a", r=16)
    s.text(pad + 390, fy + 133, "2 / 5 sao · Dưới kỳ vọng", size=13, color="#7a5208", weight=600, anchor="middle")

    s.line(pad + 28, fy + 168, w - pad - 28, fy + 168, TOKENS["line"])

    # Question 1 (1-3 star branch)
    s.text(pad + 28, fy + 196, "1. Bạn gặp khó khăn ở điểm nào? (Chọn tối đa 3 mục — tùy chọn)", size=14, color=TOKENS["text"], weight=600)
    chips_r1 = [
        ("Đề hoặc đáp án có lỗi / khó hiểu", 244, True),
        ("Lời giải chưa đủ chi tiết", 196, True),
        ("Giao diện khó thao tác / bị che", 232, False),
        ("Tải chậm hoặc lỗi kết nối", 196, False),
        ("Khó tìm đề phù hợp", 174, False),
    ]
    cx = pad + 28
    for label, cw_pill, sel in chips_r1:
        s.pill(cx, fy + 210, cw_pill, 40, label, selected=sel, tone="amber")
        cx += cw_pill + 10

    # Question 2
    s.text(pad + 28, fy + 280, "2. Bạn có muốn tiếp tục luyện tập trên TestTap không? (Tùy chọn)", size=14, color=TOKENS["text"], weight=600)
    radios = [("Chắc chắn có", False), ("Có thể", True), ("Chưa rõ", False), ("Không", False)]
    rx = pad + 28
    for label, sel in radios:
        s.radio_option(rx, fy + 294, 178, label, selected=sel)
        rx += 190

    # Optional comment
    s.text(pad + 28, fy + 368, "Mô tả thêm (không bắt buộc — ví dụ số câu bị lỗi)", size=13, color=TOKENS["muted"], weight=600)
    s.text(w - pad - 28, fy + 368, "42 / 300 ký tự", size=12, color=TOKENS["muted"], anchor="end")
    s.rect(pad + 28, fy + 378, cw - 332, 46, fill=TOKENS["canvas"], stroke=TOKENS["line"], r=6)
    s.text(pad + 44, fy + 406, "Câu 18 phần đọc hiểu lời giải hơi ngắn.", size=14, color=TOKENS["text"])

    s.button(w - pad - 284, fy + 378, 152, 46, "Gửi đánh giá", "primary")
    s.button(w - pad - 120, fy + 378, 92, 46, "Bỏ qua", "secondary")

    s.text(pad + 28, fy + 450, "Góp ý được ghi nhận ẩn danh theo mã lượt làm bài (attemptId) để đối chiếu đúng phiên bản đề, không lộ thông tin cá nhân.", size=12, color=TOKENS["muted"])

    # Compact review strip below
    ry = fy + card_h + 28
    s.rect(pad, ry, cw, 220, fill=TOKENS["canvas"], stroke=TOKENS["line"], r=8)
    s.text(pad + 24, ry + 36, "Khu vực xem lại câu hỏi và lời giải (giữ nguyên bên dưới)", size=16, color=TOKENS["text"], weight=700)
    s.text(pad + 24, ry + 64, "Người học vẫn có thể cuộn xuống xem toàn bộ 40 câu và lời giải bất cứ lúc nào mà không bị khóa bởi hộp thoại.", size=14, color=TOKENS["muted"])
    s.pill(pad + 24, ry + 92, 118, 34, "Tất cả (40)", selected=True)
    s.pill(pad + 152, ry + 92, 92, 34, "Sai (6)", selected=False)
    s.pill(pad + 254, ry + 92, 128, 34, "Bỏ trống (2)", selected=False)
    s.text(pad + 24, ry + 168, "Câu 1 / 40 · The word 'preserve' in paragraph 2 is closest in meaning to _____.  →  Đáp án A (protect)", size=14, color=TOKENS["text"], weight=500)

    s.text(pad, h - 24, "Thiết kế SVG local (1280×1180) • Nhánh câu hỏi thích ứng khi người dùng chọn 1–3 sao", size=12, color=TOKENS["muted"])
    return s.save("feedback-1280-low-rating.svg")


def build_mobile_390_expanded() -> dict:
    w, h = 390, 1640
    s = SvgBuilder("TestTap — Thẻ đánh giá sau nộp bài trên Mobile (390px)", w, h)
    s.mobile_header()

    pad = 20
    cw = w - pad * 2

    # Heading & compact result summary
    s.text(pad, 100, "THÊM MỘT BƯỚC TIẾN", size=10, color=TOKENS["brand"], weight=700, letter_spacing="1.0")
    s.text(pad, 128, "Kết quả và lời giải", size=24, color=TOKENS["text"], weight=700)
    s.text(pad, 152, "Đề minh họa Tiếng Anh THPT — Mã 001", size=13, color=TOKENS["muted"])

    s.rect(pad, 170, cw, 154, fill=TOKENS["canvas"], stroke=TOKENS["line"], r=8)
    s.text(pad + 16, 212, "32 / 40", size=28, color=TOKENS["brand"], weight=800)
    s.text(pad + 16, 234, "Điểm: 8,0 / 10 · 41:18", size=13, color=TOKENS["muted"])
    s.text(w - pad - 16, 212, "6 sai · 2 trống", size=13, color=TOKENS["text"], weight=600, anchor="end")
    s.button(pad + 16, 256, cw - 32, 44, "Làm bài tiếp →", "secondary")

    # Feedback card (expanded, single-column)
    fy = 344
    card_h = 1010
    s.rect(pad, fy, cw, card_h, fill="#ffffff", stroke=TOKENS["brand"], r=8, sw=1.5)
    s.rect(pad, fy, cw, 5, fill=TOKENS["brand"], stroke="none", r=2)

    s.text(pad + 16, fy + 30, "GÓP Ý SAU LẦN NỘP ĐẦU TIÊN", size=10, color=TOKENS["brand"], weight=700, letter_spacing="0.9")
    s.text(pad + 16, fy + 58, "Trải nghiệm làm bài của bạn", size=18, color=TOKENS["text"], weight=700)
    s.text(pad + 16, fy + 80, "thế nào?", size=18, color=TOKENS["text"], weight=700)
    s.text(pad + 16, fy + 104, "Chọn sao và các mục có sẵn (< 10 giây).", size=13, color=TOKENS["muted"])

    # 5 stars fitting comfortably inside 318px (5*56 + 4*8 = 312)
    s.star_row(pad + 16, fy + 124, rating=5, slot=56, gap=8)
    s.rect(pad + 16, fy + 180, 210, 32, fill=TOKENS["amber-tint"], stroke="#ebd08a", r=16)
    s.text(pad + 121, fy + 201, "5 / 5 sao · Rất hài lòng", size=13, color="#7a5208", weight=600, anchor="middle")

    s.line(pad + 16, fy + 228, w - pad - 16, fy + 228, TOKENS["line"])

    # Q1 stacked chips (>= 44px height)
    s.text(pad + 16, fy + 254, "1. Điểm nào bạn hài lòng nhất?", size=14, color=TOKENS["text"], weight=600)
    s.text(pad + 16, fy + 274, "Chọn tối đa 3 mục (tùy chọn)", size=12, color=TOKENS["muted"])
    mchips = [
        ("Giao diện làm bài dễ nhìn", True),
        ("Đồng hồ và chuyển câu mượt", False),
        ("Lời giải chi tiết, dễ hiểu", True),
        ("Nội dung đề sát đề THPT", False),
        ("Không cần đăng nhập vẫn làm được", True),
    ]
    cy = fy + 288
    for label, sel in mchips:
        s.pill(pad + 16, cy, cw - 32, 44, label, selected=sel)
        cy += 54

    # Q2 radio 2x2 grid
    q2y = cy + 16
    s.text(pad + 16, q2y, "2. Bạn có muốn tiếp tục luyện tập", size=14, color=TOKENS["text"], weight=600)
    s.text(pad + 16, q2y + 20, "trên TestTap không? (Tùy chọn)", size=14, color=TOKENS["text"], weight=600)
    half_w = (cw - 32 - 10) // 2
    s.radio_option(pad + 16, q2y + 34, half_w, "Chắc chắn có", selected=True)
    s.radio_option(pad + 16 + half_w + 10, q2y + 34, half_w, "Có thể", selected=False)
    s.radio_option(pad + 16, q2y + 88, half_w, "Chưa rõ", selected=False)
    s.radio_option(pad + 16 + half_w + 10, q2y + 88, half_w, "Không", selected=False)

    # Optional comment
    cmy = q2y + 160
    s.text(pad + 16, cmy, "Nhận xét bổ sung (không bắt buộc)", size=13, color=TOKENS["muted"], weight=600)
    s.text(w - pad - 16, cmy, "0 / 300", size=12, color=TOKENS["muted"], anchor="end")
    s.rect(pad + 16, cmy + 12, cw - 32, 82, fill=TOKENS["canvas"], stroke=TOKENS["line"], r=6)
    s.text(pad + 28, cmy + 38, "Góp ý thêm nếu muốn (không nhập", size=13, color=TOKENS["muted"])
    s.text(pad + 28, cmy + 58, "thông tin cá nhân)…", size=13, color=TOKENS["muted"])

    # Full-width buttons
    by = cmy + 112
    s.button(pad + 16, by, cw - 32, 46, "Gửi đánh giá", "primary")
    s.button(pad + 16, by + 58, cw - 32, 44, "Để lần sau (ẩn 7 ngày)", "secondary")

    s.text(pad + 16, by + 126, "Sau khi gửi, lời mời sẽ ẩn 30 ngày", size=12, color=TOKENS["muted"])
    s.text(pad + 16, by + 144, "và ít nhất 5 lượt nộp bài mới.", size=12, color=TOKENS["muted"])

    # Review section below card
    ry = fy + card_h + 24
    s.rect(pad, ry, cw, 210, fill=TOKENS["canvas"], stroke=TOKENS["line"], r=8)
    s.text(pad + 16, ry + 32, "Xem lại từng câu hỏi", size=16, color=TOKENS["text"], weight=700)
    s.text(pad + 16, ry + 56, "Câu 1 / 40 · Đúng · Đáp án A", size=13, color=TOKENS["brand"], weight=600)
    s.text(pad + 16, ry + 84, "The word 'preserve' in paragraph 2", size=14, color=TOKENS["text"])
    s.text(pad + 16, ry + 106, "is closest in meaning to _____.", size=14, color=TOKENS["text"])
    s.button(pad + 16, ry + 140, cw - 32, 44, "Mở chi tiết lời giải", "secondary")

    s.text(pad, h - 22, "Thiết kế SVG local • Mobile 390 px • Không tràn ngang", size=11, color=TOKENS["muted"])
    return s.save("feedback-result-390-expanded.svg")


def build_states_1440() -> dict:
    w, h = 1440, 1120
    s = SvgBuilder("TestTap — Các trạng thái tương tác và Cooldown của thẻ đánh giá (1440px)", w, h)
    s.desktop_header(w)

    pad = 48
    cw = w - pad * 2
    s.text(pad, 130, "HỆ THỐNG TRẠNG THÁI & COOLDOWN", size=11, color=TOKENS["brand"], weight=700, letter_spacing="1.1")
    s.text(pad, 164, "Bốn trạng thái phụ của tính năng đánh giá", size=28, color=TOKENS["text"], weight=700)
    s.text(pad, 190, "Đảm bảo không mất dữ liệu khi lỗi mạng, phản hồi rõ lúc đang gửi và tôn trọng cooldown sau khi gửi hoặc bỏ qua.", size=14, color=TOKENS["muted"])

    col_w = (cw - 28) // 2
    # State 1: Submitting (top-left)
    x1, y1 = pad, 224
    s.text(x1, y1 - 8, "A. Đang gửi đánh giá (Submitting)", size=14, color=TOKENS["text"], weight=700)
    s.rect(x1, y1 + 8, col_w, 340, fill="#ffffff", stroke=TOKENS["line"], r=8)
    s.text(x1 + 24, y1 + 44, "Trải nghiệm làm bài vừa rồi của bạn thế nào?", size=17, color=TOKENS["text"], weight=700)
    s.star_row(x1 + 24, y1 + 64, rating=4)
    s.text(x1 + 302, y1 + 91, "4 / 5 sao · Đã khóa tạm lúc gửi", size=13, color=TOKENS["muted"])
    s.pill(x1 + 24, y1 + 124, 212, 38, "Giao diện làm bài dễ nhìn", selected=True)
    s.pill(x1 + 248, y1 + 124, 204, 38, "Lời giải chi tiết, dễ hiểu", selected=True)
    s.rect(x1 + 24, y1 + 180, col_w - 48, 44, fill=TOKENS["canvas"], stroke=TOKENS["line"], r=6)
    s.text(x1 + 40, y1 + 207, "Lời giải đọc hiểu rõ ràng…", size=13, color=TOKENS["muted"])
    s.button(x1 + 24, y1 + 244, 184, 44, "Đang gửi đánh giá…", "disabled")
    s.text(x1 + 224, y1 + 271, "Khóa nút gửi để tránh gửi lặp hai lần", size=12, color=TOKENS["muted"])
    s.text(x1 + 24, y1 + 322, "POST /api/feedback kèm attemptId · Server bảo vệ bằng UNIQUE(attempt_id).", size=12, color=TOKENS["muted"])

    # State 2: Submitted + Cooldown active (top-right)
    x2 = pad + col_w + 28
    s.text(x2, y1 - 8, "B. Đã gửi thành công & kích hoạt Cooldown", size=14, color=TOKENS["text"], weight=700)
    s.rect(x2, y1 + 8, col_w, 340, fill="#ffffff", stroke=TOKENS["line"], r=8)
    s.rect(x2 + 24, y1 + 36, col_w - 48, 128, fill=TOKENS["tint"], stroke="#b9dec8", r=8)
    s.circle(x2 + 56, y1 + 84, 18, fill=TOKENS["brand"])
    s.text(x2 + 56, y1 + 90, "✓", size=18, color="#ffffff", weight=700, anchor="middle")
    s.text(x2 + 88, y1 + 78, "Cảm ơn bạn đã góp ý cho TestTap!", size=17, color=TOKENS["brand"], weight=700)
    s.text(x2 + 88, y1 + 104, "Đánh giá của bạn giúp đội ngũ cải thiện đề thi và lời giải.", size=13, color=TOKENS["text"])
    s.text(x2 + 88, y1 + 128, "Hệ thống sẽ không hiển thị lại mục này trong 30 ngày tới (và ít nhất 5 lượt nộp mới).", size=12, color=TOKENS["muted"])
    s.button(x2 + col_w - 118, y1 + 186, 94, 44, "Đóng", "secondary")
    s.text(x2 + 24, y1 + 266, "Tài khoản: lưu cooldown vào MySQL (feedback_prompt_states).", size=13, color=TOKENS["muted"])
    s.text(x2 + 24, y1 + 290, "Khách: lưu theo cookie phiên khách + fallback localStorage (không chứa PII).", size=13, color=TOKENS["muted"])
    s.text(x2 + 24, y1 + 322, "Reload trang kết quả hiện tại không bật lại thẻ đánh giá.", size=12, color=TOKENS["brand"], weight=600)

    # State 3: Error preserving inputs (bottom-left)
    y2 = 608
    s.text(x1, y2 - 8, "C. Lỗi mạng / máy chủ (giữ nguyên toàn bộ lựa chọn)", size=14, color=TOKENS["text"], weight=700)
    s.rect(x1, y2 + 8, col_w, 340, fill="#ffffff", stroke=TOKENS["red"], r=8, sw=1.2)
    s.rect(x1 + 24, y2 + 32, col_w - 48, 66, fill=TOKENS["red-tint"], stroke="#e8b8b4", r=6)
    s.text(x1 + 40, y2 + 58, "!  Chưa thể gửi đánh giá lúc này", size=14, color=TOKENS["red"], weight=700)
    s.text(x1 + 40, y2 + 80, "Kết nối tới máy chủ bị gián đoạn. Lựa chọn sao và góp ý của bạn vẫn được giữ nguyên.", size=12, color=TOKENS["red"])
    s.star_row(x1 + 24, y2 + 116, rating=2)
    s.text(x1 + 302, y2 + 143, "2 / 5 sao · Giữ nguyên", size=13, color="#7a5208", weight=600)
    s.pill(x1 + 24, y2 + 174, 240, 38, "Đề hoặc đáp án có lỗi / khó hiểu", selected=True, tone="amber")
    s.pill(x1 + 276, y2 + 174, 196, 38, "Lời giải chưa đủ chi tiết", selected=True, tone="amber")
    s.button(x1 + 24, y2 + 236, 148, 44, "Thử gửi lại", "primary")
    s.button(x1 + 184, y2 + 236, 118, 44, "Để lần sau", "secondary")
    s.text(x1 + 24, y2 + 318, "Không tự động retry vô hạn; người dùng chủ động bấm Thử gửi lại hoặc đóng thẻ.", size=12, color=TOKENS["muted"])

    # State 4: In Cooldown (bottom-right)
    s.text(x2, y2 - 8, "D. Đang trong thời gian Cooldown (ẩn hoàn toàn thẻ đánh giá)", size=14, color=TOKENS["text"], weight=700)
    s.rect(x2, y2 + 8, col_w, 340, fill=TOKENS["canvas"], stroke=TOKENS["line"], r=8)
    s.rect(x2 + 24, y2 + 32, col_w - 48, 80, fill="#ffffff", stroke=TOKENS["line"], r=8)
    s.text(x2 + 40, y2 + 64, "35 / 40 câu đúng · Điểm: 8,75 / 10", size=16, color=TOKENS["brand"], weight=700)
    s.text(x2 + 40, y2 + 88, "Khối tổng kết điểm kết nối trực tiếp tới khu vực xem lại câu hỏi.", size=13, color=TOKENS["muted"])
    s.rect(x2 + 24, y2 + 128, col_w - 48, 60, fill="#ffffff", stroke="#b9c8bf", r=6, dash="6,4")
    s.text(x2 + col_w / 2, y2 + 163, "feedbackPrompt.eligible = false → Không render thẻ đánh giá (không để khoảng trống)", size=13, color=TOKENS["muted"], weight=600, anchor="middle")
    s.rect(x2 + 24, y2 + 204, col_w - 48, 118, fill="#ffffff", stroke=TOKENS["line"], r=8)
    s.text(x2 + 40, y2 + 232, "Ma trận Cooldown đề xuất:", size=13, color=TOKENS["text"], weight=700)
    s.text(x2 + 40, y2 + 256, "• Sau khi gửi thành công: 30 ngày + tối thiểu 5 lượt nộp bài mới", size=12, color=TOKENS["muted"])
    s.text(x2 + 40, y2 + 278, "• Sau khi bấm Để lần sau: Lần 1 = 7 ngày · Lần 2 = 30 ngày · Lần 3+ = 90 ngày", size=12, color=TOKENS["muted"])
    s.text(x2 + 40, y2 + 300, "• Chưa từng nộp bài nào: không hiển thị (chỉ kích hoạt từ lần nộp đầu tiên)", size=12, color=TOKENS["muted"])

    s.text(pad, h - 24, "Thiết kế SVG local (1440×1120) • Bảng trạng thái tương tác và quy tắc Cooldown", size=12, color=TOKENS["muted"])
    return s.save("feedback-states-1440.svg")


def main():
    screens = [
        build_desktop_1440_expanded(),
        build_desktop_1280_initial(),
        build_desktop_1280_low_rating(),
        build_mobile_390_expanded(),
        build_states_1440(),
    ]
    manifest = {
        "status": "local-svg-handoff-not-synced-to-figma",
        "feature": "post-submission-exam-feedback",
        "tokens": TOKENS,
        "screens": screens,
    }
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    total_text = sum(item["textLayers"] for item in screens)
    print(f"Generated {len(screens)} SVGs ({total_text} text layers) and manifest.json.")


if __name__ == "__main__":
    main()
