# FE quản trị thành viên và kết quả bài làm

Thực hiện ngày 26/12/2026 theo yêu cầu triển khai FE từ [prototype đã duyệt](../design/admin-members/README.md). Mã mới chưa commit, dựa trên workspace revision `cdcffb3` có các thay đổi khác từ trước. Không triển khai production hoặc tạo PR trong lượt này.

## Hành vi đã triển khai

- Mục **Quản trị** ở thanh điều hướng chính chỉ xuất hiện với tài khoản có `role=admin` từ `/api/auth/me`. Khu vực riêng có thanh điều hướng **Thành viên / Kết quả bài làm / Nhật ký quản trị / Crawl dữ liệu**.
- Route React: `/admin/members`, `/admin/results`, `/admin/activity`; `/admin` chuyển tới thành viên. Khách được chuyển tới đăng nhập, tài khoản thường thấy trạng thái thiếu quyền. Guard FE không thay thế quyền trên API.
- Danh sách có tìm kiếm khi nhấn Tìm/Enter, trạng thái, sắp xếp, phân trang server 8 dòng/trang; bộ lọc và offset ở URL. Hồ sơ liên kết tới kết quả và lọc tất cả bài của một thành viên. Desktop dùng bảng, mobile dùng card.
- Kết quả đã kết thúc hiển thị số câu, điểm, thời gian, ngữ cảnh, lựa chọn, đáp án và giải thích theo bản kết quả server. Lọc tất cả/sai/bỏ trống. Bài đang làm không có điểm/đáp án/lời giải trong UI; response sai contract bị chặn hiển thị.
- Khóa/mở khóa cần lý do sau trim từ 10 đến 500 ký tự, chặn thao tác với admin/tài khoản hiện tại. Chỉ báo thành công sau response xác nhận ID và trạng thái mong đợi; tải lại hồ sơ và danh sách. Lỗi ghi giữ nguyên dialog và hiển thị lỗi. Đóng khi đang gửi hủy request phía client nhưng không đảm bảo server chưa thực hiện; UI hướng dẫn mở lại hồ sơ trước khi thử tiếp.
- Xuất CSV **chỉ trang hiện tại**, đúng tập đang hiển thị; có BOM UTF-8, escape dấu nháy và ngăn giá trị công thức spreadsheet. Không tuyên bố xuất toàn bộ dữ liệu.
- Dữ liệu quản trị không cache chung, không dùng localStorage; query có AbortController và key theo route/bộ lọc, bỏ kết quả cũ sau hủy/đổi tài khoản. Admin được lazy-load thành chunk riêng.
- Có tải/rỗng/lỗi/404 chưa khả dụng/403 thiếu quyền/401 hết phiên. Không fallback sang fixture trong ứng dụng sản phẩm.

Sau PR #51, các trang admin dùng chung khung React; Crawl nhúng workspace backend qua API được bảo vệ. Dev proxy chỉ chuyển `/api` tới backend, không chuyển các route React `/admin/*`.

## Sửa lỗi mục đang chọn khi đăng nhập

Trước đây `NavLink` chỉ so pathname, nên `/history` hoặc `/progress` chuyển sang `/login?next=...` sẽ mất class `active`. Header hiện lấy đích từ `next` qua allowlist đường dẫn nội bộ; mục tương ứng giữ chữ xanh `#0b6b50`, gạch dưới 3 px và `aria-current=page`. Có animation ngắn; tắt với `prefers-reduced-motion`. Trang đăng nhập chung không tự chọn một tab nội dung.

Frontend và backend cùng chấp nhận chính xác ba đích admin mới sau OAuth. Thay đổi backend chỉ bổ sung allowlist điều hướng bằng `app/navigation.py`; không cấp quyền admin, không thêm API dữ liệu hay thay xác minh Google. Redirect ngoài/đường dẫn lạ vẫn về `/`.

## Contract backend

Các API dưới đây được triển khai trong lượt BE tiếp theo; xem [backend quản trị](admin-management-api.md) về migration, quyền và giới hạn nghiệm thu. Phần mô tả trạng thái “chờ backend” ở snapshot FE trước là lịch sử. Kiểu chi tiết tại `frontend/src/features/admin/types.ts`; joinedAt có thể null với tài khoản cũ không ghi nhận ngày tạo.

