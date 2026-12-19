# Nghiệm thu Google thật và thống kê local — 19/12/2026

Luồng chạy trên mã PR #17, FastAPI thật, MySQL QA riêng, frontend loopback 127.0.0.1:5173 và OAuth client Web local đã có. Người dùng tự thực hiện Google sign-in và nộp bài QA tự biên soạn; không tạo phiên giả hoặc dùng API fixture. Sau đó agent dùng cùng phiên browser để kiểm tra Lịch sử/Tiến bộ và đăng xuất. Chưa nghiệm thu production/HTTPS hoặc hai tài khoản Google thật.

## Lỗi đã xử lý trong môi trường local

Callback ban đầu bị `ImmatureSignatureError`. Đo header Date của Google cho thấy máy chậm khoảng 1,56 giây (RTT 0,66 giây); Windows Time đang dừng. Người dùng cho phép đồng bộ giờ toàn máy. Lệnh thường bị thiếu quyền, nên người dùng cho phép UAC để chạy Start-Service W32Time và w32tm /resync/status.

Resync đầu tiên báo chưa có dữ liệu; không ghi nhận lệnh đó thành công. Ba mẫu đo tiếp theo từ nguồn time.windows.com có offset khoảng 1–2 mili giây; sau đó Google sign-in thành công. Không đổi nguồn NTP, không tắt kiểm tra `iat`/nonce/chữ ký/TLS và không tăng leeway để che lỗi. Regression test tiếp tục từ chối token có `iat` tương lai.

## Đã kiểm chứng

- Người dùng xác nhận đăng nhập Google thành công sau xử lý giờ máy. Phiên được dùng lại trong tab QA mới của cùng browser, header tài khoản hiện đúng trạng thái đăng nhập; không đọc/lưu cookie hoặc token.
- Bài QA được nộp qua UI. Đọc MySQL ở chế độ chỉ đọc xác nhận lượt gắn tài khoản, kết quả được lưu và tổng đúng/sai/bỏ trống nhất quán. File persistence-checks.json chỉ chứa cờ kết quả, không có ID hoặc danh tính.
- Lịch sử hiển thị bài vừa nộp; bộ lọc 7 ngày vẫn giữ bài. Link “Xem tiến bộ theo bộ lọc” giữ khoảng thời gian.
- Tiến bộ ghi nhận lượt đó, hiển thị điểm 0 là dữ liệu thay vì rỗng; reload vẫn có kết quả. Mở lại được kết quả/lời giải từ biểu đồ.
- Đăng xuất thật qua UI; mở lại URL bài cũ nhận “Không tìm thấy lượt làm bài” và server trả 404. Chọn Lịch sử chuyển `/login?next=/history`.

## Ảnh và dữ liệu kiểm chứng

`history-main.png` và `progress-main.png` chụp vùng nội dung kết quả QA trong browser của phiên thật, đã loại vùng tên/email tài khoản. Đây là ảnh crop, không phải toàn trang hoặc viewport 1440 cố định; vùng chụp khoảng 759×671 và 759×1261 px. Không đưa ảnh màn Google, thanh URL callback, profile, cookie, ID tài khoản hoặc secret vào Git. Đã xem ảnh trước commit.

`server-events.json` chỉ giữ route template, method/status và nhóm lỗi/loại exception cho phép từ log thật. Không có raw URL/query, token, code/state, claims hoặc error_description. `clock-checks.json` ghi đo lường môi trường; `browser-checks.json` là kết quả các bước UI đã quan sát, không phải bộ E2E Google chạy tự động trong CI.

Ảnh desktop/mobile và trạng thái nhiều lượt với API fixture ở `../account-statistics-applied/` là bộ kiểm chứng riêng. Source revision UI: `5447d28`; chẩn đoán callback được hoàn thiện trong commit kế tiếp, SHA cuối và CI ghi trong PR/DOCX.

## Giới hạn còn lại

- Không kiểm chứng đăng nhập Google của tài khoản thứ hai thật hoặc chuyển thiết bị; quyền chéo tài khoản tiếp tục được test tự động trên MySQL.
- Chưa nghiệm thu cookie Secure trên HTTPS/production, hủy consent và các trạng thái Google thật khác.
- Canvas Figma vẫn bị quota MCP Starter chặn; SVG local chưa được nhập/xác minh trong Figma.
