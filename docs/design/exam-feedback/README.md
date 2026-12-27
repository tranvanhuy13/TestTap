# Thiết kế giao diện tính năng đánh giá sau nộp bài — TestTap

Ngày 27/12/2026. Bộ thiết kế SVG local chỉnh sửa được cho tính năng **đánh giá 1–5 sao, câu hỏi chọn trong form và nhận xét tùy chọn** xuất hiện sau lần nộp bài đầu tiên trên trang **Kết quả và lời giải**, kèm cơ chế cooldown.

Chi tiết đặc tả luồng, quy tắc cooldown, hợp đồng API và schema MySQL đề xuất xem tại [DESIGN.md](DESIGN.md).

## Trạng thái bàn giao

- **Thiết kế SVG local (chưa đồng bộ Figma):** Các file `.svg` là nguồn vector chỉnh sửa được, chứa hoàn toàn các lớp `<text>` và vector thuần, không nhúng ảnh raster (`<image>`) hoặc `<script>`.
- PNG trong `previews/` chỉ là **ảnh xem trước thiết kế**, không phải bằng chứng ứng dụng đã chạy thật.
- Tính năng chưa được triển khai trong `frontend/` hoặc `backend/`.

## Đồng bộ với hệ thống TestTap

- Font thiết kế: `Inter, Segoe UI, Arial, sans-serif`.
- Design tokens lấy trực tiếp từ `frontend/src/styles.css`:
  - Brand: `#0b6b50`, brand-dark: `#07503d`, tint: `#edf7f1`
  - Text: `#202923`, muted: `#66706b`, canvas: `#f6f8f6`, line: `#e2e7e3`
  - Error: `#a33030` trên `#fff0ed`; Star accent: `#c88a12` trên `#fef6e4`
  - Bo góc thẻ: `8 px`, nút bấm: `6 px`, chip/pill: `999 px`
- Giữ nguyên khung trang **Kết quả và lời giải** hiện có (`frontend/src/pages/Results.tsx`): header TestTap (`Thư viện đề`, `Lịch sử`, `Tiến bộ`, tài khoản), tiêu đề `Kết quả và lời giải`, thanh tổng kết điểm và khối xem lại câu hỏi bên dưới.
- Thẻ đánh giá đặt **inline giữa khối tổng kết điểm và khu vực xem lại câu hỏi** để không che điểm số và không cản người học xem đáp án.

## Danh sách màn hình SVG

| File SVG | Kích thước | Nội dung |
| --- | --- | --- |
| `feedback-result-1440-expanded.svg` | 1440×1260 | Desktop 1440 px — Trang Kết quả với thẻ đánh giá mở rộng (chọn 4 sao, chip điểm hài lòng, câu hỏi radio tiếp tục luyện tập, ô nhận xét tùy chọn) |
| `feedback-result-1280-initial.svg` | 1280×1040 | Desktop 1280 px — Trạng thái xuất hiện lần đầu (thu gọn 1 hàng, mời chọn 1–5 sao, không đẩy sâu khu vực xem đáp án) |
| `feedback-1280-low-rating.svg` | 1280×1180 | Desktop 1280 px — Nhánh đánh giá thấp (2 sao) tự động chuyển câu hỏi sang nhóm khó khăn gặp phải + nhận xét tùy chọn |
| `feedback-result-390-expanded.svg` | 390×1640 | Mobile 390 px — Bố cục 1 cột, ngôi sao và chip wrap gọn, vùng bấm tối thiểu 44 px, không tràn ngang |
| `feedback-states-1440.svg` | 1440×1120 | Bảng 4 trạng thái tương tác & cooldown: Đang gửi, Đã gửi thành công (cooldown 30 ngày + 5 lượt), Lỗi gửi (giữ nguyên dữ liệu + Thử lại), và Đang trong cooldown (ẩn thẻ, giữ trang Kết quả sạch) |

## Tái tạo và kiểm tra cục bộ

Từ thư mục gốc repository:

```powershell
python docs/design/exam-feedback/generate.py
python docs/design/exam-feedback/check.py
python docs/design/exam-feedback/check.py --render
```

- Hai lệnh đầu chỉ cần Python 3.12: tái tạo toàn bộ 5 file SVG, cập nhật `manifest.json`, kiểm tra cú pháp XML, không có `<image>`/`<script>` và đếm chính xác số lớp chữ.
- Lệnh `--render` dùng `agent-browser` (từ `frontend/node_modules`) để mở từng SVG qua server loopback, kiểm tra mọi `<text>` nằm trong `viewBox` (`textWithinCanvas: true`) và xuất ảnh xem trước vào `previews/`.

## Khi nhập vào Figma

1. Mở file Figma TestTap và chọn trang đích phù hợp cạnh nhóm màn hình `Kết quả và lời giải`.
2. Kéo thả từng file `.svg` vào canvas để giữ nguyên các lớp vector và text.
3. Kiểm tra lại font Inter, auto-layout và liên kết token/component (header, button, chip, star rating) trong thư viện Figma trước khi chốt bản Figma.
