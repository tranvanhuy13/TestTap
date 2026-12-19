# Giao diện sau khi áp dụng thiết kế — 19/12/2026

Ảnh từ **React build chạy thật**, agent-browser 0.45.0 với API fixture tổng hợp qua `scripts/account_ui_acceptance.py`. Đây là kiểm chứng hiển thị/tương tác; không thay nghiệm thu Google thật hoặc MySQL/API liền mạch. Dữ liệu, tên tài khoản trong ảnh đều tổng hợp.

| Ảnh | Viewport | Trạng thái |
| --- | --- | --- |
| progress-desktop.png | 1440×1000, toàn trang | KPI riêng, biểu đồ/phân bố hai cột |
| progress-1280.png | 1280×900, toàn trang | PC hẹp |
| progress-390.png | 390×844, toàn trang | KPI hai cột, nội dung xếp dọc |
| history-search.png | 1440×1000 | Tìm kiếm bằng Enter từ trang 2, reset về trang đầu |
| history-mobile.png | 390×844, toàn trang | 20 card/trang, ô tìm đủ rộng; bảng desktop ẩn |
| progress-loading.png | 1440×1000 | Request bị giữ đến khi chụp xong, placeholder chưa có số liệu |
| progress-empty.png | 1440×1000 | Bộ lọc không có kết quả |
| progress-error.png | 1440×1000 | API 503 và nút thử lại |
| session-expired.png | 390×844 | API 401 mở modal đăng nhập, có lý do hết phiên |

`results.json` ghi các ca đạt. Sau ảnh hết phiên, test bấm Google với endpoint fixture và xác minh `returnTo=/progress`; không kết nối Google thật. Bộ QA đóng session/browser và server fixture khi hoàn tất. Script QA Google thủ công local là luồng riêng, không dùng ảnh fixture để tick kết quả thật.

Các ảnh của revision cũ vẫn giữ ở thư mục `../account-statistics/`. Bộ SVG trong `docs/design/account-statistics/` là thiết kế nguồn, chưa cập nhật canvas Figma vì quota MCP vẫn chặn. Revision mã chụp ảnh của lượt này ghi trong DOCX và PR; CI sinh lại ảnh đúng HEAD.
