# Bằng chứng backend Google OAuth

`tests.png` là ảnh dựng trực tiếp từ log của lệnh `.venv/Scripts/python.exe -m unittest discover -s tests -v` chạy từ `backend/`, không phải ảnh terminal chụp màn hình. Nội dung log thực tế: 27 test, OK, 2 lượt kiểm tra khóa MySQL bị skipped do local chưa cấu hình MySQL. Test gốc được chạy lại trong lớp kiểm tra tài khoản để bảo vệ luồng khách.

Revision: commit chứa thư mục này trên nhánh `codex/google-auth-backend`. CI trên HEAD được xác minh riêng trong PR; ảnh local không thay CI. Google token endpoint/JWKS được mock trong test, kiểm tra RS256 bằng khóa tự tạo; chưa chạy OAuth thật vì chưa có client.

