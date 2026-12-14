# Trạng thái bảo vệ nhánh

Ngày kiểm tra: 2026-12-14 (Asia/Saigon).

- Repository: https://github.com/tranvanhuy13/TestTap
- Connector xác nhận có quyền admin; nhánh mặc định trong metadata là `main`.
- Danh sách branch trả về rỗng, repo chưa có commit. Chưa tạo `master`, `develop` hoặc first commit.
- Chưa xác minh hoặc bật được ruleset remote: connector không hỗ trợ quản lý ruleset, GitHub Settings trong phiên agent-browser chưa đăng nhập và hiển thị trang không tìm thấy.
- Không có thay đổi remote nào được thực hiện trong bước này.

## Cấu hình đã chuẩn bị

[release-branch-ruleset.json](../../infra/github/release-branch-ruleset.json) yêu cầu PR, một approval, xử lý hội thoại; chặn xóa nhánh và force-push trên cả main/master. Không có bypass. Chưa bắt buộc CI vì chưa có check thực tế.

Để áp dụng qua giao diện: đăng nhập GitHub bằng tài khoản quản trị, mở https://github.com/tranvanhuy13/TestTap/settings/rules và dùng chức năng nhập ruleset JSON nếu giao diện cung cấp; hoặc tạo branch ruleset với cùng nội dung. Sau lưu phải kiểm tra enforcement là Active, target đúng main/master, rule và bypass đúng payload. Không cần push bộ khung để chuẩn bị ruleset nhắm tên nhánh tương lai nếu GitHub cho phép.

Chỉ cập nhật trạng thái thành đã bảo vệ sau khi đọc lại cấu hình GitHub thực tế. Nếu GitHub chưa cho cấu hình repo rỗng, giữ yêu cầu chờ duyệt first commit; không tự tạo commit để vượt bước này.
