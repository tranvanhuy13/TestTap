# Bằng chứng backend Google OAuth

`tests.png` là ảnh dựng trực tiếp từ log của lệnh `.venv/Scripts/python.exe -m unittest discover -s tests -v` chạy từ `backend/` với TEST_DATABASE_URL trỏ database thử nghiệm riêng trên dịch vụ MySQL80 8.0.46 của máy. Đây không phải ảnh terminal chụp màn hình. Kết quả: 28 test, OK, không skipped; gồm nộp bài và first-login đồng thời trên MySQL.

Đã kiểm chứng riêng trên database MySQL80 mới tạo: dựng schema attempts cũ, thêm lượt khách tự tạo, chạy migration hai lần, xác nhận owner_hash không đổi và user_id vẫn null. Bản ghi migration được xóa sau xác minh trong đúng database QA; không tác động dữ liệu người dùng. Test tự động migration trong bộ unit test vẫn dùng SQLite cô lập.

Revision: commit chứa thư mục này trên nhánh `codex/google-auth-backend`. CI trên HEAD được xác minh riêng trong PR; ảnh local không thay CI. Google token endpoint/JWKS được mock trong test, kiểm tra RS256 bằng khóa tự tạo; chưa chạy OAuth thật vì chưa có client. Không có secret hoặc URL kết nối thật trong bằng chứng.
