# Backend TestTap

SQLite tạm thời được hỗ trợ từ 26/12/2026 theo yêu cầu chủ dự án. Xem [migration và vận hành](../docs/engineering/sqlite-temporary.md). Ví dụ: `DATABASE_URL=sqlite:////var/lib/testtap/testtap.sqlite`; chạy `python -m backend.app.cli migrate` với API/worker đã dừng. Không tự fallback khi thiếu cấu hình. Các lệnh MySQL bên dưới vẫn áp dụng cho engine MySQL.

Google OAuth và phiên tài khoản: xem [cấu hình, migration và contract](../docs/engineering/google-auth.md). Từ root, database cũ phải chạy `python -m backend.app.cli migrate` trước khi chạy phiên bản này. Chưa có Google OAuth client trong workspace; đăng nhập Google thật chưa được xác minh. Khách vẫn làm bài/xem kết quả; lịch sử và thống kê bắt buộc đăng nhập.

FastAPI + SQLAlchemy; MySQL là database duy nhất khi chạy ứng dụng. Đã có luồng khách, Google OAuth, phiên tài khoản, lịch sử và thống kê theo tài khoản. Google client chưa được cấu hình để xác minh đăng nhập thật. Worker crawl/PDF được quản lý riêng tại `worker/`. Không triển khai production trong thay đổi này.

## Chạy local (PowerShell)

Cài uv trước; từ root repository, dùng Python 3.12 và môi trường `.venv` ở root:

```powershell
uv sync --locked
$env:DATABASE_URL='mysql+pymysql://testtap:local-password@127.0.0.1:3306/testtap?charset=utf8mb4'
$env:APP_ORIGIN='http://127.0.0.1:5173'
$env:COOKIE_SECURE='false'
uv run --locked python -m backend.app.cli init-db
uv run --locked python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Tạo database MySQL 8 và tài khoản local trước bằng công cụ quản trị. `init-db` chỉ tạo bảng còn thiếu, không phải migration nâng cấp schema. `.env.example` là mẫu; ứng dụng đọc biến môi trường, không tự nạp file `.env`. Không đưa thông tin kết nối thật vào Git.

Terminal thứ hai cùng môi trường: `uv run --locked python -m backend.app.cli worker`. Worker chấm các lượt hết hạn mỗi 5 giây cả khi tab đóng. Cần giám sát/restart process khi triển khai sau này; không có worker thì API chỉ chốt hết hạn khi có request tiếp theo.

Từ `frontend/`, chạy `npm run dev` để dùng FastAPI mặc định tại `http://127.0.0.1:8000`. Có thể đổi địa chỉ bằng `TESTTAP_API_URL`. Chỉ dùng API mẫu khi đặt `$env:TESTTAP_API_MODE='mock'`; không tự fallback mock khi backend lỗi. Preview cổng 4173 cần đổi `APP_ORIGIN` tương ứng. Cookie mặc định Secure/HttpOnly/SameSite=Strict, chỉ tắt Secure cho HTTP loopback. Không bật CORS; dùng cùng origin qua proxy.

## Kiểm tra vận hành

Quyền crawl dùng phiên Google và allowlist Gmail `ADMIN_GOOGLE_EMAILS` phía server. `/api/auth/me` trả thêm `role: admin|user`; trang HTML và từng API crawl đều kiểm tra quyền. Đã bỏ xác thực khóa `ADMIN_CRAWL_TOKEN`; request ghi qua cookie bắt buộc Origin khớp. Không cần migration. Xem [cách cấu hình và sử dụng](../docs/data/admin-crawl.md). Dev proxy hỗ trợ `/admin` cùng origin frontend; chính sách chặn admin public của Caddy/Vercel vẫn giữ nguyên.

Kiểm tra API: `/api/health/live` chỉ xác nhận process; `/api/health/ready` chạy SELECT 1 trên MySQL và trả 503 khi không sẵn sàng. Hai endpoint không chứng minh worker đang chạy. API có rate limit theo peer socket cho tạo lượt/OAuth/admin trong một process; không áp gate này lên lưu/nộp bài. Chạy với `--no-access-log` để tránh log query callback Google; log ứng dụng chỉ ghi route template, method/status. Giới hạn và runbook tại [api-operations.md](../docs/engineering/api-operations.md).

## Đề đã duyệt

Database mới trống; không tự xuất bản fixture. Dùng package theo `contracts/schemas/exam-import.schema.json`, một đoạn đọc tối đa và toàn bộ câu `single_choice`. Công cụ nội bộ chỉ dành cho người có quyền truy cập database, không có endpoint duyệt công khai.

```powershell
uv run --locked python -m backend.app.cli hash path/to/package.json
uv run --locked python -m backend.app.cli publish path/to/package.json
```

