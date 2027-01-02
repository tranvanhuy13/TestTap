# SQLite tạm thời và chuyển dữ liệu MySQL local (Lịch sử — đã thay bằng Neon PostgreSQL)

> **Cập nhật 02/01/2027:** Giai đoạn SQLite tạm thời đã kết thúc và được thay thế bằng **Neon PostgreSQL**. Mọi cấu hình runtime, triển khai VPS và quy trình chuyển dữ liệu từ snapshot SQLite VPS sang Neon nằm tại [runbook Neon PostgreSQL](neon-postgres.md). Tài liệu này chỉ được giữ làm lịch sử đối chiếu các lần nâng schema ngày 26–27/12/2026.

Ngày 26/12/2026, chủ dự án yêu cầu dùng SQLite tạm thời và chuyển dữ liệu MySQL local. Chỉ dẫn này thay quyết định MySQL-only và giai đoạn chưa DB trước đó. Không tạo Aiven, MySQL production hoặc dịch vụ trả phí.

## Runtime

- Local: `DATABASE_URL=sqlite:///D:/python/TestTap/artifacts/sqlite-migration/testtap.sqlite`.
- VPS: `DATABASE_URL=sqlite:////var/lib/testtap/testtap.sqlite`, nằm trên volume `testtap-vps-web_testtap_data` hiện có, user ứng dụng UID/GID 10001.
- MySQL/PyMySQL vẫn được hỗ trợ để quay lại sau. Không tự fallback sang file SQLite nếu DATABASE_URL sai hoặc thiếu.
- SQLite bật khóa ngoại, timeout khóa 30 giây và `BEGIN IMMEDIATE` trước đọc trong mọi transaction. Cách này tuần tự hóa giao dịch để thay SELECT FOR UPDATE; phù hợp giai đoạn tải thấp, chưa nghiệm thu tải lớn. Không đặt file trên NFS hoặc nhân bản VPS độc lập cùng dữ liệu.
- Readiness kiểm tra toàn bộ cột của schema; DB rỗng/chưa migrate trả 503. Live chỉ phản ánh process.

## Chuyển dữ liệu

Dừng API/worker ghi MySQL trước lượt chuyển cuối để không có dữ liệu phát sinh sau snapshot. Công cụ chỉ đọc MySQL bằng InnoDB REPEATABLE READ / CONSISTENT SNAPSHOT / READ ONLY, không tạo/sửa bảng hoặc xóa nguồn. File đích phải chưa tồn tại.

```powershell
# MYSQL_SOURCE_URL được nạp riêng từ cấu hình local; không gõ credentials vào lịch sử lệnh.
uv run --locked python -m backend.app.db.sqlite_transfer artifacts/sqlite-migration/testtap.sqlite
```

Công cụ tạo file staging quyền riêng, migrate schema mới, sao chép theo thứ tự khóa ngoại, giữ ID/JSON/đáp án/kết quả, so sánh số dòng và SHA256 tổng hợp các dòng chuẩn hóa, độc lập collation, chạy foreign_key_check và integrity_check rồi publish file độc quyền. Bảng/cột nguồn chưa được mapping sẽ chặn; không bỏ dữ liệu âm thầm. Không ghi đè file đích khi chạy lại. Báo cáo chỉ chứa tên bảng, số dòng và hash; lỗi không in URL hoặc dữ liệu cá nhân.

Snapshot local đầu tiên đã xác minh đủ 9 bảng: 4 exam_versions, 12 attempts, 1 users, 1 auth_sessions, 1 oauth_transactions, 2 ocr_jobs; 3 bảng study còn trống. File DB và báo cáo riêng trong `artifacts/sqlite-migration/`, không đưa vào Git/PR Artifact. Đây là snapshot; chưa có đồng bộ liên tục nếu local tiếp tục ghi MySQL.

OCR lưu metadata trong DB nhưng file PDF/ảnh nằm ngoài DB; copy DB không chuyển các file nguồn đó. Không coi tác vụ OCR lịch sử là có thể chạy lại trên VPS nếu chưa chuyển file có quyền tương ứng. Không bật worker trong lượt chuyển này.

