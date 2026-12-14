# Minh chứng worker

`tests.png` là ảnh dựng từ stdout/stderr thực tế của lệnh `python -m unittest discover -s worker/tests -v` chạy local với Python 3.12 trên Windows, tại commit chứa thư mục này. 7 test pass; PDF tự tạo và HTTP mock, không crawl website thật. Ảnh biểu diễn log kiểm thử, không phải screenshot terminal hoặc bằng chứng CI/MySQL/đề THPT thực tế.

Phạm vi: trích PDF → JSON staging, chống trùng và thay đáp án tạo output mới, lỗi được lưu, mã đề lệch/đáp án thiếu/trùng không ghép, cảnh báo scan/dạng câu chưa hỗ trợ, robots, host/địa chỉ nội bộ, retry hữu hạn, redirect và giới hạn kích thước.
