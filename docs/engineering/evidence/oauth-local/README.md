# Bằng chứng cấu hình OAuth local — 19/12/2026

PR mới chỉ bổ sung launcher local, kiểm thử và tài liệu. Frontend OAuth của
#7 đã vào develop qua #12; không đưa lại mã auth hoặc thay đổi endpoint/schema.
Nhánh mới tách từ develop `d1ed207c97b92402f8d717c4d7207d080a61b3c6`.

## Kiểm tra trực tiếp trước PR

Ảnh [google-signin.png](google-signin.png), viewport 1262×568, được chụp bằng
agent-browser từ Google sau khi bấm “Tiếp tục với Google” trên React chạy thật.
Nguồn chạy: frontend OAuth `09cb1d6` và script launcher local chưa commit ở
checkout `google-oauth-completion`; không phải browser QA của HEAD PR mới.
Ảnh không chứa thông tin tài khoản, cookie, URL query hay client secret.

- Client Web thật đã qua `--check`; MySQL local kết nối thành công.
- API 8000 và frontend 5173 chạy; trang Google hiển thị “Sign in to continue to TestTap”.
- Chưa nhập tài khoản, chưa xác minh callback, cookie tài khoản, lịch sử hoặc logout thật.
- Kiểm thử launcher trong `backend/tests/test_oauth_launcher.py` dùng dữ liệu
  tổng hợp và mock process con, không kết nối Google/DB hay khởi động API.
- Trên mã PR mới: 6 test launcher đạt; toàn backend 50 test đạt, 4 skipped
  vì chưa cấp TEST_DATABASE_URL cho kiểm tra MySQL đồng thời. `git diff --check` đạt.
- DOCX đã cập nhật, kiểm tra ZIP/XML đọc được; chưa kiểm tra bố cục từng trang:
  renderer bundled báo thiếu LibreOffice `soffice.exe`.
- Kết quả build/test của frontend ở lượt trước chỉ áp dụng `09cb1d6`;
  CI của PR mới được ghi riêng trên HEAD trong mô tả PR.

## Rà soát nhánh đầu lượt

- #7 merged, nguồn `09cb1d6`; `git ls-remote --heads origin codex/google-auth-frontend`
  trả rỗng: nhánh remote đã được dọn, không cần xóa lại.
- Chỉ #17 đang mở trước khi tạo PR này; không có phụ thuộc #7 dùng làm head/base.
- Giữ worktree/local cũ vì còn thay đổi và process local của phiên OAuth trước.
- Các nguồn merged #18–#22 đã kiểm tra SHA hiện tại trùng SHA nguồn PR, ancestor
  của develop và không có PR mở dùng head/base; đã xóa rồi đọc lại remote xác nhận:

| PR | Nhánh nguồn đã dọn | SHA trước xóa |
| --- | --- | --- |
| #18 | codex/oracle-deployment-evidence | dca140ec3148b2707ff053b2a1adce6fa9b10ef2 |
| #19 | codex/oracle-capacity-resume | 15805003ccefd1a3b814bbbfed90b65b2de1d19b |
| #20 | codex/vercel-frontend-deployment | 6283177bac6bdddce4bb3d2904cc95f779b0063c |
| #21 | codex/oracle-server-acceptance | f8fb8783ae63951d82c522d97a362989efacbf84 |
| #22 | codex/oracle-https-oauth | 440bdfd12e74f8a9093f6482c35a4efe01fb9f4f |

Giữ remote `codex/oracle-offhost-backup` ở `723527ec4a61d249779e51c6411e76e94fda7153`:
có commit `723527e` sau SHA nguồn #23 `67d53e8`, chưa là ancestor của develop;
worktree triển khai đang dùng. Cần review nội dung commit bổ sung trước khi dọn.
Không xóa nhánh local, không force-delete, không merge/deploy hoặc đổi PR cũ.

## Tiếp theo

Người dùng tự đăng nhập tại `http://127.0.0.1:5173/login`; kiểm tra quay lại
TestTap, lịch sử/tiến bộ, logout và quyền dữ liệu giữa tài khoản. Chỉ chuyển đến
Google thành công chưa đủ để nghiệm thu đăng nhập toàn luồng.
