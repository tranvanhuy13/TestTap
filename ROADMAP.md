# Kế hoạch triển khai

## Kế hoạch nghiệm thu hiện tại — 15/12/2026

PR #1–#12 đã tích hợp vào develop f5ba6fd, gồm luồng khách, tài khoản server, worker PDF text và admin crawl. Merge không thay nghiệm thu Google/PDF thật hoặc quyền triển khai.

| Gói | Công việc | Điều kiện hoàn tất |
| --- | --- | --- |
| Tài liệu/DOCX | Đồng bộ trạng thái, render và xem từng trang | Giữ bàn giao lịch sử, không cắt/tràn nội dung; ảnh đúng snapshot |
| Kiểm thử | E2E agent-browser → FastAPI/MySQL QA, coverage, ba lượt Lighthouse | Có assertion và báo cáo/CI đúng HEAD; không gọi coverage mock là coverage React |
| Google thật | Client development, consent, login/logout, hai tài khoản thử quyền | Google thật/UI sau login hoạt động; người dùng đăng nhập Cloud vì Google chặn automation |
| PDF thật | Cặp đề–đáp án có quyền, staging và người duyệt | Đối chiếu đủ câu/đáp án/lời giải, không tự xuất bản; làm bài trọn luồng trên QA |
| TTL | Dry-run mặc định, giữ lượt khách 7 ngày sau kết thúc | Test biên thời gian, không xóa bài đang làm/tài khoản, chạy lại an toàn; chỉ xóa dữ liệu QA |
| Vận hành | Rate limit, log không secret, phát hiện job kẹt, backup/restore | Chặn quá ngưỡng nhưng không mất bài hợp lệ; phục hồi/restore QA được kiểm chứng |
| GitHub | Enforcement/required checks, auto-labeler, reviewer/bot | Cấu hình remote và hành vi thực; approval từ reviewer độc lập |
| Sau MVP | OCR, nhiều mã, đúng–sai/trả lời ngắn | Contract/thang điểm riêng và fixture có quyền; kiểm duyệt trường hợp không chắc |

Làm tài liệu/E2E trước, Google/PDF khi có đầu vào; TTL/vận hành trước triển khai. Mỗi gói qua PR mở/non-draft, có DOCX/ảnh/nhãn/CI. Hướng dẫn: [acceptance.md](docs/engineering/acceptance.md). Không tick từ kế hoạch hoặc triển khai production.

## Kế hoạch ban đầu — giữ làm lịch sử trước PR #1–#12

Phạm vi review: PR #1 chứa CI, quy tắc và yêu cầu hệ thống; mã frontend và ảnh chạy thật nằm riêng trong PR #2. Các mô tả FE đã hoạt động bên dưới nói về nhánh PR #2, chưa phải develop.

## 0. Duyệt bộ khung

Đã first commit, tạo `develop` và mở PR frontend. Đã chốt React + TypeScript + Vite, backend Python và database MySQL; FastAPI là lựa chọn API đề xuất. Nguồn đề được phép và phương thức đăng nhập còn cần xác nhận.

- Chốt cấu trúc, công nghệ, phạm vi dạng câu hỏi và quy tắc.
- Chọn nguồn đề được phép và phương thức đăng nhập.
- Thay đổi tiếp theo qua PR mở về `develop`, kèm ảnh minh chứng; merge/deploy cần chỉ dẫn tương ứng.

## 1. Lát cắt làm bài khách

- Frontend đã có luồng demo với API mẫu Node cục bộ; tiếp theo khởi tạo backend Python và MySQL, thay API mẫu bằng API thật.
- Tạo đề mẫu hợp lệ, tự tạo; thiết kế schema nội bộ và contract công khai.
- Hoàn thành chọn đề → làm bài → nộp → chấm phía server → kết quả.
- Kiểm tra không lộ đáp án, hết giờ và nộp lặp.

## 2. Nhập đề từ PDF

Tìm nguồn và thiết kế pipeline tiến hành song song. Xem `docs/data/source-research.md`, `docs/data/import-pipeline.md` và contract dự thảo `contracts/schemas/exam-import.schema.json`. Fixture tự tạo không phải nội dung đã duyệt xuất bản; nguồn có điều khoản tái sử dụng vẫn cần kiểm tra từng item.

- Tạo danh mục nguồn, tải có kiểm soát và chống trùng.
- Trích xuất PDF text, tạo JSON và báo cáo lỗi.
- Đối chiếu đáp án, duyệt và xuất bản một đề thực tế có quyền sử dụng.
- Bổ sung OCR sau khi luồng PDF text hoạt động ổn định.

## 3. Tài khoản và thống kê

- Triển khai đăng nhập, quyền dữ liệu và lưu lượt làm theo tài khoản.
- Làm trang lịch sử, xem lại kết quả và thống kê theo môn/thời gian.
- Kiểm tra không truy cập chéo lịch sử giữa tài khoản.

## 4. Chuẩn bị vận hành

- Chốt retention dữ liệu khách, backup, log và theo dõi lỗi.
- Kiểm tra luồng chính trên PC 1440/1280 px và responsive màn hình nhỏ, giới hạn tải và khôi phục tác vụ lỗi.
- Chuẩn bị triển khai và tài liệu vận hành theo môi trường được duyệt.
