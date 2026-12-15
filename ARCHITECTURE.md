# Kiến trúc đề xuất

Quyết định ngày 15/12/2026: chỉ dùng MySQL 8.0 cho database ứng dụng; QA tích hợp trên dịch vụ MySQL80 8.0.46 với database/tài khoản riêng. Giữ stack hiện có, không thêm database dịch vụ khác hoặc SQLite fallback. MVP Tiếng Anh một đáp án đúng; Google OIDC và phiên tài khoản 7 ngày nằm ở PR #6/#7, chưa merge. Trước mắt chạy local, chưa triển khai dịch vụ ngoài/trả phí. Chính sách đích giữ lượt khách 7 ngày sau kết thúc chưa có tác vụ TTL; không xóa dữ liệu trong thay đổi tài liệu này. Chi tiết tại REVIEW.md.

Cập nhật worker trong workspace: `worker/` đã có CLI discovery theo host được khai báo, tải PDF có robots/timeout/retry/giới hạn tốc độ, chống trùng checksum, trích text theo trang và chuẩn hóa trắc nghiệm A–D thành JSON staging. Không tự xuất bản; chưa có OCR, parser đa dạng thức hoặc nguồn THPT thực tế được xác minh. Xem [hướng dẫn worker](worker/README.md). Các mô tả worker chưa triển khai bên dưới là bối cảnh ban đầu.

Cập nhật backend trong workspace: `backend/app/` triển khai FastAPI và SQLAlchemy với bảng phiên bản đề bất biến, lượt làm và kết quả JSON trong giao dịch. Nội dung câu/lựa chọn/đáp án hiện lưu trong package JSON nội bộ của phiên bản, chưa tách các bảng Question/AnswerKey bên dưới. Worker CLI đóng lượt hết hạn, CLI nhập JSON kiểm tra điều kiện xuất bản. Có MySQL driver và CI test MySQL; kiểm chứng MySQL local chưa thực hiện. Xem `backend/README.md` để biết phạm vi và hạn chế hiện tại. Các mô tả “chưa triển khai backend” bên dưới là trạng thái ban đầu trước thay đổi này.

Phạm vi review: PR #1 chứa CI, quy tắc và yêu cầu hệ thống; mã frontend và ảnh chạy thật nằm riêng trong PR #2. Các mô tả FE đã hoạt động bên dưới nói về nhánh PR #2, chưa phải develop.

## Công nghệ và trạng thái hiện tại

- Frontend: React + TypeScript + Vite tại `frontend/`, ưu tiên PC 1440/1280 px, có responsive cho màn hình nhỏ. Không dùng Next.js.
- API: Python + FastAPI, nơi kiểm tra quyền và chấm điểm.
- Worker: Python, chạy tác vụ crawl và xử lý PDF ngoài request của người làm bài.
- MySQL: database chính cho đề, phiên bản đề, câu hỏi, lượt làm, câu trả lời và người dùng; chủ dự án chọn ngày 14/12/2026. Chưa khởi tạo database hoặc tích hợp backend.
- Lưu file: thư mục cục bộ lúc phát triển; object storage khi triển khai.
- MVP có thể chạy worker bằng lệnh; chỉ thêm hàng đợi khi có nhu cầu chạy nền thực tế.
- Đăng nhập Google OIDC qua backend FastAPI, cookie phiên HttpOnly; xem `docs/engineering/google-auth.md`. Nơi triển khai chưa lựa chọn. Backend auth đã có mã/test; chưa xác minh với Google client thật.

Frontend development có mock API Node.js tại `frontend/mock/` để thử luồng và giữ đáp án ngoài client. Đây là công cụ kiểm tra giao diện, không phải backend sản phẩm. Đáp án chỉ trả sau nộp; chưa có DB, OAuth, worker tự đóng lượt nền hoặc phiên production. Tự động đóng lượt trong mock diễn ra khi có request tiếp theo sau hạn nộp. Lịch sử demo do người dùng chủ động lưu trên trình duyệt, khác lịch sử tài khoản tương lai.

## Mô hình dữ liệu tối thiểu

| Thực thể | Vai trò |
| --- | --- |
| User | Tài khoản và thông tin tối thiểu cần thiết |
| SourceDocument | URL nguồn, quyền sử dụng, checksum, vị trí PDF |
| ImportJob | Trạng thái nhập, lỗi, phiên bản parser |
| Exam / ExamVersion | Thông tin đề và bản nội dung bất biến đã xuất bản |
| Question / Option | Câu hỏi, lựa chọn, tài nguyên hình ảnh |
| AnswerKey | Đáp án và cấu hình chấm, chỉ server truy cập |
| Attempt / AttemptAnswer | Phiên bản đề, chủ sở hữu, thời gian, câu trả lời, kết quả |

JSON nhập đề chứa đáp án và là dữ liệu nội bộ. Dữ liệu đề gửi đến trình duyệt dùng hợp đồng riêng, loại bỏ đáp án và lời giải trước khi nộp.

## Lượt làm bài

Server tạo lượt làm gắn với phiên bản đề và hạn nộp. Khách dùng phiên ẩn danh với token khó đoán, kiểm tra quyền qua cookie an toàn; người đăng nhập gắn thêm user ID. Không cho truy cập lượt làm chỉ bằng ID tuần tự.

Server kiểm tra lựa chọn hợp lệ, thời hạn và trạng thái trước khi chấm. Nộp bài và ghi điểm thực hiện trong giao dịch, xử lý nộp lặp an toàn. Việc đóng lượt hết hạn phải hoạt động cả khi người dùng đóng tab; cơ chế thực thi được thiết kế khi triển khai API.

Chính sách lưu dữ liệu khách, đăng nhập và phiên sẽ được chốt trước triển khai. Thống kê MVP tính từ các lượt đã nộp; chưa cần kho dữ liệu riêng.

## Pipeline nhập đề

`discovered → downloaded → extracted → normalized → needs_review → published`

Công việc lỗi chuyển sang `failed` với lý do có thể kiểm tra; chạy lại phải tránh tạo đề trùng. Đề chỉ chuyển sang `published` sau khi validate và được duyệt.

Parser cần giữ thứ tự câu, mã đề, trang nguồn và cảnh báo chất lượng. Không suy đoán đáp án khi PDF không có đáp án rõ ràng. OCR và biểu thức toán cần đối chiếu trực quan với PDF.
