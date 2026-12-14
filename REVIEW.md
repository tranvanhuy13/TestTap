# Các quyết định và hạng mục cần duyệt

Phạm vi review: PR #1 chứa CI, quy tắc và yêu cầu hệ thống; mã frontend và ảnh chạy thật nằm riêng trong PR #2. Các mô tả FE đã hoạt động bên dưới nói về nhánh PR #2, chưa phải develop.

Trạng thái: **Chủ dự án đã cho phép first commit và tạo develop ngày 14/12/2026**. Các lựa chọn sản phẩm/công nghệ bên dưới vẫn là đề xuất trừ khi được chốt riêng; cho phép commit không đồng nghĩa cho phép triển khai.

| Hạng mục | Đề xuất |
| --- | --- |
| Cấu trúc | Một repository, tách web / API / worker |
| Công nghệ | Frontend React + TypeScript + Vite đã khởi tạo; database đã chọn MySQL; backend Python/FastAPI và tích hợp DB còn chờ triển khai |
| Luồng khách | Không đăng nhập, làm bài và xem kết quả ngay |
| Tài khoản | Lưu lịch sử và thống kê; chưa ghép lượt khách cũ |
| Dữ liệu | PDF → text/OCR → JSON nội bộ có đáp án → duyệt → xuất bản |
| Dạng câu MVP | Một đáp án đúng; mở rộng dạng khác sau khi chốt contract |
| Quản trị MVP | Công cụ nội bộ để duyệt, chưa cần dashboard riêng |
| Skill set | Tám skill tại .agent/skills (gồm UI/UX, browser, CI, PR labels, React Best Practices), prompt tác vụ tại .codex/prompts; prompt hệ thống upstream chỉ lưu tham khảo |
| Repository | https://github.com/tranvanhuy13/TestTap |

## Cần chốt trước khi triển khai tính năng tương ứng

- Môn và năm đề ưu tiên; nguồn được phép thu thập.
- Có cần dạng đúng/sai, trả lời ngắn ngay trong phiên bản đầu không.
- Đăng nhập bằng email hay nhà cung cấp bên ngoài.
- Thời hạn giữ lượt làm khách và yêu cầu tiếp tục bài khi tải lại trang.
- Nền tảng triển khai và ngân sách vận hành.

Việc duyệt tài liệu không đồng nghĩa cho phép tự động push hoặc triển khai. Thực hiện thao tác Git theo chỉ dẫn tiếp theo của chủ dự án.
