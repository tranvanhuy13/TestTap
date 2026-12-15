# Bằng chứng frontend Google OAuth

Ảnh chụp bằng `agent-browser` từ ứng dụng React chạy thật tại `http://127.0.0.1:5173`, API FastAPI và database/tài khoản thử nghiệm riêng trên dịch vụ **MySQL80 8.0.46** của máy. Đề tự tạo từ fixture; không dùng mock API hay giả lập phiên tài khoản cho ảnh.

| Ảnh | Viewport | Trạng thái |
| --- | --- | --- |
| history-login-1440.png | 1440 × 1000 | Khách chọn lịch sử từ trang kết quả, chuyển tới `/login?next=%2Fhistory` |
| google-unconfigured-1440.png | 1440 × 1000 | Bấm Google, backend thiếu OAuth client trả 503 và UI hiển thị lỗi |
| progress-login-1280.png | 1280 × 900 | Khách bấm Tiến bộ, chuyển tới `/login?next=%2Fprogress`; lỗi chức năng trước được reset |
| login-mobile-390.png | 390 × 844 | Form đăng nhập responsive, không tràn ngang qua kiểm tra trực quan |
| guest-results-1280.png | 1280 × 900 | Khách chọn đề → lưu đáp án → nộp → xem điểm/lời giải; có CTA đăng nhập để dùng lịch sử |

Revision: working tree của commit đầu chứa thư mục này, nhánh `codex/google-auth-frontend`, dựa trên PR backend #6. Build/typecheck và demo API test pass local; test demo không thay kiểm thử OAuth. Browser không báo lỗi JavaScript; có thông báo Fast Refresh do sửa mã trong phiên dev, không phải lỗi runtime production.

Đã kiểm tra khách vào trực tiếp `/history`, bấm Tiến bộ và CTA lịch sử sau kết quả đều đến đăng nhập với đường dẫn quay lại; form thiếu cấu hình Google vẫn cho tiếp tục làm bài khách. Test backend MySQL80: 28 tests OK, không skipped; gồm quyền tài khoản, callback/token validation, session/logout, lịch sử/thống kê, nộp lặp và cạnh tranh first-login.

Chưa có OAuth client nên chưa xác minh đăng nhập Google thật, màn hình lịch sử/thống kê sau đăng nhập hoặc responsive của các trạng thái đó. Phần bằng chứng này chưa đầy đủ cho nghiệm thu toàn luồng tài khoản. Không dùng ảnh Figma hoặc phiên đăng nhập giả để bù phần còn thiếu.