## Chuẩn bị và kích hoạt VPS

1. Giữ Caddy, gateway token, domain, volume và API cũ; xác minh active-api.json/current. Không build ứng dụng trên VPS.
2. SCP file đã kiểm chứng vào thư mục shared riêng, mode 700/600; đối chiếu SHA256 trước và sau upload. Seed file SQLite vào volume bằng thao tác không ghi đè, chown 10001:10001, mode 600. Giữ bản snapshot riêng để phục hồi, không dùng bản snapshot này để ghi đè runtime sau khi có lượt làm mới.
3. Đã chuẩn bị app.sqlite.env.next (mode 600) chưa kích hoạt. Trước deploy, backup app.env bằng file quyền 600, chỉ thay DATABASE_URL bằng đường dẫn SQLite cố định. API cũ giữ env trong container nên vẫn chạy giai đoạn không DB cho tới lượt chuyển traffic.
4. PR được reviewer merge vào develop; sau push CI xanh, runner build/push GHCR rồi VPS pull digest. Candidate dùng volume hiện có; kiểm tra live và ready trước switch. Sau switch, HTTPS live/ready/exams phải 200; admin và thiếu gateway token vẫn 404. State ghi database_ready để rollback/probe đúng giai đoạn của từng container.
5. Không tự migrate khi hai API đang phục vụ. Với schema mới phải dừng ghi, backup bằng SQLite backup API rồi migrate ngoài luồng; chỉ triển khai App khi schema tương thích. Rollback App không rollback dữ liệu phát sinh.

Ngày 26/12/2026, theo yêu cầu kích hoạt SQLite mới của chủ dự án: đã đối chiếu SHA256 runtime với snapshot staged và kiểm tra integrity/khóa ngoại đủ 9 bảng. Tạo backup bằng SQLite backup API tại `/var/lib/testtap/before-activation-20261226.sqlite`, mode 600, và backup `/home/deploy/testtap/shared/app.env.before-sqlite-20261226`, mode 600. Chỉ thay DATABASE_URL sang đường dẫn cố định; không migrate hoặc ghi đè DB.

