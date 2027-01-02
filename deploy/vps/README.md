# Neon PostgreSQL — cập nhật 02/01/2027

Chủ dự án đã chuyển cơ sở dữ liệu ứng dụng từ SQLite tạm thời sang **Neon PostgreSQL**. Xem [runbook Neon PostgreSQL và quy trình cutover VPS](../../docs/engineering/neon-postgres.md). Pipeline `blue_green.py` chỉ chấp nhận `DATABASE_URL` trống (chế độ không DB) hoặc URL PostgreSQL bắt buộc TLS (`sslmode=require|verify-ca|verify-full`, hỗ trợ thêm `DIRECT_DATABASE_URL` cho migration). Trước khi chạy candidate, `blue_green.py` xác minh schema read-only (`verify_postgres_schema`): nếu schema đã tương thích thì bỏ qua migration; nếu thiếu bảng/cột cộng thêm thì chạy `apply_postgres_migration` trực tuyến (không dừng API cũ) rồi xác minh lại trước khi khởi chạy candidate và chuyển traffic qua `Caddyfile.db.web` + `gateway.db.caddy`. Candidate vẫn phải `/api/health/ready` 200 trước switch; probe và rollback theo `database_ready` trong state. Các mục no-database bên dưới giữ làm lịch sử. Chưa tuyên bố rollout production từ mã PR.

# GitHub build → GHCR → VPS pull → chuyển traffic

Thiết kế ngày 25/12/2026 thay phương án build trên VPS trước đây. Frontend giữ trên Vercel (`testtap.io.vn`); backend tại `api.testtap.io.vn` trên VPS `161.248.147.14`. **Chưa triển khai DB, migration hoặc worker**; dự kiến Aiven MySQL sau, không tự tạo dịch vụ. OCI giữ nguyên.

```mermaid
flowchart LR
    Merge[PR merge vào develop] --> CI[Push CI thành công]
    CI --> Build[GitHub runner build linux/amd64]
    Build --> GHCR[Push GHCR tag sha-COMMIT]
    GHCR --> Digest[Resolve image digest]
    Digest --> SSH[SSH trigger SHA + digest]
    SSH --> Pull[VPS docker pull bằng digest]
    Pull --> Candidate[Chạy candidate song song bản cũ]
    Candidate --> Health[Kiểm tra health và revision]
    Health --> Switch[Caddy graceful reload sang candidate]
    Switch --> Probe[HTTPS probe và drain 35 giây]
    Probe -->|đạt| Cleanup[Dừng và xóa container cũ]
    Probe -->|lỗi| Rollback[Khôi phục route cũ trước khi dọn candidate]
```

## GitHub Actions

`Deploy VPS API` chạy sau `CI` thành công cho **push** ở HEAD `develop`; PR/fork/nhánh khác hoặc workflow cũ không được deploy. Manual dispatch cũng chỉ nhận develop và push CI success. Workflow chỉ có trên default branch sau merge; không tự merge để kích hoạt.

Runner checkout đúng SHA đã kiểm tra, build `Dockerfile --target runtime --platform linux/amd64`, thêm OCI labels source/revision rồi push `ghcr.io/tranvanhuy13/testtap-api:sha-<full SHA>`. Tag giúp tra cứu; VPS thực tế dùng `ghcr.io/tranvanhuy13/testtap-api@sha256:<digest>`, không dùng `latest`. Job cần `packages: write`; quyền contents/actions vẫn read. Không chạy mã PR trong job có production secrets.

GITHUB_TOKEN ngắn hạn dùng login GHCR trên runner và được gửi qua **stdin của SSH** cho receiver login/pull trên VPS. Không đưa token vào remote command, log, source hoặc Docker image. Docker config dùng thư mục tạm, được xóa sau lượt chạy. Không cần PAT registry lâu dài hoặc key cá nhân. GHCR package được liên kết repo qua workflow/source label; nếu package cùng tên đã tồn tại và không cấp quyền repo, lượt push/pull đầu có thể bị chặn và phải sửa quyền package, không tăng quyền token tùy tiện.

GitHub environment `production` chỉ cho branch `develop`:

