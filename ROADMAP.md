# Kế hoạch triển khai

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