Người duyệt xác minh nguồn, đáp án, lời giải rồi ghi reviewer, trạng thái approved và hash vào `review.reviewed_content_sha256`. Hash SHA-256 tính trên toàn package trừ `review`, JSON UTF-8, sort_keys, ensure_ascii=False, separators `(',', ':')`. Sửa nội dung làm mất hiệu lực hash. CLI không tự duyệt. Hash ghi nhận bản nội dung, không thay thế chữ ký hay kiểm tra quyền người duyệt.

Chỉ hỗ trợ `single-choice-equal-10-v1`: mỗi câu trọng số bằng nhau, điểm = 10 × đúng / tổng, làm tròn hai chữ số. Không tuyên bố đây là thang điểm cho mọi đề THPT. Nguồn chưa duyệt, thiếu đáp án, ID trùng, tham chiếu sai, lời giải draft, policy/dạng câu chưa hỗ trợ đều bị chặn. Không sửa phiên bản đã xuất bản; tăng version để nhập bản mới. Lượt cũ giữ version cũ. Mẫu JSON sẵn có vẫn chưa đủ điều kiện xuất bản.

## Contract

Giữ endpoint/payload frontend hiện tại:

| Endpoint | Hành vi |
| --- | --- |
| GET `/api/exams?subject=english` | Bản mới nhất mỗi đề, lọc môn tùy chọn |
| GET `/api/exams/{id}` | Thông tin đề |
| POST `/api/attempts` | `{examId}`, tạo lượt và cookie khách |
| GET `/api/attempts/{id}` | Đề công khai, lựa chọn đã lưu, thời hạn UTC và serverNow |
| PUT `/api/attempts/{id}/answers` | `{questionId, optionId}`, lưu trước hạn |
| POST `/api/attempts/{id}/submit` | Chấm trong giao dịch; nộp lặp trả kết quả cũ |
| GET `/api/attempts/{id}/result` | Chỉ mở đáp án/lời giải sau nộp/hết hạn |

Kết quả thêm `score`; thông tin đề thêm `subject`, `version`. `category=reading` là mapping tạm cho UI hiện tại; chưa phân loại môn/năm đầy đủ. API lỗi trả `{message}`, 400 lựa chọn sai, 404 tài nguyên không tồn tại/không thuộc phiên, 409 đã kết thúc/chưa nộp, 422 body sai, 403 origin sai. Phiên khách dùng token ngẫu nhiên 256 bit trong cookie phiên; DB chỉ lưu hash token. Mất cookie sẽ mất quyền xem lượt; chưa cam kết lịch sử lâu dài. Chưa có chính sách dọn dữ liệu khách, rate limit hay giới hạn số lượt; cần bổ sung trước production.

## Dọn lượt khách sau 7 ngày

CLI `python -m backend.app.cli cleanup-guests` từ root mặc định dry-run, xử lý theo lô; chỉ có `--apply` mới xóa. Chỉ xét lượt khách đã chấm và kết thúc đủ 7 ngày, giữ bài tài khoản/đang làm hoặc mốc lỗi. Chưa tự cài lịch chạy và chưa áp dụng lên dữ liệu người dùng. Xem [quy trình và kiểm thử retention](../docs/engineering/guest-retention.md). Chạy worker `expire` để đóng bài hết hạn trước khi rà retention nếu cần.

## Kiểm thử backend

```powershell
uv run --locked python -m unittest discover -s tests -v
# Database riêng chỉ dùng cho test:
$env:TEST_DATABASE_URL='mysql+pymysql://testtap:test-password@127.0.0.1:3306/testtap_test'
uv run --locked python -m unittest discover -s tests -v
```

Mặc định dùng SQLite tạm để kiểm tra contract/quyền/chấm điểm và lưu dữ liệu qua session mới; không thay thế kiểm chứng lock MySQL. Test nộp đồng thời chỉ chạy với MySQL. Test tạo đề ID ngẫu nhiên và chỉ xóa dữ liệu của test đó. CI có MySQL riêng; kết quả local không phải CI remote.

## Nhịp học

API cá nhân, telemetry chủ động và migration bảo toàn dữ liệu: [contract/vận hành Nhịp học](../docs/engineering/study-rhythm.md). Khi nâng cấp schema hiện có, dừng API/worker và dùng `migrate`; không dùng riêng `init-db`. Không backfill thời gian chủ động từ `elapsedSeconds`.

## Khám phá đề

API phổ biến công khai, đề vừa xem theo tài khoản và bài đang làm đã có contract khớp React. Cần chạy `migrate` khi nâng schema: thêm recent_exam_views, archived_exam_starts và index lượt làm; không tự áp production trong PR. Cleanup khách mới giữ bucket đếm trước khi xóa, trong cùng transaction. Chi tiết quyền, ngày/tuần UTC+7, migration và giới hạn: [thiết kế backend khám phá đề](../docs/engineering/exam-discovery-backend.md).
