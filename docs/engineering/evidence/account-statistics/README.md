# Bằng chứng UI thống kê — 18/12/2026

Ảnh chụp bằng agent-browser 0.45.0 từ bản build React thật qua `scripts/account_ui_acceptance.py`, dữ liệu/API fixture tổng hợp trên loopback. Không có dữ liệu người dùng hoặc phiên Google thật. Ảnh chứng minh giao diện và tương tác với fixture; test backend và CI MySQL là bằng chứng riêng, không suy ra đăng nhập Google thật hoặc E2E tài khoản đã đạt.

| Ảnh | Viewport | Trạng thái |
| --- | --- | --- |
| progress-desktop.png | 1440×1000, toàn trang | Tổng quan, ngày trên biểu đồ, phân bố đúng/sai/bỏ trống |
| progress-1280.png | 1280×900, toàn trang | Bố cục PC |
| progress-390.png | 390×844, toàn trang | Responsive, không tràn ngang trang |
| progress-empty.png | 1440×1000 | Lọc 7 ngày/Toán không có lượt phù hợp |
| progress-error.png | 1440×1000 | API fixture trả 503, có nút thử lại |
| history-search.png | 1440×1000 | Tìm kiếm bằng Enter từ trang 2, trở về trang đầu với một kết quả |

`results.json` ghi các kiểm tra đã đạt; thêm ca API 401 giữa phiên chuyển về đăng nhập. Đã xem ảnh desktop/mobile/rỗng/lỗi/lịch sử; không tuyên bố đã kiểm toán accessibility toàn diện. Revision mã chụp ảnh là commit tính năng đầu tiên của nhánh `codex/account-statistics`; SHA được ghi trong DOCX và mô tả PR. CI sinh lại ảnh đúng HEAD và lưu artifact riêng.
