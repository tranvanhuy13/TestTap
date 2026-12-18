# Bằng chứng chuẩn bị deploy Oracle

`bootstrap-checks.png` là ảnh browser chụp báo cáo từ stdout/stderr và exit code của các lệnh thực: ba safety test bootstrap và kiểm tra cú pháp hai script shell. Viewport 1280 × 1000; nguồn ứng dụng base `2181a4b`, cấu hình deploy chưa commit tại thời điểm đo. Không phải screenshot terminal, ứng dụng production hay bằng chứng đã cài VM.

Frontend build/test, backend 44 test (4 ca MySQL skipped), worker 8 test đã chạy riêng; ảnh này chỉ chứng minh các kiểm tra bootstrap được hiển thị. Không có secret hoặc dữ liệu cá nhân trong ảnh.

Oracle Create đã thử hai lần và đều trả `Too many requests for the operation`; chưa xác minh VM chạy. Không có ảnh server thật. DOCX đã được cập nhật, nhưng renderer đi kèm thiếu `soffice.exe` nên bố cục mới chưa được kiểm tra; không dùng ảnh DOCX cũ thay bằng chứng mới.
