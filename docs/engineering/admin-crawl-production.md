# Khôi phục trang crawl production — 26/12/2026

Nguồn: develop ae03e9a + bản sửa trên nhánh bugfix/admin-crawl-production.
Vercel deployment: dpl_65vcQChcMu2ZAX7LXYxfgvJsCnPg (READY, production).
API giữ nguyên image/revision; cấu hình Caddy mở riêng /admin/crawl và /api/admin/crawl/* qua gateway token. Backend kiểm tra cookie phiên, admin allowlist và Origin cho thao tác ghi. Không mở các route admin khác. Worker đơn cùng image dùng volume dữ liệu hiện có, không migration hoặc tự xuất bản.

## Kiểm chứng
- Frontend build/typecheck PASS; 5 proxy test PASS.
- Linux deploy tests: 23 PASS; Docker gateway QA: 11 probe PASS.
- Backend admin crawl: 10 test PASS bằng image production, network none, DB tạm riêng; bao gồm khách/user/admin, Origin, enqueue/worker và không tự publish.
- Production không cookie: trang crawl và API sources 401, private/no-store. Gateway không token 404. Live/ready/exams 200; admin khác 404.
- Worker Running=true, RestartCount=0 sau khởi động; chưa chạy crawl nguồn thật hoặc OCR thật.
- Browser production phiên khách 1440×1000 hiển thị đăng nhập; không dùng phiên giả admin.
- Chưa nghiệm thu tài khoản Google admin thật; cần chủ dự án mở lại trang.
- CI GitHub trên HEAD mới theo dõi trong PR; local/Docker QA không thay CI.
- Rà soát PR merged #38–45: không còn các nhánh nguồn remote tương ứng; không có PR đang mở. Giữ worktree local phục vụ các task khác.


## Vận hành
Một consumer duy nhất: container `testtap-crawl-worker`, image giống API đang active; mount `testtap-vps-web_testtap_data` vào `/var/lib/testtap`. File runner `deploy/vps/run_crawl_worker.py` triển khai tại shared, mount read-only vào `/app/run_crawl_worker.py`. Dùng cùng app.env (không đưa secret vào Git). Docker --restart unless-stopped, --memory 768m, --no-healthcheck vì healthcheck image dành cho HTTP API.
Không chạy consumer thứ hai. Khi đổi API image, dừng worker cũ rồi tạo lại cùng image mới sau kiểm tra compatibility; không xóa volume. Không tự migrate hay xuất bản đề.
Bản sửa runtime đã áp dụng theo yêu cầu chủ dự án; PR chưa merge. Cần merge qua review trước lần auto-deploy tiếp theo để tránh ghi đè gateway/proxy bằng cấu hình cũ. Không tự merge.
Rollback: Vercel promote deployment trước; khôi phục gateway cũ chặn admin và validate/reload Caddy; stop worker nếu cần, giữ volume. API image không đổi.
