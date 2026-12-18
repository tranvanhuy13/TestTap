# Triển khai Oracle: bản nội bộ trước HTTPS

## Phạm vi hiện tại

Nguồn ứng dụng: develop `2181a4b5acb76b87c6c91b191d61bfe6e0b09b88`, đã tích hợp #12–#15. CI push run `49715254497` success. Bộ cấu hình `infra/oracle/` là thay đổi mới, chưa có CI/kiểm chứng Linux server. Không coi CI của develop là CI của cấu hình mới.

Chủ dự án yêu cầu deploy trên Oracle Free Tier; chưa có domain và OAuth client. Vì vậy bản đầu chỉ nghe loopback, truy cập từ SSH tunnel; chưa phải website công khai hoặc MVP tài khoản đã nghiệm thu. Chưa cấp phát tài nguyên tại thời điểm tạo runbook này.

Oracle đã xác minh Singapore là home region; quota free volume 200 GB, usage 0, available 200; free volume backup 5, usage 0. A1 regional usage 0; quota trial hiển thị 16 OCPU/96 GB không phải hạn mức Always Free lâu dài. Cấu hình dự kiến 1 OCPU/6 GB, boot 50 GB. Không nâng gói khi thiếu capacity.

## Chuẩn bị và cài mới

1. Build frontend bằng Node tương thích manifest: `npm ci --ignore-scripts`, `npm run build`; chạy test theo CI. Từ root chạy `python infra/oracle/package_release.py`. Archive chỉ chứa nguồn runtime, contract, static build, lockfile và cấu hình; không có `.env`, PDF, DB, node_modules hoặc venv. `release.json` ghi source SHA và hash từng file, bao gồm cấu hình chưa commit nếu có.
2. Tạo VM Ubuntu 24.04 ARM với cấu hình đã kiểm tra miễn phí; đăng ký public key SSH riêng sau khi được xác nhận. Kiểm tra fingerprint host bằng kênh console đáng tin cậy trước khi lưu known_hosts. Không tắt xác minh host key.
3. VCN/subnet dành riêng cho TestTap; SSH chỉ từ IP quản trị. Không mở public 80/443/8000/3306 cho bản nội bộ. Nếu trình tạo VM không gán public IP thì xử lý VNIC/route sau, không coi VM có private IP là đã truy cập được.
4. Copy archive và file checksum lên VM. Kiểm tra `sha256sum -c <archive>.sha256`, giải nén vào `/opt/testtap/releases/<release_id>` bằng quyền quản trị. Archive được tạo từ allowlist trong repo; không giải nén archive không rõ nguồn bằng root.
5. Chạy `sudo bash /opt/testtap/releases/<release_id>/infra/oracle/install.sh /opt/testtap/releases/<release_id>` trên VM mới. Script kiểm tra Ubuntu/MySQL 8.0, cài gói từ apt/PyPI, sinh credentials riêng và từ chối ghi đè cấu hình/DB hiện có. Không bật shell tracing hoặc in app.env.
6. Chạy thử qua SSH tunnel: `ssh -i <private-key> -L 8080:127.0.0.1:8080 ubuntu@<vm-ip>`, mở `http://127.0.0.1:8080`. Cookie không Secure chỉ dành cho origin loopback này. Không đổi origin thành public HTTP.

## Kiểm tra server

- `systemctl status testtap-api testtap-expiry nginx mysql`: phải hoạt động; `systemctl --failed` không có dịch vụ TestTap lỗi.
- `curl --fail http://127.0.0.1:8080/api/health/ready`; kiểm tra trang thư viện và SPA `/history` qua proxy. Database mới không tự có đề.
- Kiểm tra listen bằng `ss -lntp`: API 8000, preview 8080 và MySQL 3306 phải chỉ loopback; xác minh thực tế gói MySQL không bind public. Nếu MySQL bind sai phải sửa trước tiếp tục.
- Sau khi người duyệt cấp package hợp lệ, chạy `backend.app.cli publish` trong môi trường server; không tự duyệt fixture hoặc tự xuất bản mẫu acceptance.
- Worker expiry chạy mỗi 5 giây. Worker import dạng oneshot/timer, hiện timer chưa bật. Chỉ bật sau kiểm thử lock/crash và xác minh nguồn được phép; `--data-root /var/lib/testtap/import` phải khớp API.
- `testtap-backup.timer` ghi backup DB nhất quán và import data hằng ngày. Thư mục `/var/backups/testtap/<stamp>/COMPLETE` chỉ xuất hiện khi hoàn tất; kiểm tra SHA256SUMS. Chưa có xóa backup tự động; giám sát disk.
- Backup data import có thể thay đổi khi queue đang ghi: để có snapshot phục hồi nhất quán, tạm dừng import và không nhận job admin trong cửa sổ backup/restore. Không chạy migration đồng thời backup.
- Copy bản mã hóa ra khỏi VM rồi restore vào DB riêng. Không restore đè DB thật để thử nghiệm. Backup cùng VM không bảo vệ khi mất VM.
- `cleanup-guests` mặc định dry-run; chưa cài lịch `--apply`, chưa được phép xóa dữ liệu người dùng trong bước deploy này.

