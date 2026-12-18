# HTTPS backend và Google OAuth qua Vercel

Frontend HTTPS: `https://testtap-nu.vercel.app`. Callback Google dự kiến `https://testtap-nu.vercel.app/api/auth/google/callback`. Backend nằm sau Vercel proxy nhưng vẫn cần chứng chỉ TLS hợp lệ riêng; không thể gắn chứng chỉ của domain Vercel lên VM Oracle.

## Chuẩn bị

1. Sau khi có VM, chọn hostname DNS backend trỏ đúng public IP (có thể cân nhắc hostname DNS miễn phí dựa trên IP, phải xác minh nhà cung cấp và quyền cấp chứng chỉ). Chưa có hostname/certificate backend được nghiệm thu.
2. Tạo gateway token ngẫu nhiên 256-bit, lưu file root0600 trên VM và cấu hình `TESTTAP_GATEWAY_TOKEN` trong Vercel production, không gửi chat/Git. `TESTTAP_API_ORIGIN=https://<backend-host>` chỉ dùng server env, không dùng VITE.
3. `prepare_https.py` tạo config private mới và patch APP_ORIGIN/COOKIE_SECURE/callback; không tự mở firewall hoặc ghi đè app.env. Giữ DATABASE_URL/admin token hiện có khi áp dụng patch. Lấy certificate hợp lệ bằng quy trình ACME phù hợp, có lịch renewal và kiểm tra expiry; không tắt xác minh TLS upstream.
4. Trước kích hoạt, review diff và xin xác nhận mở public TCP 443 cho API qua gateway, giữ SSH /32 và MySQL/API nội bộ. Quyền trước đây chỉ mở SSH không tự biến thành quyền mở web. Không tự mở 80 cho ACME; DNS challenge hoặc quy trình đã được duyệt cần được chọn.
5. Cài config được render root0600, chạy nginx -t, restart API sau cập nhật env và reload Nginx; kiểm tra admin bị 404, request thiếu token 404, token hợp lệ readiness và cookie Secure/no-store qua Vercel. Không log gateway token/callback code.

## Google client thật

Tạo Web application OAuth client trong Google Cloud dự án do chủ dự án quản lý, cấu hình consent/test users phù hợp và callback chính xác như trên. Client secret chỉ lưu `/etc/testtap/app.env` root0600 (hoặc file cấu hình cục bộ private để chuyển qua SSH); không vào Vercel frontend/Git/chat. Đăng nhập Console không đồng nghĩa đã có client.

- [ ] Có VM, DNS backend và TLS certificate thực tế/renewal.
- [ ] Ingress 443 được xác nhận và kích hoạt đúng phạm vi; admin không công khai.
- [ ] Gateway token và API origin được cấu hình server-side, smoke HTTPS qua Vercel.
- [ ] Có GOOGLE_CLIENT_ID/SECRET thật và callback đã đăng ký.
- [ ] Người dùng tự đăng nhập Google; kiểm thử login/hủy/logout/hết phiên và quyền chéo lịch sử.
- [ ] Guest vẫn làm bài không cần login; E2E full-stack trên Oracle đạt.

Unit test template không thay nginx -t với chứng chỉ thật, TLS handshake hoặc Google login.