| Loại | Tên | Giá trị/chức năng |
| --- | --- | --- |
| Variable | `VPS_HOST` | `161.248.147.14` |
| Variable | `VPS_USER` | `deploy` |
| Secret | `VPS_CI_SSH_KEY` | Key riêng cho CD, không dùng key cá nhân |
| Secret | `VPS_KNOWN_HOSTS` | Host keys đã tin cậy; StrictHostKeyChecking=yes |

## Receiver và vòng đời API trên VPS

`shared/ci-entrypoint.sh` là forced command cho key có `restrict`; chỉ nhận `deploy <40-hex SHA> <sha256:64-hex digest> <registry-user>`. Giữ lock chống deploy chồng, xác minh current develop và tải archive đúng SHA qua HTTPS **chỉ để lấy script triển khai**. VPS không build ứng dụng. Receiver ở shared được operator cài riêng, không tự thay từ archive; sau khi đổi giao thức cần đồng bộ receiver trước workflow.

`blue_green.py` kiểm tra DATABASE_URL trống, origin/cookie Secure, token hợp lệ; pull image bằng digest, kiểm tra linux/amd64 và label revision trùng SHA. Candidate có tên riêng, không publish host port, chạy trên `testtap-vps-web_default`, giới hạn RAM 768 MiB, cùng volume App hiện hữu. Chỉ API mặc định trong image được chạy. Health candidate phải đạt trước khi route đổi; HEAD develop được kiểm lại ngay trước switch.

Caddy dùng image edge local hiện có `sha256:bcf827a02d06eeb4e25a21ebaef430be535b865899b1d81a73990531192c05f8`; không recreate edge mỗi release. Cấu hình đọc từ directory mount `shared/edge`, ghi file nguyên tử; reload qua **Unix socket trong container** `unix//run/caddy-admin.sock`, không mở TCP admin. Cả listener preview loopback và public API đổi cùng upstream. Public health thêm `X-TestTap-Release` để probe xác nhận cấu hình route đúng revision (không phải secret, Vercel proxy không chuyển header này ra client).

Sau switch, probe HTTPS: live có token 200/alive, ready 503/unavailable, exams 503, admin/thiếu token 404; mọi probe phải có release header đúng SHA. Giữ API cũ chạy thêm 35 giây (response timeout proxy 30 giây), probe lần nữa rồi commit `shared/active-api.json` và symlink `current`. Khi đó mới stop container cũ với grace 35 giây và remove container đó; **giữ image/release/volume cũ**, không prune hoặc `down -v`. Nếu cleanup thất bại, bản mới vẫn active và log yêu cầu operator xử lý.

Lỗi trước switch không đổi traffic. Lỗi sau switch: khôi phục file route cũ, reload và probe bản cũ trước khi remove candidate. Nếu rollback lỗi thì giữ cả hai container và journal để operator can thiệp. `pending-api.json` lưu giao dịch chưa hoàn tất; lượt deploy sau khôi phục route/state/current cũ trước pull mới. Máy mất điện/SIGKILL không bảo đảm không gián đoạn; recovery cần lượt chạy tiếp hoặc operator.

Trong giai đoạn không DB, hai process API chạy đồng thời nhưng không migrate/ghi DB. Khi nối Aiven sau này, cần thiết kế lại readiness, migration và khả năng tương thích schema/multi-process trước; không bỏ guard chỉ bằng cách điền URL. Compose không còn quản lý vòng đời candidate API; không dùng compose cũ hoặc `--remove-orphans` để dọn vì có thể xóa API đang phục vụ.

## Bootstrap edge một lần

`bootstrap_edge.py` giữ API đang chạy, render route về tên container cũ, validate Caddy, recreate **riêng edge một lần** để mount directory và mở Unix socket. Có thể gián đoạn ngắn ở bước chuyển đổi ban đầu; lỗi smoke sẽ thử áp lại cấu hình edge cũ. Sau bootstrap, mỗi release chỉ reload và không restart edge. Không chạy bootstrap lần nữa khi `active-api.json` đã tồn tại.

VPS hiện đã bootstrap với API `testtap-vps-web-api-1`, revision `cdcffb37df31a7f624968582940bf46dd5dd25f2`; state/current vẫn release này. `shared/compose.edge.yml` dùng cho operator quản lý Caddy; network và volume có sẵn từ bootstrap cũ. Không dùng trực tiếp trên VPS trống nếu chưa chuẩn bị image edge/network/volume.