## Nâng cấp và rollback

Build/package release mới và xác minh checksum như cài đầu. Sao lưu trước, ghi release cũ từ `readlink -f /opt/testtap/current`; dừng API/expiry/import timer, cài venv của release mới theo lockfile. Kiểm tra migration của revision mới trước khi chạy, dùng môi trường server; không dùng install.sh cài lại vì script chỉ dành cho VM/DB mới.

Trong cửa sổ bảo trì, trỏ `current` sang release mới, chạy migrate oneshot, restart API/expiry, kiểm tra readiness và smoke test qua tunnel. Nếu lỗi, giữ bảo trì hoặc trỏ lại release cũ khi schema tương thích; không tự DROP/restore ghi đè dữ liệu. Không xóa release/backup cũ trong lượt này. Reboot và kiểm tra lại startup khi đã có backup.

## Điều kiện mở công khai

Cần hostname/domain và DNS, chứng chỉ HTTPS hợp lệ, cấu hình Nginx public riêng và firewall giới hạn; không đổi bản preview thành public HTTP. `COOKIE_SECURE=true`, `APP_ORIGIN=https://<domain>`; khóa `/admin/crawl` và `/api/admin/crawl/*` khỏi public bằng server block riêng cho quản trị. Cấu hình OAuth production đúng callback, xác minh Google thật và quyền history/progress. Không lưu secret trong Git, `VITE_*`, query hoặc log.

Trước mở công khai phải có đề được duyệt, backup ngoài VM và restore thành công, smoke test quyền/hết hạn/nộp lặp, đo tải nhẹ, giám sát worker/disk/backup và kiểm tra lại chi phí thực tế. Việc thiếu domain/OAuth không được giải quyết bằng bỏ Secure, giả đăng nhập hoặc tự mua dịch vụ.

## Kết quả chuẩn bị local

- Frontend build/typecheck và demo API test 1/1 đạt.
- Backend 44 tests: 40 đạt, 4 ca concurrency yêu cầu MySQL chưa chạy local; CI của nguồn develop đã success, chưa thay kiểm tra server ARM.
- Worker 8/8 đạt. Shell `bash -n` và Python compile của bootstrap đạt; chưa phải cài Linux thành công.
- Bootstrap safety 3/3 đạt. systemd-analyze trên WSL chưa qua đầy đủ vì thiếu mysql.service và đường dẫn runtime của VM; không coi là unit đã chạy thành công.
- `python infra/oracle/validate_containers.py` đã chạy với Docker Linux x86_64: Nginx 1.24 kiểm tra cấu hình thật đạt; dump MySQL 8.0.46 đã restore vào container trống riêng và đối chiếu giá trị fixture. Container không publish cổng, không mount dữ liệu người dùng, được dọn sau kiểm tra. Kết quả JSON ghi digest image trong `artifacts/oracle/linux-validation/results.json`; CI có job riêng chạy cùng lệnh. Đây chưa phải cài VM ARM, thử timer, backup archive import hay backup ngoài VM.
- Chưa có VM, SSH thật, chứng cứ server/backup restore, bộ đề được duyệt, OAuth hoặc URL công khai.

## Thử cấp phát và điểm dừng

Đã chuẩn bị Review VM `testtap-internal`, A1 1 OCPU/6 GB, Ubuntu 24.04 Minimal aarch64, boot 50 GB/10 VPU, in-transit encryption bật, chưa gán public IPv4. Public key riêng đã được chủ dự án cho phép; private key chỉ lưu trong artifacts local bị Git bỏ qua.

Hai lần Create đều trả `API Error: Too many requests for the operation`. Giữa hai lần đã kiểm tra inventory VM và VCN ở root: đều trống. Dừng retry sau lần thứ hai; không suy đoán nguyên nhân là hết capacity hoặc tự nâng tài khoản. Chưa có VM/ứng dụng chạy được xác nhận. Khi tiếp tục, đọc lại inventory trước để tránh tài nguyên trùng hoặc VCN tạo dở.

Rà soát Git đầu lượt: #15 đã merge qua `2181a4b`, remote nguồn `codex/api-operation-guards` vẫn ở `35abc4d`. Đã kiểm tra ancestor, không PR mở dùng head/base, xóa remote nguồn và đọc lại xác nhận không còn. Giữ local vì worktree khác đang dùng; không tự merge PR nào trong lượt deploy.

DOCX bàn giao mới chưa render được do runtime đi kèm thiếu `soffice.exe`; ảnh kiểm tra bootstrap local nằm tại `evidence/oracle-deployment/`, không thay cho bằng chứng server.

Khi tiếp tục kiểm tra, cửa sổ Chrome Oracle trước đó không còn mở. Chưa thử lại lần thứ ba; cần mở lại Console đã đăng nhập, kiểm tra inventory/quota và lỗi hiện tại trước yêu cầu cấp phát tiếp theo.
