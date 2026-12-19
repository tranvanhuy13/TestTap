# Bằng chứng chuẩn bị deploy Oracle

## Terraform trên CI Linux

`terraform-ci.png` (1360 × 1116) là ảnh báo cáo trích từ log thực của GitHub Actions run [50312412356](https://github.com/tranvanhuy13/TestTap/actions/runs/50312412356), source `1188f41d410eaf94ad9fcd96f0c5ad863315fda0`, đã merge qua #16. Dữ liệu trích và timestamp nằm trong `terraform-ci.json`; chỉ bỏ ANSI màu khi vẽ. Ảnh đã kiểm tra hiển thị, không phải terminal screenshot hoặc bằng chứng VM chạy. Bao gồm checksum binary, provider có chữ ký, init/validate Linux thành công và 10/10 bootstrap/plan-policy tests. Workflow nguồn giữ `init -lockfile=readonly`.

CI render DOCX dùng LibreOffice headless riêng theo ngoại lệ người dùng đã cho phép; artifact `document-review` chứa PDF, PNG mỗi trang, phiên bản renderer và SHA256 nguồn. Job thành công chỉ xác nhận render, không tự coi bố cục đã được người review kiểm tra. Trạng thái kiểm tra bằng mắt ghi trong PR theo đúng artifact/HEAD.

Các đoạn dưới là bằng chứng lịch sử trước phần Terraform, không thay ảnh và kết quả mới.

`bootstrap-checks.png` là ảnh browser chụp báo cáo từ stdout/stderr và exit code của các lệnh thực: ba safety test bootstrap và kiểm tra cú pháp hai script shell. Viewport 1280 × 1000; nguồn ứng dụng base `2181a4b`, cấu hình deploy chưa commit tại thời điểm đo. Không phải screenshot terminal, ứng dụng production hay bằng chứng đã cài VM.

Frontend build/test, backend 44 test (4 ca MySQL skipped), worker 8 test đã chạy riêng; phần đầu ảnh chứng minh các kiểm tra bootstrap được hiển thị. Không có secret hoặc dữ liệu cá nhân trong ảnh.

Phần bổ sung cuối ảnh là kết quả Linux container thật từ `linux-results.json`: Nginx 1.24 xác minh cấu hình đạt; MySQL 8.0.46 dump/restore sang container trống riêng và đối chiếu fixture. Runner mới chạy trên base `0ca0c47`, chưa commit tại thời điểm đo; JSON ghi digest hai image. Không publish cổng hoặc mount dữ liệu người dùng, container fixture đã dọn. Chưa xác minh VM ARM, systemd timer, archive import hoặc backup ngoài VM.

Oracle Create đã thử hai lần và đều trả `Too many requests for the operation`; chưa xác minh VM chạy. Không có ảnh server thật. DOCX đã được cập nhật, nhưng renderer đi kèm thiếu `soffice.exe` nên bố cục mới chưa được kiểm tra; không dùng ảnh DOCX cũ thay bằng chứng mới.
