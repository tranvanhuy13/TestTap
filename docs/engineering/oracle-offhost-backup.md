# Backup mã hóa ngoài VM trên OCI Object Storage

Chủ dự án chọn bucket private trong hạn mức miễn phí. Công cụ kiểm kê bucket trong các compartment truy cập được ở home region, từ chối usage không biết hoặc vượt ngân sách bảo thủ 5 GiB. Bucket Standard/NoPublicAccess, không versioning, không tự archive/replicate và không tự xóa dữ liệu. Ngân sách này là guard khi chạy, không phải billing cap của Oracle; cần giám sát usage/API requests và tài nguyên được tạo ngoài công cụ.

`offhost_backup.py prepare-bucket` kiểm tra usage và tạo hoặc xác minh bucket đã có. `upload --directory <backup-complete> --key-file <private-key-file>` chỉ nhận năm file backup có COMPLETE và manifest đúng; giới hạn mỗi backup 256 MiB, từ chối symlink/checksum sai. Không đọc dữ liệu người dùng cho unit test.

Backup được đóng tar và mã hóa AES-256-GCM với nonce ngẫu nhiên mỗi lần, AAD định dạng có phiên bản. Khóa 32 byte tạo bằng CSPRNG và giữ ngoài bucket/VM, không gửi chat/Git. Object tên UUID, no-overwrite, download lại và giải mã đối chiếu bytes; receipt cục bộ ghi ciphertext hash và tách rõ database_restore_verified=false. Không lưu plaintext vào bucket. Cryptography đã có trong uv.lock qua PyJWT crypto; CLI thao tác trong venv OCI riêng local, không thêm credential vào ứng dụng.

## Quy trình khi có VM

1. Trong cửa sổ ngừng nhận job import, tạo backup bằng script trên VM. Kiểm tra COMPLETE/SHA256SUMS; backup cùng VM chưa bảo vệ khi mất VM.
2. Dùng SCP qua known_hosts đã pin để tải thư mục backup về thư mục private trên máy quản trị. Không thêm quyền đọc backup cho user ứng dụng chỉ để copy; dùng kênh quản trị được duyệt, không đưa DB password vào argv.
3. Dùng phiên OCI CLI của người quản trị để upload ciphertext. Chưa tạo IAM policy/API key hoặc lịch upload tự động cho VM. Muốn tự động hóa cần thiết kế quyền tối thiểu và xác nhận riêng.
4. Lưu bản khóa trong nơi quản lý khóa độc lập an toàn, kiểm tra khả năng khôi phục khóa; mất khóa sẽ không giải mã được backup. Không đặt khóa vào chính bucket chứa ciphertext.
5. Tải object, xác minh hash, giải mã, kiểm tra archive/manifest và restore database vào MySQL QA mới, không restore đè `testtap`. Đối chiếu số bản ghi/phiên bản/lượt làm fixture và chạy guest QA trước nghiệm thu.

## Bằng chứng và phần thiếu

- [x] Unit test chống sửa ciphertext/sai khóa, nonce ngẫu nhiên, manifest/COMPLETE/checksum.
- [x] Tạo bucket private và kiểm tra roundtrip fixture chỉ khi CLI trả thành công; kết quả live ghi trong mô tả PR.
- [ ] Backup dữ liệu VM thật và restore MySQL cô lập: chưa có VM, không thay bằng fixture roundtrip.
- [ ] Bản khóa độc lập được người quản trị kiểm tra khôi phục.
- [ ] Lịch backup/upload, cảnh báo lỗi/disk/usage và diễn tập phục hồi/reboot/rollback.

Không có chính sách retention xóa tự động trong PR này; không xóa backup để giữ ngân sách mà chưa có quyết định retention được duyệt.
