# Bàn giao sau PR chuẩn bị Oracle

> **Ghi chú lịch sử**: Đây là nhật ký rà soát & dọn nhánh của PR #16 (kiến trúc bare-metal cũ). Kiến trúc triển khai hiện hành (2 VM tách App/DB, Docker Compose, Caddy, `testtap.io.vn`) được cập nhật tại `docs/engineering/oracle-deployment.md`.

PR #16 đã merge vào develop tại `f749eee`. Phần đã tích hợp là mã Terraform, helper Resource Manager, bootstrap, backup và kiểm tra CI. Chưa coi ứng dụng đã triển khai hoặc nghiệm thu trên Oracle. PR bổ sung bằng chứng chỉ thay tài liệu, ảnh kiểm tra và job render DOCX; không gọi Apply.

## Rà soát mã đã tích hợp

- Terraform giới hạn A1 1 OCPU/6 GB, boot 50 GB/10 VPU; SSH TCP 22 từ biến IPv4 `/32`. Subnet chỉ gắn custom security list; Nginx preview, API và MySQL phải nghe loopback. IMDS legacy bị tắt; VM có `prevent_destroy`.
- Helper kiểm tra tenancy/home region, tài nguyên trùng, quota, image và hash bundle/variables; Apply dùng plan job cụ thể, không dùng AUTO_APPROVED. Policy chặn resource lạ và update/delete/replace, kiểm tra tài nguyên tính phí, SSH và image/key. Đây là guard có giới hạn, không thay review toàn bộ JSON plan: cần đọc route/subnet/security-list attachments và các giá trị unknown trước mỗi Apply.
- ZIP Terraform chỉ năm file allowlist. Runtime archive loại Terraform/provider/state và thư mục artifacts chứa credentials. Không đưa secret vào frontend hoặc Git.
- Bootstrap từ chối cấu hình/DB đã có, backup cùng VM chưa thay backup ngoài VM. Worker nhập đề opt-in; không xuất bản fixture và không bật xóa dữ liệu người dùng.
- Review này là tự rà soát mã, không phải approval độc lập. Không thay thế kiểm thử trên server ARM.

## Công việc triển khai còn lại

- [ ] Kiểm tra capacity A1, quota, IP quản trị và state trên stack hiện có; không tạo stack trùng hoặc destroy/recreate.
- [ ] Chuẩn bị retry có kiểm tra state; helper hiện chặn Apply lần hai. Plan mới phải chỉ có network no-op và VM create trong phạm vi đã duyệt.
- [ ] Khi tạo được VM, xác minh fingerprint host qua kênh Oracle tin cậy, SSH bằng khóa riêng; không tắt host-key verification.
- [ ] Cài artifact đúng checksum, xác minh MySQL/API/Nginx chỉ loopback, systemd/timer và readiness; E2E qua tunnel trên VM thật.
- [ ] Backup ngoài VM, restore vào DB cô lập, rollback/reboot và tải nhẹ.
- [ ] Domain/HTTPS, Google OAuth client thật, nghiệm thu tài khoản và đề được duyệt trước mở công khai.

Các mục này là đầu việc sau phần chuẩn bị, không được tick bằng CI local/Linux x86_64. CI không cần OCI credentials và không tự triển khai.

## Dọn nhánh sau merge #16

Đã xác minh #16 merged, source `1188f41` là ancestor develop, remote nguồn cùng SHA và không PR mở dùng làm head/base. Đã xóa remote `codex/oracle-deployment` và đọc lại xác nhận không còn. Nhánh local giữ để bảo toàn lịch sử; worktree hiện chuyển sang nhánh bổ sung bằng chứng từ develop. Không merge PR nào trong lượt bổ sung này.
