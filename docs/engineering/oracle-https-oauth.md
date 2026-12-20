# HTTPS Backend (`api.testtap.io.vn`) và Google OAuth qua Vercel

- **Frontend (Vercel CSR)**: `https://testtap.io.vn` (và `https://testtap-nu.vercel.app`).
- **Backend API (OCI `VM App`)**: `https://api.testtap.io.vn`.
- **Callback Google OAuth**: `https://testtap.io.vn/api/auth/google/callback`.

## 1. Luồng HTTPS qua `frontend/api/proxy.mjs` và Caddy

1. Trình duyệt chỉ gọi same-origin `https://testtap.io.vn/api/*`.
2. Vercel Serverless Function (`frontend/api/proxy.mjs`) chuyển tiếp sang `TESTTAP_API_ORIGIN=https://api.testtap.io.vn` kèm header bí mật `X-TestTap-Gateway` (`TESTTAP_GATEWAY_TOKEN`).
3. Trên `VM App`, **Caddy (`deploy/Caddyfile`)** đảm nhận:
   - Tự động xin và gia hạn chứng chỉ TLS miễn phí từ **Let's Encrypt** cho `api.testtap.io.vn`.
   - Chặn cứng `/api/admin*` và `/admin*` bằng `404` từ Internet.
   - Từ chối mọi request thiếu hoặc sai `X-TestTap-Gateway` bằng `404`, và xóa header này trước khi forward vào `api:8000`.

## 2. Cấu hình DNS (`testtap.io.vn`)

- **P.A. Vietnam trực tiếp** hoặc chuyển Nameserver sang **Cloudflare Free (`$0`)**:
  - `testtap.io.vn` → trỏ về Vercel (nếu dùng Cloudflare, tắt Proxy cam — để **DNS Only ☁️ xám** để tránh xung đột SSL với Vercel).
  - `api.testtap.io.vn` → bản ghi `A` trỏ về Public IP của `VM App` (nếu bật **Proxy ☁️ cam** trên Cloudflare để ẩn IP OCI và chống DDoS miễn phí, **bắt buộc đặt SSL/TLS mode = `Full (strict)`** để tránh vòng lặp redirect với Caddy).
- Mở opt-in `enable_public_https = true` trên Terraform (`NSG App` mở TCP `80` cho ACME HTTP-01/redirect và TCP `443` cho HTTPS) chỉ sau khi kiểm thử nội bộ qua SSH tunnel đã đạt.

## 3. Google OAuth thật & Checklist nghiệm thu

Tạo Web application OAuth client trong Google Cloud, cấu hình Authorized redirect URI là `https://testtap.io.vn/api/auth/google/callback`. Lưu `GOOGLE_CLIENT_ID` và `GOOGLE_CLIENT_SECRET` trong `deploy/.env.app` (`chmod 600`) trên `VM App`; không đưa vào Git hoặc biến `VITE_*`.

- [ ] Trỏ DNS `testtap.io.vn` và `api.testtap.io.vn`; bật `enable_public_https = true` trên OCI `NSG App`.
- [ ] Caddy cấp chứng chỉ HTTPS hợp lệ cho `api.testtap.io.vn`; kiểm tra `/admin/*` và request thiếu `X-TestTap-Gateway` đều trả `404`.
- [ ] Cấu hình `TESTTAP_API_ORIGIN` và `TESTTAP_GATEWAY_TOKEN` (server-side env) trên Vercel; smoke test qua `https://testtap.io.vn`.
- [ ] Cấu hình `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` thật; nghiệm thu đăng nhập/đăng xuất/hết phiên và quyền lịch sử.
- [ ] Xác minh luồng làm bài khách không cần đăng nhập hoạt động end-to-end trên production.