| Method / URL | Response FE chờ |
| --- | --- |
| `GET /api/admin/users` | `MembersPage`: `{items: Member[], total, offset, limit, summary: {total, active, withoutAttempts, locked}}` |
| `GET /api/admin/users/{id}` | `{member: Member, recentAttempts: AdminAttempt[]}`; các lượt đúng chủ sở hữu, tối đa 10 lượt, mới nhất trước |
| `PATCH /api/admin/users/{id}/status` | Body `{status: "active" | "locked", expectedStatus, reason}`; response `{member}` sau khi ghi DB và nhật ký thành công |
| `GET /api/admin/attempts` | `AttemptsPage`: `{items: AdminAttempt[], total, offset, limit, summary: {total, completed, averageScore, inProgress}}` |
| `GET /api/admin/attempts/{id}` | `{attempt: AdminAttempt, result: Result | null}`; dùng `Result` hiện có, đúng ID và phiên bản; `result=null` khi đang làm |
| `GET /api/admin/audit` | `{items: AuditEntry[], total, offset, limit}`, mới nhất trước |

Query danh sách: `q` (tối đa 200 ký tự), `status`, `sort=recent|score|name`, `offset` (không âm), `limit=8`. Kết quả có thêm `userId` khi lọc theo thành viên. Nhật ký chỉ dùng offset/limit; FE hiện gửi thêm các query rỗng chung, backend có thể bỏ qua. `total` là tổng sau lọc; `summary` là số liệu toàn hệ thống và phải được kiểm tra quyền như danh sách. Các trường hợp không có bài dùng `null` cho điểm; không dùng `0` thay chưa có dữ liệu. Thống kê chỉ tính lượt `submitted|expired`, không tính `in_progress`.

`Member`: id/name/email/role, status, joinedAt/lastActiveAt, completedCount/averageScore/bestScore. `AdminAttempt`: id, user tối thiểu id/name/email, exam id/title/subject/version, status `in_progress|submitted|expired`, startedAt/submittedAt/elapsedSeconds, score/correct/incorrect/unanswered (null khi đang làm). Datetime ISO có timezone; FE hiển thị UTC+7. `AuditEntry`: id, actor id/name, target id/name, action `lock_user|unlock_user`, reason, createdAt.

Backend phải kiểm tra quyền trên từng request/tài nguyên, không tin role/status do client tự gửi. Khóa tài khoản cần chính sách phiên, bài đang làm và đăng nhập; lưu trạng thái và nhật ký trong cùng giao dịch. Dùng `expectedStatus` như điều kiện so sánh để trả `409` nếu trạng thái đã đổi; không tự ghi lại thao tác trùng. Chưa cấp quyền cho UI sửa role, sửa điểm hoặc xóa dữ liệu.

Lượt BE bổ sung allowlist chính xác cho API quản trị ở Vercel/VPS gateway, vẫn yêu cầu gateway token và cookie admin do server xác minh. Không tự deploy hoặc đổi DNS; chưa nghiệm thu OAuth/database production. Cấu hình/migration và kiểm chứng xem tài liệu backend quản trị.

## QA local có thể chạy lại

Từ thư mục `frontend` chạy `node scripts/admin-ui-qa.mjs`; mở `http://127.0.0.1:5192`. Server chỉ bind loopback, không gọi API thật; giao diện có banner “QA LOCAL · API và tài khoản tổng hợp”. Vai trò ban đầu là khách. Endpoint `/__qa/control` trong **server QA này** đổi role guest/user/admin, scenario data/slow/empty/error/unavailable/forbidden/expired và writeFailure; không có endpoint này trong app sản phẩm.

Để duyệt admin, mở `http://127.0.0.1:5192/__qa/control?role=admin&scenario=data`, sau đó `/admin/members`. Không dùng cookie/token hoặc thông tin tài khoản thật. `frontend/tests/admin-fixtures.mjs` chỉ được import bởi QA/tests, không nằm trong dependency graph của frontend/src. Tắt server bằng Ctrl+C.

Kiểm tra browser có thể chạy bằng agent-browser session riêng, mở một route admin trong QA rồi nạp `frontend/tests/admin-browser-checks.js` qua `eval --stdin` theo skill host. Script chỉ chấp nhận đúng origin QA local; bắt đầu bằng đặt lại bộ lọc, thực hiện thao tác trên fixture và kiểm tra các trạng thái. Mỗi lần chạy có thể mở khóa một tài khoản mẫu và thêm nhật ký mẫu.

Bằng chứng và kết quả kiểm tra: [admin-members-fe/README.md](evidence/admin-members-fe/README.md). Build/typecheck, test FE và test allowlist Python không thay kiểm thử auth/DB production. Chưa tạo PR, publish PR Artifact hoặc sửa DOCX bàn giao PR.
