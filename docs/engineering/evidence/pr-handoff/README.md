# Bàn giao quyết định MVP và rà soát Google OAuth

PR quy tắc #8 đã merge tại 733b91e trong lúc rà soát OAuth. Phần bổ sung nằm trên nhánh `codex/oauth-integration-handoff`, không mở lại hoặc sửa lịch sử commit #8. DOCX cập nhật tiến độ #1–#8, các quyết định mới và audit tích hợp BE/FE.

Ảnh được raster hóa từ PDF do Microsoft Word xuất từ DOCX thật, mở read-only và tắt macro:

- `mvp-decisions-page-7.png`: trang 7/11, chỉ MySQL và phạm vi MVP đã chốt.
- `word-handoff-page-9.png`: trang 9/11, bàn giao #4–#7 và phần còn thiếu.
- `oauth-integration-audit-page-10.png`: trang 10/11, #8 đã merge và kết quả rà soát OAuth.

Đã render và xem đủ **11 trang** của bản cuối; bảng nằm trong lề, 3 sơ đồ cũ giữ nguyên và được chú thích đúng bối cảnh. Bộ render LibreOffice không có soffice.exe; dùng Word native đã cài, không cài thêm công cụ. Kiểm tra DOCX ZIP/media, 8 mục PR và link PR/CI nguồn hợp lệ. Không chứa secret hoặc dữ liệu cá nhân thật.

Rà soát remote: develop b2152a3 chưa có auth; #7 chứa HEAD #6, các endpoint me/start/callback/logout, lịch sử/thống kê khớp qua kiểm tra mã. CI trên HEAD #6/#7 success; không chạy lại mã hoặc đăng nhập Google thật trong tác vụ tài liệu này. #5 vẫn thiếu ảnh đúng revision, #6/#7 chưa có Google client thật. Không tạo PR auth trùng phạm vi.

Chính sách giữ lượt khách 7 ngày là quyết định đích chưa triển khai TTL; không xóa dữ liệu. Chỉ chốt nội dung và cập nhật tài liệu, không merge/deploy dịch vụ. CI của commit bàn giao được xác minh riêng trong PR.
