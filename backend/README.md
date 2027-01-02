# Backend TestTap

Neon PostgreSQL được sử dụng làm cơ sở dữ liệu chính từ 02/01/2027 theo yêu cầu chủ dự án (thay thế hoàn toàn SQLite tạm thời). Xem [runbook Neon PostgreSQL & chuyển dữ liệu VPS](../docs/engineering/neon-postgres.md). Ví dụ: `DATABASE_URL=postgresql://...@ep-xxx-pooler.ap-southeast-1.aws.neon.tech/testtap?sslmode=require`; không tự fallback khi thiếu cấu hình. Driver MySQL/PyMySQL vẫn được hỗ trợ song song.

Google OAuth và phiên tài khoản: xem [cấu hình, migration và contract](../docs/engineering/google-auth.md). Từ root, database cũ phải chạy `python -m backend.app.cli migrate` trước khi chạy phiên bản này. Chưa có Google OAuth client trong workspace; đăng nhập Google thật chưa được xác minh. Khách vẫn làm bài/xem kết quả; lịch sử và thống kê bắt buộc đăng nhập.

FastAPI + SQLAlchemy; hỗ trợ **Neon PostgreSQL** (`psycopg`) và **MySQL 8.0** (`PyMySQL`). Đã có luồng khách, luyện tập nhanh, khám phá đề, Google OAuth, phiên tài khoản, lịch sử/thống kê, nhịp học, phản hồi sau nộp bài, quản trị thành viên/audit và quản trị crawl/OCR. Worker crawl/PDF được quản lý riêng tại `worker/`.

## Cấu trúc thư mục `backend/app/`

Mã nguồn backend được tổ chức theo mô hình **nền tảng + miền nghiệp vụ**, giữ nguyên hai entrypoint gốc `backend/app/main.py` (`backend.app.main:app`) và `backend/app/cli.py` (`python -m backend.app.cli`) để tương thích hoàn toàn với `Dockerfile`, `deploy/compose.app.yml`, `deploy/vps/*` và các lệnh vận hành hiện có:

```text
backend/app/
├── __init__.py
├── main.py                      # FastAPI entrypoint, middleware bảo vệ/rate-limit, health, exam/attempt/account routes
├── cli.py                       # CLI nội bộ (init-db, migrate, worker, hash, publish, publish-dir, withdraw-*, expire, cleanup-guests)
├── core/                        # Nền tảng dùng chung
│   ├── assets.py                # Làm sạch SVG, kiểm tra ảnh raster và lưu tài nguyên theo SHA-256
│   ├── auth.py                  # Google OIDC, phiên cookie HttpOnly, kiểm tra quyền user/admin
│   ├── navigation.py            # Kiểm tra đường dẫn return_to an toàn sau đăng nhập
│   ├── operations.py            # RequestLimiter giới hạn tần suất trong process
│   └── subjects.py              # Danh mục môn học, chuẩn hóa mã môn và nhóm mặc định
├── db/                          # Cơ sở dữ liệu, nâng schema và bảo trì
│   ├── database.py              # SQLAlchemy Base, toàn bộ ORM model và engine/session factory (Neon PostgreSQL/MySQL)
│   ├── migrations.py            # Migration cộng thêm bảo toàn dữ liệu hiện có
│   ├── retention.py             # Dọn lượt làm khách quá 7 ngày (dry-run / --apply)
│   └── postgres_transfer.py     # CLI chuyển snapshot kiểm chứng từ SQLite VPS sang Neon PostgreSQL (`python -m backend.app.db.postgres_transfer`)
├── exams/                       # Miền đề thi, nhập xuất bản và làm bài
│   ├── catalog.py               # Lọc đề đang niêm yết và gỡ đề khỏi thư viện (`withdrawn_exams`)
│   ├── discovery.py             # API đề phổ biến, đề vừa xem và lượt đang làm
│   ├── importer.py              # Tính content hash SHA-256, kiểm tra schema/quyền nguồn và xuất bản phiên bản đề
│   ├── quick_practice.py        # Cấu hình luyện tập nhanh theo thời lượng và xáo trộn câu hỏi/đáp án
│   └── service.py               # Dựng payload công khai không lộ đáp án, chấm điểm giao dịch và chốt hết hạn
├── learner/                     # Miền trải nghiệm và dữ liệu người học
│   ├── feedback.py              # Đánh giá và phản hồi sau nộp bài, cooldown và màn quản trị phản hồi
│   ├── statistics.py            # Tổng hợp lịch sử và thống kê theo môn/giai đoạn
│   └── study_rhythm.py          # Heartbeat thời gian học chủ động và chuỗi ngày học
└── admin/                       # Miền quản trị hệ thống
    ├── analyze_tasks.py         # Kho file lưu bền cho phiên phân tích URL/upload theo chunk
    ├── crawl.py                 # Giao diện `/admin/crawl` và các API crawl/upload/xuất bản đề
    ├── management.py            # API quản trị tài khoản, lượt làm bất biến và nhật ký audit
    ├── ocr.py                   # API quản lý tác vụ OCR, duyệt từng trang và xuất bản
    └── templates/
        └── admin_crawl.html     # Mẫu HTML cho không gian `/admin/crawl`
```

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

