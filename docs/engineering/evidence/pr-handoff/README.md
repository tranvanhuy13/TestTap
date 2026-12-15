# Kiểm chứng quy tắc PR và DOCX bàn giao

Ảnh `word-handoff-page-9.png` được raster hóa từ PDF do Microsoft Word xuất từ DOCX thật trong lượt cập nhật này. Đây là trang 9/10, ghi tiến độ PR #4–#7, phần đã làm/còn thiếu và revision/CI nguồn; không phải mockup hay ảnh ứng dụng auth.

Đã dùng Word mở read-only, tắt macro, repaginate và xuất PDF; sau đó xem cả 10 trang, sửa bảng tràn lề và kiểm tra lại bản cuối. Giữ 3 sơ đồ cũ, chú thích rõ nhãn MySQL chưa tích hợp trong sơ đồ là bối cảnh 14/12/2026, không phải hiện trạng. Không cài LibreOffice; renderer bundled không dùng được do thiếu soffice.exe, nên dùng Word native đã cài để kiểm tra.

Kiểm tra cấu trúc: DOCX hợp lệ, 3 ảnh gốc giữ nguyên, nội dung bàn giao đủ #1–#7 và link PR/CI đúng revision. Không chạy lại mã của PR lịch sử. CI của từng HEAD #1–#7 được đọc từ GitHub và đều success; việc này không bù ảnh còn thiếu của #5 hoặc đăng nhập Google thật của #6/#7.

Revision: commit chứa thư mục này trên nhánh `codex/pr-handoff-rules`. PR quy trình có CI riêng sau push; không coi ảnh tài liệu hoặc kết quả kiểm tra local là CI.
