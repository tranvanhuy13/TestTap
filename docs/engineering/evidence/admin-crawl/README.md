# Bằng chứng công cụ admin crawl

`entry.png` là ảnh trang FastAPI chạy thật tại `/admin/crawl`, chụp bằng agent-browser 0.45.0 trong lượt triển khai ngày 15/12/2026. Kích thước ảnh/viewport mặc định: 1262 × 568. Trạng thái trước kết nối quản trị; không chứa khóa hoặc dữ liệu thu thập. UI trong ảnh thuộc thay đổi chức năng trên nhánh `codex/feature/admin-exam-crawl`; snapshot mã nguồn xác định trong DOCX bàn giao và mô tả PR. Sau khi cập nhật nền `develop` 219539b, route HTML được giữ nguyên.

- Đã kiểm tra trang mở trên trình duyệt và xem lại ảnh.
- API kiểm tra bằng TestClient; worker dùng fixture tự tạo và mock mạng.
- Chưa có ảnh giao diện sau xác thực, trạng thái tác vụ trên browser hoặc viewport 1440/1280/mobile. Ảnh này không chứng minh toàn bộ luồng UI đã nghiệm thu.
- Chưa crawl PDF THPT thật có quyền, chưa kiểm tra Google thật hoặc phân quyền admin theo tài khoản.
