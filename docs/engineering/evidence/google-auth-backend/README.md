# Bằng chứng backend Google OAuth

`tests.png` là ảnh dựng trực tiếp từ log của lệnh `.venv/Scripts/python.exe -m unittest discover -s tests -v` chạy từ `backend/` với TEST_DATABASE_URL trỏ MySQL 8.4 Docker cô lập. Đây không phải ảnh terminal chụp màn hình. Kết quả: 28 test, OK, không skipped; gồm nộp bài và first-login đồng thời trên MySQL. Test migration schema cũ dùng SQLite cô lập; migration schema MySQL cũ chưa có bằng chứng tự động riêng.

Revision: commit chứa thư mục này trên nhánh `codex/google-auth-backend`. CI trên HEAD được xác minh riêng trong PR; ảnh local không thay CI. Google token endpoint/JWKS được mock trong test, kiểm tra RS256 bằng khóa tự tạo; chưa chạy OAuth thật vì chưa có client.