Tạo Project Neon PostgreSQL (hoặc database PostgreSQL/MySQL local) trước rồi trỏ `DATABASE_URL` theo `docs/engineering/neon-postgres.md`. `init-db` chỉ tạo bảng còn thiếu, không phải migration nâng cấp schema. `.env.example` là mẫu; ứng dụng đọc biến môi trường, không tự nạp file `.env`. Không đưa thông tin kết nối thật vào Git.

Terminal thứ hai cùng môi trường: `uv run --locked python -m backend.app.cli worker`. Worker chấm các lượt hết hạn mỗi 5 giây cả khi tab đóng. Cần giám sát/restart process khi triển khai sau này; không có worker thì API chỉ chốt hết hạn khi có request tiếp theo.

Từ `frontend/`, chạy `npm run dev` để dùng FastAPI mặc định tại `http://127.0.0.1:8000`. Có thể đổi địa chỉ bằng `TESTTAP_API_URL`. Chỉ dùng API mẫu khi đặt `$env:TESTTAP_API_MODE='mock'`; không tự fallback mock khi backend lỗi. Preview cổng 4173 cần đổi `APP_ORIGIN` tương ứng. Cookie mặc định Secure/HttpOnly/SameSite=Strict, chỉ tắt Secure cho HTTP loopback. Không bật CORS; dùng cùng origin qua proxy.

## Kiểm tra vận hành

Quyền crawl dùng phiên Google và allowlist Gmail `ADMIN_GOOGLE_EMAILS` phía server. `/api/auth/me` trả thêm `role: admin|user`; trang HTML và từng API crawl đều kiểm tra quyền. Đã bỏ xác thực khóa `ADMIN_CRAWL_TOKEN`; request ghi qua cookie bắt buộc Origin khớp. Không cần migration. Xem [cách cấu hình và sử dụng](../docs/data/admin-crawl.md). Dev proxy hỗ trợ `/admin` cùng origin frontend; chính sách chặn admin public của Caddy/Vercel vẫn giữ nguyên.

Kiểm tra API: `/api/health/live` chỉ xác nhận process; `/api/health/ready` chạy `SELECT 1` cùng kiểm tra toàn bộ bảng/cột trong metadata và trả 503 khi không sẵn sàng. Hai endpoint không chứng minh worker đang chạy. API có rate limit theo peer socket cho tạo lượt/OAuth/admin trong một process; không áp gate này lên lưu/nộp bài. Chạy với `--no-access-log` để tránh log query callback Google; log ứng dụng chỉ ghi route template, method/status. Giới hạn và runbook tại [api-operations.md](../docs/engineering/api-operations.md).

## Đề đã duyệt

Database mới trống; không tự xuất bản fixture. Dùng package theo `contracts/schemas/exam-import.schema.json` và toàn bộ câu `single_choice`. Công cụ nội bộ chỉ dành cho người có quyền truy cập database, không có endpoint duyệt công khai.

```powershell
uv run --locked python -m backend.app.cli hash path/to/package.json
uv run --locked python -m backend.app.cli publish path/to/package.json
uv run --locked python -m backend.app.cli publish-dir contracts/exams
```

Người duyệt xác minh nguồn, đáp án, lời giải rồi ghi reviewer, trạng thái approved và hash vào `review.reviewed_content_sha256`. Hash SHA-256 tính trên toàn package trừ `review`, JSON UTF-8, sort_keys, ensure_ascii=False, separators `(',', ':')`. Sửa nội dung làm mất hiệu lực hash. CLI không tự duyệt. Hash ghi nhận bản nội dung, không thay thế chữ ký hay kiểm tra quyền người duyệt.

