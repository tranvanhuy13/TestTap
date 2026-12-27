# Backend quản trị thành viên và kết quả

Thay đổi sau PR #49/#51: các endpoint trong contract FE đã có trên FastAPI và dùng SQLAlchemy/database ứng dụng. Không dùng dữ liệu mẫu hoặc adapter RAM trong sản phẩm. Nhánh `feature/admin-management-api` từ develop `7c7a078`; chưa deploy, migrate database thật hoặc nghiệm thu Google thật trong lượt này.

## API và dữ liệu

- `GET /api/admin/users`: `q`, `status=active|locked`, `sort=recent|score|name`, offset không âm, limit 1–100. Tìm kiếm tên/email/mã bằng tham số bind, escape `%/_`; phân trang SQL với ID làm thứ tự phụ ổn định. Summary toàn hệ thống, total sau lọc.
- `GET /api/admin/users/{id}`: hồ sơ, thống kê từ kết quả đã lưu, tối đa 10 lượt gần nhất của đúng tài khoản.
- `GET /api/admin/attempts`: tìm thành viên/đề/mã, lọc userId và `in_progress|submitted|expired`, sắp xếp/phân trang SQL. Chỉ lượt gắn tài khoản, không liệt kê khách.
- `GET /api/admin/attempts/{id}`: snapshot kết quả của phiên bản đề gốc; không chấm lại và không sửa đáp án. Chưa có snapshot thì `result=null`, score/count/time kết thúc null; không trả nội dung đáp án. Đọc admin không tự chốt bài hết hạn; API làm bài/worker hiện có tiếp tục chịu trách nhiệm chốt.
- `PATCH /api/admin/users/{id}/status`: body `{status, expectedStatus, reason}`; lý do được trim rồi validate 10–500 ký tự, không nhận trường dư. Yêu cầu Origin đúng APP_ORIGIN và chống cross-site hiện có. Không khóa/mở khóa chính admin hoặc bất kỳ tài khoản đang có role admin từ allowlist Google phía server.
- `GET /api/admin/audit`: nhật ký đọc, phân trang và sắp xếp mới nhất trước. Không có API sửa hoặc xóa nhật ký.

Mỗi endpoint xác minh phiên và quyền admin; không tin role qua header/body. Tất cả response no-store. Rate limit admin hiện có mở rộng cho nhóm `/api/admin/`.

Hai bảng bổ sung: `user_controls` (khóa tài khoản, thời điểm tạo/đăng nhập đã biết) và `admin_audit` (người thực hiện/đích/hành động/lý do/thời gian). Nhật ký lưu snapshot tên và ID, không cookie/token/email Google hoặc đáp án. Không hard-delete user từ UI. Chính sách lưu trữ nhật ký dài hạn cần quyết định riêng.

Tài khoản cũ chưa có ngày tạo sẽ trả `joinedAt=null`, FE ghi rõ chưa được ghi nhận; không gán ngày migration thành ngày tham gia giả. `lastActiveAt` là lần đăng nhập/lượt bắt đầu bài gần nhất đã ghi nhận, không phải trạng thái online. FE cũng tôn trọng `isCorrect/correctOptions` của kết quả để thể hiện trường hợp nhiều đáp án được công nhận.

## Khóa tài khoản và cạnh tranh cập nhật

Thao tác lấy khóa hàng User của đích, so sánh expectedStatus; nếu trạng thái đã khác hoặc không có chuyển đổi thì trả 409. Thay trạng thái, thu hồi toàn bộ AuthSession của thành viên khi khóa và ghi nhật ký trong cùng giao dịch. Không cập nhật lạc quan ở FE. OAuth callback dùng cùng khóa hàng User; tài khoản đã khóa không nhận phiên Google mới. Kiểm tra phiên hiện có cũng từ chối trạng thái khóa, kể cả nếu có session cũ còn lại.

Mở khóa không phục hồi phiên đã thu hồi; thành viên đăng nhập lại. Lượt đã làm không bị xóa/chấm lại. Bài đang làm vẫn giữ hạn server; worker có thể kết thúc bài theo quy trình sẵn có khi tài khoản bị khóa. Khách vẫn làm bài mà không cần tài khoản; khóa không được dùng làm cơ chế chặn mọi truy cập ẩn danh.

## Migration và tích hợp gateway

Chạy migration hiện hành `app.migrations.migrate` bằng quy trình ops khi ứng dụng dừng trước khi đưa mã mới vào phục vụ. `Base.metadata.create_all` tạo hai bảng mới theo cách additive/repeatable, không thêm cột vào bảng users cũ hoặc backfill ngày không rõ. Đây là mã chuẩn bị; chưa chạy trên dữ liệu thật. Readiness kiểm tra cả hai bảng mới nên schema chưa migrate không được coi là sẵn sàng.

Vercel proxy cho phép đúng API users, users/{id}, users/{id}/status, attempts, attempts/{id}, audit. Không mở route admin khác như đổi role/xóa dữ liệu. Hai cấu hình gateway VPS bổ sung namespace tương ứng sau kiểm tra gateway token; token vẫn bị bỏ trước khi tới backend. FastAPI tiếp tục kiểm tra cookie admin, Origin và trạng thái tài khoản. Chế độ không có DB tiếp tục báo 503, không giả dữ liệu. Không thay DNS, TLS, secret hoặc triển khai VPS/OCI trong lượt này.

## Kiểm chứng

- Bộ backend trước bổ sung case cuối: 188 test, 177 pass, 11 skip MySQL; các test mới kiểm tra quyền, validate, không lộ đáp án, kết quả bất biến, khóa/thu hồi phiên/nhật ký/409, tự khóa/admin, và khóa đăng nhập Google. Sau đó bổ sung lọc hết giờ/điểm 0 và concurrent lock MySQL vào suite mặc định.
- Build/typecheck và 26 test FE đạt; 7 test public proxy đạt. Kiểm tra Caddy và gateway/container chạy trong CI; không coi unit test thay bằng chứng gateway thật.
- `scripts/admin_management_acceptance.py`: FE build + FastAPI + SQLAlchemy thật trên dữ liệu QA riêng, không mock response API. Local đạt 5 nhóm trên SQLite QA: danh sách/hồ sơ, mutation/thu hồi session, nhật ký/kết quả và mobile 390px. CI MySQL job chạy cùng script với TEST_DATABASE_URL QA riêng và lưu ảnh/báo cáo.
- MySQL concurrency, migration tương thích, API thật trên cloud, Google thật, backup/restore và vận hành production chưa được kết luận từ local; đọc kết quả CI HEAD mới và nghiệm thu riêng trước deploy.

Test dùng dữ liệu tổng hợp và dọn chỉ các ID do test tạo. Script tích hợp có route seed cookie `/__qa/start` chỉ trong process QA loopback; route này không có trong application sản phẩm hoặc cấu hình deploy.
