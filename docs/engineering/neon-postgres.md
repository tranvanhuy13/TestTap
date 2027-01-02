# Neon PostgreSQL và chuyển dữ liệu từ SQLite VPS

Ngày 02/01/2027, chủ dự án quyết định thay toàn bộ phần SQLite ứng dụng (runtime, triển khai VPS, CI và tài liệu) sang **Neon PostgreSQL** và chuyển dữ liệu hiện có trên VPS `161.248.147.14` sang Neon. Driver MySQL/PyMySQL vẫn được giữ; `worker/crawl_store.py` giữ nguyên làm kho staging cục bộ cho CLI crawler (không phải cơ sở dữ liệu ứng dụng).

## 1. Cấu hình Runtime & Driver

- **Driver:** `psycopg[binary]>=3.2,<4` qua SQLAlchemy `postgresql+psycopg://`.
- **Chuẩn hóa URL:** `backend/app/db/database.py` chấp nhận chuỗi `postgresql://`, `postgres://` (chuỗi sao chép trực tiếp từ Neon Console) và `postgresql+psycopg://`, tự chuẩn hóa sang `postgresql+psycopg://`. Không hỗ trợ `sqlite://` cho runtime ứng dụng và không tự fallback khi thiếu `DATABASE_URL`.
- **Neon Pooled vs Direct URL:**
  - `DATABASE_URL` (runtime API): dùng **Pooled URL** của Neon (hostname có `-pooler.`, ví dụ `postgresql://user:pass@ep-xxx-pooler.ap-southeast-1.aws.neon.tech/testtap?sslmode=require`). Khi phát hiện `-pooler.`, engine tự đặt `prepare_threshold=None` để tương thích hoàn toàn với PgBouncer transaction pooling và bật `pool_pre_ping=True`, `pool_recycle=300`, `connect_timeout=15` để xử lý auto-suspend (scale-to-zero) của Neon.
  - `DIRECT_DATABASE_URL` (tùy chọn, khuyến nghị): dùng **Direct URL** (không có `-pooler.`) cho `deploy/vps/postgres_migrate.py` và thao tác chuyển dữ liệu lần đầu (`backend.app.db.postgres_transfer`). Nếu không khai báo, script dùng `DATABASE_URL`.
- **Yêu cầu TLS trên VPS:** `deploy/vps/blue_green.py` và `deploy/vps/postgres_migrate.py` chỉ chấp nhận `DATABASE_URL` trống (chế độ không DB) hoặc URL PostgreSQL bắt buộc TLS (`sslmode=require`, `verify-ca` hoặc `verify-full`). Mọi URL SQLite, MySQL hoặc PostgreSQL không có TLS đều bị chặn trước khi pull image.

## 2. Chuyển dữ liệu từ SQLite VPS sang Neon PostgreSQL

Công cụ `backend.app.db.postgres_transfer` mở file SQLite nguồn ở chế độ **chỉ đọc tuyệt đối** (`mode=ro`, `PRAGMA query_only=ON`), kiểm tra `PRAGMA integrity_check = ok` và `PRAGMA foreign_key_check = []`, từ chối bảng/cột nguồn chưa mapping và từ chối ghi vào DB PostgreSQL đích đã có dữ liệu. Toàn bộ 19 bảng (bao gồm `exam_assets` nhị phân `BYTEA`, JSON đề thi/đáp án/kết quả, phiên người dùng, lượt làm, `study_sessions`, `exam_feedback`, `question_reports`) được sao chép theo thứ tự khóa ngoại trong **một transaction duy nhất** và đối chiếu số dòng + SHA-256 chuẩn hóa từng bảng trước khi commit.

```bash
# Chạy với file snapshot SQLite offline (đã dừng API/worker ghi) và Direct URL của Neon:
# Không truyền URL chứa mật khẩu qua tham số dòng lệnh; nạp qua biến môi trường.
export POSTGRES_TARGET_URL='postgresql://...@ep-xxx.ap-southeast-1.aws.neon.tech/testtap?sslmode=require'
python -m backend.app.db.postgres_transfer /var/lib/testtap/before-neon-cutover.sqlite
```

- Lỗi nếu có không in URL, thông tin xác thực hoặc dữ liệu cá nhân (`Transfer failed (<ExcType>); target rolled back, source unchanged. Details hidden.`).
- Báo cáo JSON đầu ra chỉ ghi tên bảng, số dòng và mã băm SHA-256 xác minh.

## 3. Quy trình Cutover VPS (`161.248.147.14`) sang Neon PostgreSQL

Thực hiện sau khi PR này được merge vào `develop`, image GHCR mới đã build xong (có `psycopg`) và chủ dự án đã tạo Project Neon:

1. **Chuẩn bị trước trên Neon Console:**
   - Tạo Project Neon Postgres 17 tại region Singapore (`aws-ap-southeast-1`), database `testtap` (trống).
   - Lấy **Pooled URL** (`DATABASE_URL`) và **Direct URL** (`DIRECT_DATABASE_URL`), đều có `sslmode=require`.
2. **Dừng tạm writer & tạo snapshot SQLite offline trên VPS (bảo toàn 100% dữ liệu):**
   - Giữ lock `/home/deploy/testtap/shared/deploy.lock`, xác nhận không còn `pending-api.json`.
   - Dừng `testtap-crawl-worker` (nếu đang chạy) và container API đang active (`jq -r .container /home/deploy/testtap/shared/active-api.json`).
   - Tạo bản backup SQLite offline bằng SQLite backup API tại `/var/lib/testtap/before-neon-cutover-<YYYYMMDDTHHMMSSZ>.sqlite` (mode `600`). Giữ nguyên file này để phục hồi nếu cần.
3. **Chuyển dữ liệu sang Neon bằng image GHCR mới:**
   - Nạp `POSTGRES_TARGET_URL=<DIRECT_DATABASE_URL>` vào file env tạm quyền `600` (xóa sau khi xong).
   - Chạy container one-shot từ image GHCR đã pin digest mount volume `testtap-vps-web_testtap_data` (read-only):
     ```bash
     docker run --rm --env-file /home/deploy/testtap/shared/neon-transfer.env \
       --mount type=volume,src=testtap-vps-web_testtap_data,dst=/var/lib/testtap,readonly \
       ghcr.io/tranvanhuy13/testtap-api@sha256:<DIGEST> \
       python -m backend.app.db.postgres_transfer /var/lib/testtap/before-neon-cutover-<TS>.sqlite
     ```
   - Xác minh đầu ra `"verified": true` với đủ 19 bảng khớp số dòng và SHA-256.
4. **Cập nhật `/home/deploy/testtap/shared/app.env` và chuyển traffic bằng blue-green:**
   - Backup `shared/app.env` sang `shared/app.env.before-neon-<TS>` (mode `600`).
   - Cập nhật `DATABASE_URL=<NEON_POOLED_URL>` và `DIRECT_DATABASE_URL=<NEON_DIRECT_URL>` trong `shared/app.env` (giữ nguyên `APP_ORIGIN=https://testtap.io.vn`, `COOKIE_SECURE=true`, OAuth/admin env).
   - Khởi động lại container API cũ (nếu muốn giữ phục vụ trong lúc pull) hoặc chạy deploy workflow `Deploy VPS API` trên `develop` để `blue_green.py` xác minh schema Neon, khởi chạy candidate mới, kiểm tra `/api/health/live` + `/api/health/ready` 200, reload Caddy (`Caddyfile.db.web` + `gateway.db.caddy`), chạy 8 probe gateway trước/sau drain 35 giây rồi dừng container cũ.
5. **Nghiệm thu sau cutover:**
   - Kiểm tra qua Vercel (`https://testtap.io.vn`): `/api/health/live` 200, `/api/health/ready` 200, `/api/exams` 200, luồng khách chọn đề → làm bài → nộp bài → xem kết quả, kiểm tra dữ liệu lịch sử/đề thi khớp với snapshot cũ.
   - Xóa file tạm `shared/neon-transfer.env`; giữ nguyên bản backup SQLite offline trên volume.

## 4. Nâng schema và kiểm thử định kỳ

- **Tự động trong `blue_green.py`:** Trước khi khởi chạy candidate mới, `blue_green.py` chạy `verify_postgres_schema` (read-only). Nếu schema Neon đã tương thích thì bỏ qua migration; nếu thiếu bảng/cột cộng thêm thì chạy `apply_postgres_migration` trực tuyến (không cần dừng API cũ) rồi xác minh lại trước khi chuyển traffic.
- **Chạy tay cho operator:**
  ```bash
  python3 deploy/vps/postgres_migrate.py ghcr.io/tranvanhuy13/testtap-api@sha256:<digest> --dry-run
  python3 deploy/vps/postgres_migrate.py ghcr.io/tranvanhuy13/testtap-api@sha256:<digest>
  ```
- **Sao lưu & phục hồi:** Tận dụng Neon Point-in-Time Restore / Branching trước các thay đổi schema lớn; luôn kiểm tra khả năng tương thích ngược giữa bản API cũ và schema mới khi rollback.
- **Kiểm thử local & CI:** Đặt `TEST_DATABASE_URL` trỏ tới database PostgreSQL QA riêng (ví dụ nhánh `dev` của Neon hoặc Postgres 17 local/CI):
  ```powershell
  $env:PYTHONPATH='backend;.'
  $env:TEST_DATABASE_URL='postgresql+psycopg://testtap:test-password@127.0.0.1:5432/testtap_test'
  uv run --locked python -m unittest discover -s backend/tests -v
  ```
