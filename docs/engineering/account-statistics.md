# Thống kê tài khoản MVP

Phần mở rộng trên develop `2181a4b`: bộ lọc chung cho Lịch sử và Tiến bộ, tìm theo tên đề, phân bố câu trả lời và ngày nộp hiển thị trong biểu đồ. Auth và UI tài khoản đã có trên develop; không tạo lại PR #6/#7. Google OAuth client local đã được bổ sung ở #24; nghiệm thu tài khoản bằng Google thật theo luồng thống kê cần ghi riêng theo revision.

## Quy tắc dữ liệu

- Chỉ lượt có kết quả và `user_id` của phiên hiện tại; không ghép bài khách hoặc dữ liệu cục bộ. Lượt đang làm không tính; lượt worker đóng khi hết giờ được tính sau khi chấm hoàn tất.
- Mỗi lần làm lại là một lượt riêng. Nộp lặp không tăng số lượt. Kết quả giữ thông tin phiên bản đề lúc chấm, không lấy tên/môn từ đề đã sửa sau này.
- `period=all|7d|30d`, mặc định `all`. Khoảng ngày theo UTC+7, gồm hôm nay và 6/29 ngày trước, đến trước 00:00 ngày kế tiếp. Ngày nộp cũng hiển thị theo Việt Nam.
- `subject` là mã môn, bỏ trống lấy tất cả. `availableSubjects` lấy từ toàn bộ kết quả của chính tài khoản, không mất lựa chọn khi một khoảng thời gian rỗng. Không liệt kê môn chưa có dữ liệu.
- Điểm trung bình: trung bình cộng điểm từng lượt trên thang 10, làm tròn hai chữ số; không có lượt trả `null`. Tỷ lệ đúng gộp: tổng câu đúng / tổng câu, khác trung bình điểm khi số câu mỗi đề khác nhau.
- Đúng/sai/bỏ trống tính theo số câu, tổng ba nhóm bằng tổng số câu. Biểu đồ lấy tối đa 8 lượt mới nhất trong bộ lọc, trình bày từ cũ đến mới; cùng thời điểm dùng ID để ổn định thứ tự.

## Contract bổ sung, tương thích client cũ

| API | Bộ lọc và đầu ra |
| --- | --- |
| GET `/api/me/attempts` | Giữ `offset`, `limit` (1–100); thêm `period`, `subject`, `search` (tối đa 200 ký tự). Tìm chuỗi con tên đề, không phân biệt hoa/thường theo DB; `%`, `_` là ký tự thường. Lọc trong SQL trước count/phân trang, xếp theo ngày nộp giảm dần. Thêm `availableSubjects`. |
| GET `/api/me/statistics` | Thêm `period`, `subject`; giữ trường cũ và thêm `incorrectCount`, `unansweredCount`, `availableSubjects`. Chỉ trả metadata của biểu đồ, không gửi câu hỏi/đáp án trong thống kê. |

Môn dài quá 64 ký tự, period không hợp lệ hoặc phân trang sai trả 422. Chưa đăng nhập/hết phiên trả 401; quyền xem lại bài tiếp tục kiểm tra ở API kết quả. Cookie và cơ chế auth không đổi.

Bộ lọc lưu trên URL để reload/back giữ lựa chọn. Đổi bộ lọc hoặc gửi tìm kiếm đặt lại trang đầu. Hai trang có link chuyển qua nhau, giữ môn/thời gian. Nếu kết quả rỗng, vẫn giữ bộ lọc để sửa. Có trạng thái tải, lỗi/thử lại, và chuyển đăng nhập khi API trả 401.

Frontend yêu cầu `availableSubjects` là mảng chuỗi cho cả hai báo cáo và số đếm `incorrectCount`, `unansweredCount` là số nguyên không âm cho thống kê. Phản hồi backend cũ thiếu các trường mới hiển thị báo cáo tạm chưa khả dụng, không trình bày số liệu bỏ qua bộ lọc hoặc NaN. Triển khai backend tương thích trước hoặc cùng frontend; rollback backend cần đi cùng frontend tương ứng. Xác minh review và ảnh runtime: [account-statistics-review](evidence/account-statistics-review/README.md).

## Kiểm chứng và giới hạn

