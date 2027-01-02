# Kiến trúc TestTap

> Cập nhật 02/01/2027: chủ dự án yêu cầu thay toàn bộ phần SQLite ứng dụng sang **Neon PostgreSQL** và chuyển dữ liệu VPS qua Neon; MySQL 8.0 vẫn được hỗ trợ. Xem [runbook Neon PostgreSQL](docs/engineering/neon-postgres.md). Mã đang được kiểm thử/đưa qua PR; không đồng nghĩa production đã chuyển traffic.

Kiến trúc triển khai hiện hành (25/12/2026): browser → `testtap.io.vn/api/*` → Vercel server-side proxy → HTTPS `api.testtap.io.vn` → Caddy/FastAPI tại VPS `161.248.147.14`. FE Git integration dùng `frontend/`, Production Branch `develop`. Backend sau push CI xanh: GitHub runner build linux/amd64 → push GHCR theo SHA → SSH trigger digest → VPS pull/chạy candidate → health → Caddy graceful reload chuyển traffic → probe/drain → stop/remove container cũ. Giữ image/release để phục hồi, chưa build trên VPS hoặc deploy DB/migration/worker; readiness/data 503, live 200, admin 404. Pipeline mới còn chờ merge/nghiệm thu GHCR end-to-end. OCI là phương án lịch sử, không tự apply/destroy. Hướng dẫn tại `deploy/vps/README.md`, bằng chứng tại `docs/engineering/vps-deployment.md`.

