# Frontend trên Vercel

Frontend React/Vite deploy trong scope Hobby, root `frontend`, build `npm run build`, output `dist`. Hostname production hiện tại: https://testtap-nu.vercel.app. Đây là bản frontend, chưa nghiệm thu full-stack khi API trả 503.

`frontend/vercel.json` giữ SPA routes và chuyển `/api/*` qua function proxy cùng origin. `TESTTAP_API_ORIGIN` là origin backend HTTPS cố định ở cấu hình server Vercel, không phải biến `VITE_*`. Khi chưa cấu hình, API trả JSON 503 rõ ràng; không giả dữ liệu đề hoặc đăng nhập.

Proxy chỉ nhận nhóm public API exams/attempts/auth/me/health, chặn đường quản trị và traversal, giới hạn body 1 MiB, timeout 15 giây, không theo redirect upstream, chuyển cookie HttpOnly/Secure và luôn no-store. Backend vẫn kiểm tra quyền, thời hạn và chấm điểm. Không cache dữ liệu tài khoản chung.

Sau khi backend HTTPS sẵn sàng: đặt `APP_ORIGIN=https://testtap-nu.vercel.app`, `COOKIE_SECURE=true`, `GOOGLE_REDIRECT_URI=https://testtap-nu.vercel.app/api/auth/google/callback`; thiết lập Google client/secret chỉ ở backend. Đặt TESTTAP_API_ORIGIN trong Vercel, redeploy rồi kiểm thử guest, nộp lặp, quyền lịch sử và Google thật. Hostname Vercel chỉ cung cấp HTTPS cho frontend; backend cần TLS riêng hoặc tunnel phù hợp, không dùng upstream HTTP.

Smoke HTTP ban đầu: `/` và `/history` trả 200 HTML; `/api/exams` trả 503 JSON vì chưa có API Oracle. Không dùng kết quả này thay E2E full-stack hoặc screenshot UI. Không bật Computer Use trong lượt này.