Chỉ hỗ trợ `single-choice-equal-10-v1`: mỗi câu trọng số bằng nhau, điểm = 10 × đúng / tổng, làm tròn hai chữ số. Không tuyên bố đây là thang điểm cho mọi đề THPT. Nguồn chưa duyệt, thiếu đáp án, ID trùng, tham chiếu sai, lời giải draft, policy/dạng câu chưa hỗ trợ đều bị chặn. Không sửa phiên bản đã xuất bản; tăng version để nhập bản mới. Lượt cũ giữ version cũ. Mẫu JSON sẵn có vẫn chưa đủ điều kiện xuất bản.

## Contract

Giữ endpoint/payload frontend hiện tại:

| Endpoint | Hành vi |
| --- | --- |
| GET `/api/exams?subject=english` | Bản mới nhất mỗi đề, lọc môn/định dạng/chủ đề tùy chọn |
| GET `/api/exams/{id}` | Thông tin đề và tùy chọn luyện tập nhanh |
| POST `/api/attempts` | `{examId, mode, durationMinutes, shuffleQuestions, shuffleOptions}`, tạo lượt và cookie khách |
| GET `/api/attempts/{id}` | Đề công khai, lựa chọn đã lưu, thời hạn UTC và serverNow |
| PUT `/api/attempts/{id}/answers` | `{questionId, optionId}`, lưu trước hạn |
| POST `/api/attempts/{id}/submit` | Chấm trong giao dịch; nộp lặp trả kết quả cũ |
| GET `/api/attempts/{id}/result` | Chỉ mở đáp án/lời giải sau nộp/hết hạn |

Kết quả thêm `score`; thông tin đề thêm `subject`, `version`. API lỗi trả `{message}`, 400 lựa chọn sai, 404 tài nguyên không tồn tại/không thuộc phiên, 409 đã kết thúc/chưa nộp, 422 body sai, 403 origin sai. Phiên khách dùng token ngẫu nhiên 256 bit trong cookie phiên; DB chỉ lưu hash token. Mất cookie sẽ mất quyền xem lượt; chưa cam kết lịch sử lâu dài.

## Dọn lượt khách sau 7 ngày

CLI `python -m backend.app.cli cleanup-guests` từ root mặc định dry-run, xử lý theo lô; chỉ có `--apply` mới xóa. Chỉ xét lượt khách đã chấm và kết thúc đủ 7 ngày, giữ bài tài khoản/đang làm hoặc mốc lỗi. Chưa tự cài lịch chạy và chưa áp dụng lên dữ liệu người dùng. Xem [quy trình và kiểm thử retention](../docs/engineering/guest-retention.md). Chạy worker `expire` để đóng bài hết hạn trước khi rà retention nếu cần.

## Kiểm thử backend

```powershell
# Từ root repository (yêu cầu TEST_DATABASE_URL trỏ tới DB PostgreSQL hoặc MySQL QA riêng):
$env:PYTHONPATH='backend;.'
$env:TEST_DATABASE_URL='postgresql+psycopg://testtap:test-password@127.0.0.1:5432/testtap_test'
uv run --locked python -m unittest discover -s backend/tests -v

# Hoặc với database MySQL QA riêng:
$env:TEST_DATABASE_URL='mysql+pymysql://testtap:test-password@127.0.0.1:3306/testtap_test'
uv run --locked python -m unittest discover -s backend/tests -v
```

Toàn bộ bộ kiểm thử backend (kể cả đồng thời `SELECT FOR UPDATE`, migration cộng thêm và chuyển dữ liệu `postgres_transfer`) chạy trên PostgreSQL 17 hoặc MySQL 8.0 thật. CI chạy cả hai job `Backend checks (PostgreSQL)` và `MySQL integration and acceptance`; kết quả local không phải CI remote.

## Nhịp học

API cá nhân, telemetry chủ động và migration bảo toàn dữ liệu: [contract/vận hành Nhịp học](../docs/engineering/study-rhythm.md). Khi nâng cấp schema hiện có, dừng API/worker và dùng `migrate`; không dùng riêng `init-db`. Không backfill thời gian chủ động từ `elapsedSeconds`.

## Khám phá đề

API phổ biến công khai, đề vừa xem theo tài khoản và bài đang làm đã có contract khớp React. Cần chạy `migrate` khi nâng schema: thêm `recent_exam_views`, `archived_exam_starts` và index lượt làm; không tự áp production trong PR. Cleanup khách mới giữ bucket đếm trước khi xóa, trong cùng transaction. Chi tiết quyền, ngày/tuần UTC+7, migration và giới hạn: [thiết kế backend khám phá đề](../docs/engineering/exam-discovery-backend.md).