Secret thật ở shared, quyền 600: `app.env` giữ DATABASE_URL trống, APP_ORIGIN=https://testtap.io.vn, COOKIE_SECURE=true; `gateway.env` chứa token khớp Production env Vercel. Không đưa chúng vào Git/ảnh/log. Theo dõi dung lượng image/release vì chưa có chính sách retention tự động.

## Frontend và kiểm chứng

Frontend Vercel Git integration giữ repo `tranvanhuy13/TestTap`, Production Branch `develop`, Root Directory `frontend`, Vite, build `npm run build`, output `dist`. Hai biến server-side Production là TESTTAP_API_ORIGIN và TESTTAP_GATEWAY_TOKEN. FE chạy độc lập qua build Vercel, không chờ toàn bộ GitHub CI; chưa có release FE/BE nguyên tử.

CI chạy unit lifecycle/recovery/gateway, Compose edge validate và **QA Docker thật** với hai HTTP server + một Caddy trên network riêng: switch sang mới khi cũ còn chạy, rollback, reject config lỗi giữ traffic, stop cũ vẫn truy cập mới. Không mount Docker socket vào container test hoặc chạm production. Các unit Docker được stub để test lỗi; QA Docker là xác minh riêng engine routing thật. Chưa nghiệm thu full GHCR push → VPS pull trên default branch trước merge, chưa tuyên bố zero-downtime tuyệt đối hoặc diễn tập lỗi production.

Sau merge có thể chạy tay `gh workflow run deploy.yml --ref develop`; vẫn phải có push CI xanh. Xem log Actions, `shared/active-api.json`, symlink current, digest/revision và container đang active để đối chiếu. Không suy deployment thành công chỉ từ image đã push.

## Smoke test qua Cloudflare

`smoke_gateway.py` gửi User-Agent `TestTap-Deploy/1.0 (+https://testtap.io.vn)` cho cả request có và không có gateway token. Cloudflare có thể trả 403/error 1010 với User-Agent mặc định `Python-urllib/3.12`; client cần nhận diện đúng ứng dụng theo [hướng dẫn Browser Integrity Check](https://developers.cloudflare.com/waf/tools/browser-integrity-check/). Vẫn yêu cầu đầy đủ status, nội dung health và `X-TestTap-Release`; không chấp nhận 403 thay 404.

Nếu probe sau switch và probe rollback cùng lỗi, giữ journal và hai container để recovery; không xóa thủ công `pending-api.json` hay container đang được journal tham chiếu. Kiểm tra phản hồi Cloudflare so với origin, sửa client/policy phù hợp rồi dùng lại `Deployer.recover()` dưới deploy lock trước lượt triển khai kế tiếp. Một lần rerun workflow trên revision chưa có bản sửa vẫn dùng script cũ từ GitHub.

Ngày 26/12/2026: deploy #41 (`92da096`) lỗi vì Cloudflare chặn User-Agent Python. Operator áp duy nhất bản sửa User-Agent vào `releases/ci-92da096c903be7e52b71bf1273fbf2ff61a61229-MbMswI/deploy/vps/smoke_gateway.py` (giữ backup `.py.before-user-agent-fix`), kiểm tra gateway bản cũ, recovery dưới lock rồi triển khai lại image digest `sha256:35e1ee2c38573780c1b60df7dd77a1ba5dba8e69efda9c27107c376ed2848519` đã build trên GitHub. Sáu probe đúng revision đạt trước/sau drain, journal hết, current/active cùng `92da096`, chỉ còn API mới healthy và Caddy. Qua Vercel live 200; DB vẫn chưa sẵn sàng. Đây là recovery vận hành với script đã vá, không phải workflow GitHub chạy xanh. Bản sửa trong PR cần review/merge để các lần CD sau có cùng hành vi.

## Tài liệu tham khảo

- [GitHub workflow_run](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_run), [GHCR](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry).
- [Caddy reload](https://caddyserver.com/docs/command-line#caddy-reload), [Unix admin socket](https://caddyserver.com/docs/caddyfile/options#admin).
- [GHCR billing](https://docs.github.com/en/billing/concepts/product-billing/github-packages): tại thời điểm đối chiếu, container storage/bandwidth hiện miễn phí; không cam kết chính sách tương lai hoặc chi phí mọi dịch vụ khác.
