# SSH, cài mới và nghiệm thu Oracle

Phụ thuộc VM từ PR resume, không chạy script khi chưa có instance xác minh. Không tạo lại stack hoặc dùng địa chỉ IP đoán.

1. Lấy public IP từ VNIC của instance do stack quản lý. Lấy SSH ed25519 fingerprint từ OCI console history/cloud-init qua API đáng tin cậy; không lấy fingerprint kỳ vọng từ chính ssh-keyscan. Nếu history chưa có, dừng và xử lý kênh tin cậy trước kết nối.
2. Build/package release từ revision đã kiểm tra. `deploy_remote.py --host <IPv4> --host-fingerprint SHA256:<fingerprint> --archive <archive>` mặc định chỉ xác minh host key và Ubuntu. `--install` mới copy và cài mới, từ chối app/env hiện có. Không dùng StrictHostKeyChecking=no hoặc accept-new.
3. `server-smoke.sh` kiểm tra service, loopback 3306/8000/8080, quyền root0600 app.env, readiness, SPA và checksum backup cùng VM. Không đọc/in secrets hoặc sửa dữ liệu người dùng.
4. E2E khách: tạo riêng database MySQL có `_qa`/`_test` trong tên và user giới hạn database đó; không dùng database `testtap`. Cài dev dependencies/node/browser trong môi trường QA riêng, chạy `scripts/acceptance.py` với TEST_DATABASE_URL qua cấu hình cục bộ được bảo vệ, không đưa password vào argv/chat. Harness hiện có tự tạo fixture và dọn dữ liệu đúng phạm vi QA. Không tự xuất bản fixture vào ứng dụng thật.
5. Xác minh timer/backup/reboot và kiểm tra lại sau reboot chỉ khi backup ngoài VM đã phục hồi thành công. Đối chiếu public network rules bằng OCI CLI; không mở web/API/MySQL chỉ để test.

## Trạng thái

- [x] Có công cụ SSH pin host key, kiểm tra checksum/path archive và fresh-install guard.
- [x] Có smoke read-only cho service, listener và backup.
- [ ] Fingerprint/SSH/Ubuntu trên VM thực tế.
- [ ] Cài ứng dụng, timer và smoke trên VM ARM.
- [ ] Guest browser E2E trên Oracle với MySQL QA; CI E2E x86_64 không thay mục này.
- [ ] Backup ngoài VM, restore/reboot/rollback và thử tải.

Chưa có VM do cấp phát đang bị Oracle giới hạn; các checkbox chạy thật không được tick bằng unit test.