Đã chuyển traffic bằng blue-green sang image GitHub của develop `92da096c903be7e52b71bf1273fbf2ff61a61229`, digest `sha256:35e1ee2c38573780c1b60df7dd77a1ba5dba8e69efda9c27107c376ed2848519`, với bản vá User-Agent smoke test tại [runbook VPS](../../deploy/vps/README.md#smoke-test-qua-cloudflare). State `database_ready: true`, current đúng release, journal hết; chỉ API mới healthy và Caddy còn chạy. Sáu probe gateway đạt trước/sau drain; qua Vercel live/ready/exams đều 200, trả 4 đề công khai. Không bật worker; chưa nghiệm thu nộp bài hoặc OAuth production trong lượt này. Workflow deploy lỗi trước đó vẫn giữ lịch sử failed; cần review/merge PR User-Agent để CD tự động sau dùng bản sửa.

PR và CI không thay nghiệm thu production. Chỉ ghi đã chuyển traffic sau khi đọc trạng thái thực tế, HTTPS health, danh sách đề và luồng khách. Google OAuth thật vẫn cần client/callback production riêng.

## Backup và quay lại MySQL

Khi SQLite đang chạy, dùng `sqlite3.Connection.backup()` vào file riêng trong thư mục mode 700; không copy nóng riêng file chính nếu có WAL. Kiểm tra integrity và thử restore vào đường dẫn QA riêng. Chưa cài lịch backup tự động trong task này.

Giữ MySQL local nguyên trạng để đối chiếu. Sau khi SQLite nhận lượt làm mới, không đổi URL về MySQL cũ trực tiếp vì sẽ mất dữ liệu mới; cần dừng ghi, xuất/đối chiếu và chuyển ngược có kiểm chứng. Chưa triển khai công cụ chuyển ngược.

Tham khảo hành vi transaction/foreign key: [SQLAlchemy SQLite 2.0](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html).


## Nâng schema và gỡ đề mẫu sau #43

Merge thêm bảng không tự nâng schema runtime. Nếu live healthy nhưng candidate ready 503, kiểm tra kết nối và bảng/cột với metadata image mới; không bỏ readiness hoặc chuyển traffic để thử. Lấy `shared/deploy.lock` bằng flock, xác minh active/current và không pending journal. Dùng SQLite backup API tạo file mới quyền 600, thử migration trên bản sao QA từ image GitHub đã kiểm thử trước.

Trước migrate runtime phải dừng mọi writer (API/candidate/worker/cleanup nếu có), backup mới sau khi dừng ghi. Chạy `python -m backend.app.cli migrate` từ image mới trong container one-shot mount volume hiện có, DATABASE_URL đúng file; không dùng init-db thay migration index. Đối chiếu schema/index, integrity, khóa ngoại và checksum nội dung từng bảng cũ; không in credentials hoặc dữ liệu. Khởi động lại API cũ nếu schema tương thích, rồi rerun deploy. Nếu lỗi, kiểm schema trước khởi động lại; không tự restore đè runtime có dữ liệu mới.

Theo ảnh chủ dự án, đề cần gỡ là `original-demo-001`, tiêu đề “Original English contract fixture — not an official exam”. Thêm bảng `withdrawn_exams` qua migration cộng thêm, rồi operator chạy `python -m backend.app.cli withdraw-exam original-demo-001` trong container image mới. Lệnh yêu cầu ID chính xác, kiểm đề tồn tại, chạy lặp không tăng trùng; không tự chọn theo title hoặc xóa bảng dữ liệu. Không tự gỡ fixture trong mọi database QA khi migrate.

Marker áp dụng toàn bộ phiên bản và các lần reimport tương lai: loại khỏi catalog, chi tiết đề công khai, đề vừa xem và bảng phổ biến; chặn bắt đầu lượt mới. Các lượt đang làm/kết quả/lịch sử và nội dung phiên bản cũ giữ nguyên, tiếp tục kiểm quyền như trước. Không gỡ đề QA khác hoặc đề thi thật ngoài yêu cầu. App cũ bỏ qua bảng marker; chỉ coi việc gỡ đã hiển thị production sau deploy mã mới và kiểm endpoint/browser thực tế.

Bảng mới phải được chuẩn bị trước deploy có metadata mới, trong cửa sổ bảo trì có backup; chưa có migration tự động trong blue-green. Rollback về app cũ có thể hiển thị lại đề đã gỡ, vì vậy cần kiểm publication trước rollback. Không xóa lịch sử để xử lý publication.

## Nâng schema sau #52 và #53 (27/12/2026)

Khi kiểm tra trực tiếp trên VPS ngày 27/12/2026 trước khi deploy lại:

- Hai bảng `user_controls` và `admin_audit` của PR #52 (`ba7c85f`) **đã tồn tại** trên SQLite production (đã có backup `before-admin-schema-20261227T053309Z.sqlite`); kiểm tra schema đối chiếu với image `ba7c85f` đạt.
- `origin/develop` lúc đó đã tiến tới PR #53 (`c7d30d5`, `feature/quick-practice`), bổ sung cột `attempts.configuration`; đối chiếu schema production với image `c7d30d5` lỗi `no such column: attempts.configuration`.

Quy trình đã thực hiện trên VPS `161.248.147.14`:

1. Thử migration trên bản sao QA tạo bằng SQLite backup API từ image `ghcr.io/tranvanhuy13/testtap-api@sha256:5bc0efbb8cde1b265666d6cfed54e42142c28918ace99ae0f1719a5e725c71d9` (`c7d30d5`): chạy `python -m backend.app.cli migrate` lặp 2 lần đều đạt, kiểm tra readiness toàn bộ bảng/cột đạt, `PRAGMA integrity_check = ok`, `foreign_key_check = []`, SHA256 toàn bộ 14 bảng khớp (bỏ qua cột mới `attempts.configuration` đều `NULL` ở dữ liệu cũ), sau đó xóa file QA tạm.
2. Giữ `shared/deploy.lock`, xác nhận không có `pending-api.json`, dừng hai tiến trình ghi (`testtap-crawl-worker` và API cũ `testtap-api-94a7686e3872-587d428a`).
3. Tạo backup offline bằng SQLite backup API tại `/var/lib/testtap/before-quick-practice-20261227T074456Z.sqlite` (mode 600).
4. Chạy `python -m backend.app.cli migrate` từ image `c7d30d5`; đối chiếu lại 14 bảng, `integrity = ok`, `fk = []` và SHA256 nội dung khớp với backup offline.
5. Khởi động lại API cũ và crawl worker, rồi chạy `blue_green.py` với image `c7d30d5f99420761470f098e376485e72f446759` digest `sha256:5bc0efbb8cde1b265666d6cfed54e42142c28918ace99ae0f1719a5e725c71d9`. Tất cả 8 probe gateway đạt trước và sau drain 35s (`live` 404/200, `ready` 200, `exams` 200, `admin/crawl` 404/401, `admin/crawl/sources` 401, `admin/jobs` 404); API active hiện là `testtap-api-c7d30d5f9942-98e1d9ea` (`database_ready: true`, healthy), container cũ đã dừng/xóa.

PR này bổ sung test hồi quy `test_upgrade_adds_admin_tables_and_attempt_configuration_safely` trong `backend/tests/test_sqlite.py` để xác minh nâng schema cộng thêm và tính lặp lại từ schema cũ thiếu `user_controls`, `admin_audit` và `attempts.configuration`.

## Công cụ vận hành và hướng dài hạn

- **Log chẩn đoán readiness an toàn:** `/api/health/ready` ghi log JSON gồm `event: readiness_unavailable`, tên bảng đang kiểm tra (`table`) và loại lỗi (`errorType`), không in `DATABASE_URL`, credentials hay dữ liệu người dùng.
- **Script nâng schema offline cho operator:** `deploy/vps/offline_migrate.py` chuẩn hóa toàn bộ quy trình trên VPS (giữ `shared/deploy.lock`, kiểm tra không có `pending-api.json`, thử migrate lặp 2 lần trên bản sao QA và dọn file QA, dừng `testtap-crawl-worker` + API cũ, tạo backup offline mode `600`, chạy `cli migrate`, xác minh readiness/integrity/FK và khởi động lại dịch vụ). Hỗ trợ `--dry-run` để chỉ kiểm thử trên bản sao QA:
  ```bash
  python3 deploy/vps/offline_migrate.py ghcr.io/tranvanhuy13/testtap-api@sha256:<digest> --label <ten-ngan> --dry-run
  python3 deploy/vps/offline_migrate.py ghcr.io/tranvanhuy13/testtap-api@sha256:<digest> --label <ten-ngan>
  ```
- **Tích hợp nâng schema cộng thêm trong `blue_green.py` (02/01/2027):** Khi `DATABASE_URL` ở chế độ SQLite, ngay sau khi pull và xác minh digest/revision/kiến trúc image, `blue_green.py` kiểm tra schema runtime bằng `verify_db` ở chế độ read-only (`file:...?mode=ro`, tránh `BEGIN IMMEDIATE` trên volume `:readonly`). Nếu schema đã khớp toàn bộ bảng/cột của image mới thì bỏ qua migration (không dừng API cũ). Nếu thiếu bảng/cột mới (ví dụ `question_reports`, `study_sessions` sau các PR #93–#97), `blue_green.py` tái sử dụng quy trình an toàn của `offline_migrate.py` dưới `shared/deploy.lock`: thử `migrate` lặp 2 lần + `verify_db` trên bản sao QA và luôn dọn bản sao QA; chỉ khi QA đạt mới dừng tạm `testtap-crawl-worker` + API cũ, tạo backup `before-cd-<sha12>-<ts>.sqlite` (mode `600`), chạy `migrate` và `verify_db`, rồi luôn khởi động lại API cũ (và worker nếu trước đó đang chạy) trong khối `finally` trước khi khởi chạy candidate và chuyển Caddy.
- **Hướng dài hạn:** Khi chuyển sang MySQL production, nên thay `ALTER TABLE` thủ công trong `backend/app/db/migrations.py` bằng migration có versioning (ví dụ Alembic) để tránh bỏ sót cột/index mới ở các bảng đã tồn tại.