- Local: build/typecheck frontend, API demo 1/1; backend 46 ca, 4 ca MySQL concurrency bỏ qua. Test mới kiểm tra UTC+7 (cả phần giây tại ranh giới), bộ lọc kết hợp, wildcard tìm kiếm, phân trang, điểm 0, chưa có bài, hết giờ và nộp lặp. Các test quyền chéo tài khoản/khách hiện có tiếp tục chạy.
- `scripts/account_ui_acceptance.py`: chạy bản build thật với **API fixture tổng hợp** trên loopback; không tạo phiên hoặc sửa DB ứng dụng. Kiểm tra bộ lọc/rỗng, tìm kiếm bằng Enter từ trang 2, lỗi/thử lại, API 401 giữa phiên; 1440×1000, 1280×900 và 390×844 không tràn ngang trang. Đây không phải kiểm chứng Google hoặc web/API/MySQL liền mạch.
- Chuẩn bị từ root: `uv sync --locked`; trong `frontend/` chạy `npm ci`, `npx --no-install agent-browser install`, `npm run build`, rồi từ root chạy `uv run --locked python scripts/account_ui_acceptance.py`. Trên Linux cần thư viện hệ thống cho browser, dùng `npx --no-install agent-browser install --with-deps` từ `frontend/`, như CI (có thể cần quyền quản trị). `npm ci` chỉ cài CLI, không thay bước cài browser. Xem thêm [điều kiện chạy nghiệm thu](acceptance.md#chạy-e2e-khách). CI chạy thêm bộ UI này sau E2E khách/MySQL có sẵn và tải ảnh/JSON lên artifact.
- Snapshot kiểm thử 18/12/2026: MySQL local chưa chạy trong lượt đầu; kết quả MySQL/CI cuối phải đọc trên HEAD của PR. Chưa có OAuth client thật nên chưa nghiệm thu Google, chuyển thiết bị hoặc quy trình nộp bài tài khoản qua browser với Google thật.
- Thống kê còn tổng hợp JSON kết quả trong bộ nhớ sau lọc; chưa có thử tải tài khoản nhiều nghìn lượt. Chưa thêm chỉ mục JSON hoặc bảng tổng hợp trước khi có số đo.
- Chưa thêm phân tích chủ đề/kỹ năng, mục tiêu, chuỗi ngày học hoặc dự đoán điểm.

## Rà soát nhánh đầu lượt 18/12/2026

GitHub xác nhận #1–#15 đã merge; chỉ #16 Oracle còn mở trước lượt thống kê. Remote chỉ có main, develop và codex/oracle-deployment; các nhánh nguồn merged không còn. Giữ nhánh Oracle vì PR đang mở, không có nhánh remote merged cần xóa. Các nhánh local cũ giữ nguyên, một số đang được worktree khác sử dụng. PR thống kê tách từ develop, độc lập #16; không merge hoặc triển khai trong lượt này.


## Tiếp tục áp dụng thiết kế — 19/12/2026

Giao diện đã dùng KPI card riêng và biểu đồ/phân bố hai cột ở PC, một cột ở mobile; lịch sử mobile dùng card, giữ 20 lượt/trang và quyền xem lại bài. Search và bộ lọc không đổi API. Placeholder có role status, không giả dữ liệu khi tải. API 401 hiển thị thông báo hết phiên; modal Google giữ đích Lịch sử/Tiến bộ bằng allowlist hiện có.

Build/typecheck, API demo và bộ QA UI mở rộng đã đạt local; bổ sung giữ request để chụp loading, kiểm tra ô tìm mobile đủ rộng và returnTo của modal. Ảnh thật với API fixture: `evidence/account-statistics-applied/`. Google thật là luồng kiểm chứng riêng bằng tài khoản người dùng tự đăng nhập trên MySQL QA; không ghép với kết quả fixture. Figma vẫn bị quota MCP chặn trong lần kiểm tra lại, chưa có node mới.


## Kết quả Google local — 19/12/2026

Đã nghiệm thu một phiên Google thật trên MySQL QA: người dùng tự đăng nhập/nộp bài, agent kiểm tra lịch sử, thống kê, bộ lọc 7 ngày, reload, xem lại lời giải và đăng xuất; sau logout bài cũ trả 404, lịch sử chuyển login. [Bằng chứng đã loại thông tin tài khoản](evidence/google-statistics-local/README.md). Lỗi ban đầu do giờ máy chậm, xác minh ID token trả ImmatureSignatureError; sau khi người dùng cho phép khởi động Windows Time và giờ đã khớp nguồn NTP, sign-in thành công. Giữ nguyên chính sách xác minh token.

Chưa nghiệm thu hai tài khoản Google thật, đổi thiết bị, hủy consent hoặc production/HTTPS. Đây là nghiệm thu local có người dùng thực hiện bước Google, khác bộ UI fixture và CI tự động. Figma vẫn bị quota chặn.