Cập nhật hạ tầng theo PR [#26](https://github.com/tranvanhuy13/TestTap/pull/26) / [#27](https://github.com/tranvanhuy13/TestTap/pull/27), ngày 20/12/2026: đã có cấu hình OCI hai VM ARM A1 tách App public và MySQL private, runtime Docker Compose + Caddy, frontend Vercel. Terraform tách bootstrap tenancy / deployment prod và hai module dùng provider `oracle/oci`. Đây là cấu hình đã merge, chưa xác nhận triển khai production. Mô tả “nơi triển khai chưa lựa chọn” phía dưới là bối cảnh cũ; quy tắc hiện hành tại [RULES.md](RULES.md), checklist vận hành tại [oracle-deployment.md](docs/engineering/oracle-deployment.md).

Quyết định ngày 15/12/2026: chỉ dùng MySQL 8.0 cho database ứng dụng; QA tích hợp trên dịch vụ MySQL80 8.0.46 với database/tài khoản riêng. Giữ stack hiện có, không thêm database dịch vụ khác hoặc SQLite fallback. MVP Tiếng Anh một đáp án đúng; Google OIDC và phiên tài khoản 7 ngày đã tích hợp qua #6/#12, chưa nghiệm thu Google client thật. Trước mắt chạy local, chưa triển khai dịch vụ ngoài/trả phí. Chính sách đích giữ lượt khách 7 ngày sau kết thúc chưa có tác vụ TTL; không xóa dữ liệu trong thay đổi tài liệu này. Chi tiết tại REVIEW.md.

Cập nhật worker trong workspace: `worker/` đã có CLI discovery theo host được khai báo, tải PDF có robots/timeout/retry/giới hạn tốc độ, chống trùng checksum, trích text theo trang và chuẩn hóa trắc nghiệm A–D thành JSON staging. Không tự xuất bản; chưa có OCR, parser đa dạng thức hoặc nguồn THPT thực tế được xác minh. Xem [hướng dẫn worker](worker/README.md). Các mô tả worker chưa triển khai bên dưới là bối cảnh ban đầu.

Cập nhật backend trong workspace: `backend/app/` triển khai FastAPI và SQLAlchemy (hỗ trợ **Neon PostgreSQL** qua `psycopg` và **MySQL 8.0** qua `PyMySQL`), được tổ chức theo mô hình nền tảng + miền nghiệp vụ gồm `core/` (auth, assets, navigation, operations, subjects), `db/` (database, migrations, retention, postgres_transfer), `exams/` (catalog, discovery, importer, quick_practice, service, study_mode, wrong_questions), `learner/` (feedback, question_reports, statistics, study_rhythm, topic_analytics) và `admin/` (crawl, management, ocr, analyze_tasks, `templates/admin_crawl.html`), giữ nguyên hai entrypoint `backend/app/main.py` và `backend/app/cli.py`. Nội dung câu/lựa chọn/đáp án hiện lưu trong package JSON nội bộ của phiên bản, chưa tách các bảng Question/AnswerKey bên dưới. Worker CLI đóng lượt hết hạn, CLI nhập JSON kiểm tra điều kiện xuất bản. Xem `backend/README.md` và `STRUCTURE.md` để biết cấu trúc và phạm vi hiện tại. Các mô tả “chưa triển khai backend” bên dưới là trạng thái ban đầu trước thay đổi này.

PR #1–#12 đã tích hợp vào develop tại f5ba6fd; các kết quả kiểm tra phải gắn với revision, không suy từ mô hình thiết kế.

## Công nghệ và trạng thái hiện tại

- Frontend: React + TypeScript + Vite tại `frontend/`, ưu tiên PC 1440/1280 px, có responsive cho màn hình nhỏ. Không dùng Next.js.
- API: Python + FastAPI, nơi kiểm tra quyền và chấm điểm.
- Worker: Python, chạy tác vụ crawl và xử lý PDF ngoài request của người làm bài.
- MySQL: database chính cho đề, phiên bản đề, câu hỏi, lượt làm, câu trả lời và người dùng; chủ dự án chọn ngày 14/12/2026. Backend đã tích hợp; MySQL là database runtime duy nhất.
- Lưu file: thư mục cục bộ lúc phát triển; object storage khi triển khai.
- Worker chấm hết hạn chạy riêng; admin crawl dùng hàng đợi file local lưu bền, tối đa 20 tác vụ đang chờ/chạy và một worker. Chưa tự phục hồi lock hoặc triển khai đa máy.
- Đăng nhập Google OIDC qua backend FastAPI, cookie phiên HttpOnly; xem `docs/engineering/google-auth.md`. Nơi triển khai chưa lựa chọn. Backend auth đã có mã/test; chưa xác minh với Google client thật.

API mock Node tại frontend/mock chỉ là công cụ thử riêng khi bật rõ. Mặc định frontend dùng FastAPI: đáp án/chấm điểm phía server, lưu lựa chọn vào MySQL, worker đóng lượt hết hạn. Lịch sử và thống kê tài khoản lấy từ server; không còn HistoryProvider lưu cục bộ trong frontend sản phẩm.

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

Server kiểm tra lựa chọn hợp lệ, thời hạn và trạng thái trước khi chấm. Nộp bài và ghi điểm thực hiện trong giao dịch, xử lý nộp lặp an toàn. Worker backend chạy lệnh worker để đóng lượt hết hạn cả khi tab đã đóng; API cũng chốt khi có request sau hạn.

Chính sách đã chốt: phiên tài khoản hết hạn tuyệt đối sau 7 ngày; giữ lượt khách 7 ngày sau kết thúc. Tác vụ TTL và vận hành còn cần triển khai/nghiệm thu. Thống kê MVP tính từ các lượt đã nộp; chưa cần kho dữ liệu riêng.

## Pipeline nhập đề

`discovered → downloaded → extracted → normalized → needs_review → published`

Công việc lỗi chuyển sang `failed` với lý do có thể kiểm tra; chạy lại phải tránh tạo đề trùng. Đề chỉ chuyển sang `published` sau khi validate và được duyệt.

Parser cần giữ thứ tự câu, mã đề, trang nguồn và cảnh báo chất lượng. Không suy đoán đáp án khi PDF không có đáp án rõ ràng. OCR và biểu thức toán cần đối chiếu trực quan với PDF.
