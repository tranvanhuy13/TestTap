# Deploy tự động Vercel và VPS

Phạm vi hiện hành: frontend public ở Vercel (`testtap.io.vn`), backend tại VPS `161.248.147.14` qua `api.testtap.io.vn`. **Chưa triển khai database, migration hoặc worker.** MySQL dự kiến dùng Aiven sau; không tự tạo dịch vụ. OCI giữ nguyên.

## Sau khi merge vào develop

```mermaid
flowchart LR
    Merge[PR merge vào develop] --> FE[Vercel Git Integration]
    FE --> Build[Build frontend/]
    Build --> Domain[testtap.io.vn]
    Merge --> CI[GitHub Actions CI]
    CI -->|push CI thành công, đúng HEAD develop| CD[Deploy VPS API]
    CD --> SSH[SSH key riêng, forced command]
    SSH --> Source[Lấy archive đúng SHA từ GitHub]
    Source --> Docker[Build API linux/amd64 trên VPS]
    Docker --> Compose[Compose chỉ api và caddy]
    Compose --> Probe[HTTPS smoke test]
    Probe -->|đạt| Current[Cập nhật current]
    Probe -->|lỗi| Previous[Khôi phục release App trước]
```

Frontend dùng build gate của Vercel, **không chờ toàn bộ GitHub CI**. Backend chỉ chạy sau workflow `CI` thành công cho sự kiện `push` vào `develop`; CI PR, fork, nhánh khác hoặc commit cũ không cấp quyền deploy. Hai phần hoàn tất độc lập, không phải giao dịch release nguyên tử. Thay đổi contract cần giữ tương thích giữa các revision trong thời gian chuyển tiếp.

Vercel project `testtap` nối repository `tranvanhuy13/TestTap`, Production Branch `develop`, Root Directory `frontend`, Vite, Build `npm run build`, Output `dist`. Đây là nguồn Git toàn repo; khác các deployment CLI cũ chỉ upload nội dung `frontend`, dùng Root Directory trống. Không redeploy nguồn CLI cũ sau khi đổi cấu hình sang Git nếu chưa chuẩn bị đúng cấu trúc. Giữ hai biến **Production** `TESTTAP_API_ORIGIN=https://api.testtap.io.vn` và `TESTTAP_GATEWAY_TOKEN`; không dùng tiền tố `VITE_`.

## Cấu hình một lần

GitHub environment `production` chỉ cho branch `develop`:

| Loại | Tên | Nội dung |
| --- | --- | --- |
| Variable | `VPS_HOST` | `161.248.147.14` |
| Variable | `VPS_USER` | `deploy` |
| Secret | `VPS_CI_SSH_KEY` | Private key riêng cho CD, không dùng key cá nhân |
| Secret | `VPS_KNOWN_HOSTS` | Host keys lấy từ known_hosts đã tin cậy; StrictHostKeyChecking=yes |

Không cần GHCR, package write token hoặc Vercel token trong GitHub. Job CD chỉ có `contents: read` và `actions: read`, không checkout/chạy mã PR. SSH server dùng dòng authorized_keys `restrict,command="/home/deploy/testtap/shared/ci-entrypoint.sh" ...`. Forced command chỉ nhận `deploy <40 ký tự SHA hex>`, đối chiếu HEAD `develop`, giữ lock chống deploy chồng nhau và tải source qua HTTPS. CI và server kiểm tra lại SHA để tránh workflow cũ ghi đè bản mới. Việc cập nhật receiver ở `shared/ci-entrypoint.sh` phải được operator đồng bộ riêng sau khi review; receiver không tự thay đổi từ archive tải về.

File thật trên VPS, quyền 600 và ngoài Git/log:

- `/home/deploy/testtap/shared/app.env`: `DATABASE_URL=` trống, `APP_ORIGIN=https://testtap.io.vn`, `COOKIE_SECURE=true`.
- `/home/deploy/testtap/shared/gateway.env`: `TESTTAP_GATEWAY_TOKEN`, giống giá trị trên Vercel.

`/home/deploy/testtap/current` trỏ release thành công gần nhất. Bootstrap hiện trỏ `/home/deploy/testtap/releases/cdcffb3`; runtime đó dùng `compose.web.yml` + `compose.gateway.yml`. CD tạo release mới `releases/ci-<SHA>-<suffix>`, dùng `deploy/vps/compose.ci.yml` và giữ project `testtap-vps-web`, các volume hiện có. Caddy/static preview dùng image local đã có, pin image ID `sha256:bcf827a02d06eeb4e25a21ebaef430be535b865899b1d81a73990531192c05f8`; không thể dùng cấu hình này trên VPS trống nếu chưa chuẩn bị image tương ứng. Static preview nội bộ vẫn ở revision cũ, không phải frontend Production Vercel.

## Tiêu chí hoàn tất một lượt backend

- Build API từ đúng commit thành công; lưu Docker image ID tại release.
- Compose và Caddy validate trước rollout; chỉ cập nhật `api`, `caddy`.
- HTTPS live có token: 200 và `status=alive`.
- Readiness có token: 503 và `status=unavailable`; data API: 503.
- Thiếu token và admin: 404. Token được bỏ trước khi chuyển health tới FastAPI.
- Chỉ sau smoke thành công mới chuyển symlink `current`; lỗi rollout/smoke thì thử khôi phục App từ release trước, job vẫn báo failed. Chưa nghiệm thu rollback production bằng gây lỗi thật; test dùng stub Docker trong container cô lập.

Compose có thể gián đoạn ngắn khi recreate container; chưa có rolling deploy. Không tự xóa release/image/volume; cần theo dõi dung lượng và lập chính sách giữ bản sau. Không dùng `down -v`. Build dùng base image theo Dockerfile hiện hành; SHA nguồn không có nghĩa base image/dependency bên ngoài đã được pin bất biến hoàn toàn.

## Chạy lại và điều tra

Sau khi workflow đã merge vào default branch, mở GitHub Actions → **Deploy VPS API** → **Run workflow**, chọn `develop`. Lệnh tương đương:

```bash
gh workflow run deploy.yml --ref develop
```

Chạy tay vẫn yêu cầu CI push xanh cho HEAD hiện tại. Xem log Actions và symlink `~/testtap/current`; chưa có DB nên không dùng readiness 503 làm bằng chứng API chết. `smoke_gateway.py` xác minh contract không DB bằng secret file trên server mà không in token.

CI thêm job VPS: syntax Bash, test guard/rollback/gateway và Compose/Caddy validate; check này được nối vào `CI summary`. Test CI dùng file env fixture tạm, không dùng secrets production hoặc tạo DB production.

Khi triển khai Aiven sau này, **phải cập nhật pipeline trước**: preflight hiện chặn DATABASE_URL khác rỗng. Thiết kế riêng TLS, migration, readiness 200, backup/restore và worker trước khi bật; không chỉ điền URL vào env rồi bỏ qua guard.

## Nguồn tham khảo

- [GitHub workflow_run](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_run): workflow phải có trên default branch; không chạy mã PR không tin cậy trong context có secrets.
- [Vercel Git integration](https://vercel.com/docs/git/vercel-for-github) và [Project CLI](https://vercel.com/docs/cli/project): Git source, Production Branch và Root Directory.
