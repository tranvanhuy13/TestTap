# Minh chứng worker

`tests.png` là ảnh dựng từ stdout/stderr thực tế của lệnh `python -m unittest discover -s worker/tests -v` chạy local với Python 3.12 trên Windows, tại commit cập nhật ảnh này. 8 test pass; PDF tự tạo và HTTP mock, không crawl website thật. Ảnh biểu diễn log kiểm thử, không phải screenshot terminal hoặc bằng chứng CI/MySQL/đề THPT thực tế.

Phạm vi: trích PDF → JSON staging, chống trùng và thay đáp án tạo output mới, lỗi được lưu, mã đề lệch/đáp án thiếu/trùng không ghép, cảnh báo scan/dạng câu chưa hỗ trợ, robots, host/địa chỉ nội bộ, retry hữu hạn, redirect và giới hạn kích thước.

Bổ sung kiểm tra cấu hình discovery không cần cặp PDF giả; ingest chặn cấu hình chưa có cặp tài liệu. Liên kết nguồn thật được kiểm tra riêng bằng công cụ web ngày 14/12/2026; không biến test HTTP mock thành bằng chứng đã tải PDF nguồn thật.
