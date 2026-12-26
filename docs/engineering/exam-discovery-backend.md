# Backend khám phá đề

Thiết kế và triển khai ngày 26/12/2026, trên nền đã merge giao diện PR #41 và SQLite tạm thời PR #40. FastAPI 0.141.1, SQLAlchemy 2.0.55, Python 3.12; hỗ trợ cả SQLite và MySQL theo runtime hiện có. Không thêm dependency, worker hoặc cache dịch vụ. Chưa áp migration hay thay dữ liệu production.

## API đã triển khai

| Endpoint | Quyền và contract |
| --- | --- |
| GET `/api/exams/popular?period=day\|week\|all` | Công khai, mặc định `day`. `{period, timezone, periodStart, periodEnd, generatedAt, items:[{exam, attemptCount}]}`. Tối đa 5 đề, count nguyên dương. |
| GET `/api/me/recent-exams?limit=20` | Phiên tài khoản còn hiệu lực. `{items:[{exam, lastViewedAt}]}`. Limit 1–20, mới xem nhất trước, hòa mốc dùng exam ID. |
| POST `/api/me/recent-exams/{examId}` | Phiên tài khoản và Origin đúng `APP_ORIGIN`, không nhận user ID/thời gian từ client làm nguồn thẩm quyền. `{saved:true}`. Đề phải tồn tại trong bảng phiên bản đã xuất bản. |
| GET `/api/me/in-progress-attempts?limit=20` | Phiên tài khoản. `{serverNow, items:[{id, exam, answeredCount, questionCount, endsAt}]}`. Limit 1–20, hạn gần nhất trước, hòa dùng attempt ID. |

Payload khớp `frontend/src/features/exam-discovery/api.ts` và validator React hiện có; không sửa giao diện hoặc cơ chế đăng nhập. Router tĩnh `/exams/popular` được đăng ký trước `/exams/{exam_id}`. Lỗi 401 cho phiên thiếu/hết hạn, 403 cho nguồn POST sai/thiếu, 404 cho đề không có, 422 cho period/limit/ID không hợp lệ. Các response giữ `Cache-Control: no-store` của middleware, không cache chung dữ liệu cá nhân.

Chỉ trả summary qua `public_exam`: không có câu hỏi, đáp án đúng, lựa chọn đã trả lời, lời giải, user ID hoặc hash phiên. API đề/lượt/kết quả hiện có vẫn là nơi kiểm quyền và mở đáp án sau nộp.

## Lưu dữ liệu và truy vấn

| Thành phần | Vai trò và ràng buộc |
| --- | --- |
| `recent_exam_views` | PK `(user_id, exam_id)`, FK user, `last_viewed_at` epoch UTC Float(53); index `(user_id, last_viewed_at, exam_id)`. Mỗi user tối đa 20 đề qua service. |
| `archived_exam_starts` | PK `(exam_id, day)`, `starts` BigInteger >0; `day` là ISO ngày Việt Nam. Index `(day, exam_id)`. Không giữ định danh người làm/phiên hoặc nội dung bài. |
| `attempts` hiện có | Thêm index `(user_id, ends_at, id)` cho bài dở và `(started_at, version_id)` cho thống kê theo kỳ. Không thêm cột, không sửa snapshot kết quả. |

Exam ID là khóa logic qua các phiên bản, không phải PK của `exam_versions`, nên view/archive không gắn FK sai vào một version cụ thể. Mọi `ExamVersion` hiện có đều đã qua importer xuất bản; chưa có cờ gỡ xuất bản riêng. Recent/phổ biến chỉ hiển thị khi còn phiên bản trong danh mục và dùng summary mới nhất. Bài dở giữ đúng version lúc tạo lượt.

Ghi xem khóa hàng `User`, đọc/ghi view bằng locking read, flush rồi giữ 20 khóa mới nhất của đúng user. Parent lock tránh race khi hai tab cùng tạo hàng đầu tiên; locking read tránh snapshot cũ dưới MySQL REPEATABLE READ. SQLite giữ BEGIN IMMEDIATE hiện hành. Request lặp chỉ upsert, không sinh bản ghi trùng; mốc clock lùi không làm timestamp cũ giảm. GET recent không ghi dữ liệu và không tạo lịch sử cho khách.

Bài dở chỉ gồm `user_id` từ phiên server, `result IS NULL` và `ends_at > serverNow`. Server lấy giới hạn trước khi tải JSON của tối đa 20 lượt. GET này không tạo/ghép lượt khách và không chấm bài; worker hết hạn/API mở lượt hiện hành tiếp tục xử lý kết thúc. Nhấp Tiếp tục dùng attempt ID cũ và vẫn qua kiểm quyền ở API lượt làm.

## Cách tính đề phổ biến

Lượt làm là một `Attempt` tạo thành công, gồm khách/tài khoản, đã nộp hoặc còn làm. Mỗi row tính một lần. Xem đề, đổi đáp án, tải lại hoặc nộp lặp không làm tăng số lượt. POST tạo hai attempt khác nhau vẫn là hai lượt; không phải số người duy nhất.

Ngày từ 00:00 Việt Nam đến đầu ngày tiếp theo; tuần từ thứ Hai đến thứ Hai tiếp theo. Query dùng khoảng `[start,end)`, đồng thời loại row có started_at sau thời điểm thống kê. `periodStart/End` là ranh giới lịch UTC ISO, timezone trả `Asia/Ho_Chi_Minh`; `all` có hai mốc null. Sắp count giảm dần, hòa exam ID tăng dần; bỏ đề 0 lượt.

Một câu SQL hợp nhất (`UNION ALL` rồi `SUM`) số row `attempts` đang giữ với số đã lưu trong `archived_exam_starts`, nhóm theo exam ID, nối latest version và lấy top 5. Không tải toàn bộ JSON lượt làm về Python. Dữ liệu cũ đang còn trong `attempts` được tính ngay, không cần backfill counter.

Khi `cleanup-guests --apply` xóa lượt đã đủ điều kiện retention, transaction đang khóa row sẽ cộng 1 vào bucket ngày bắt đầu của đề rồi xóa row. Dùng upsert nguyên tử của từng dialect; archive và delete commit/rollback cùng nhau. Vì vậy tổng `retained + archived` giữ nguyên qua TTL, lặp cleanup không cộng đôi. Dry-run không ghi archive. API phổ biến đọc hai nguồn trong cùng câu lệnh/snapshot, không thấy trạng thái giữa archive và delete. Bucket không tham chiếu attempt đã xóa và không chứa dữ liệu người làm.

Các lượt đã bị xóa trước phiên bản này hoặc bị xóa trực tiếp bằng SQL không thể khôi phục số đếm. Không dựng số liệu thiếu. Khi rollback về mã cũ cần dừng lịch cleanup cũ vì nó chưa lưu bucket. Thống kê `all` vẫn tổng hợp trên toàn bộ row/bucket còn lưu; chưa benchmark tải lớn hoặc làm kho tổng hợp riêng.

## Migration và rollout

1. Review/merge PR theo quy trình; backup bằng công cụ vận hành được phép trước khi nâng schema.
2. Dừng API và tác vụ cleanup/worker trong cửa sổ bảo trì. Dùng `python -m backend.app.cli migrate` với cấu hình DB môi trường đích đã được cấp quyền. Không chạy lệnh này trên production chỉ từ yêu cầu tạo PR.
3. Runner thêm hai bảng và hai index vào `attempts` sau các bước nâng pre-auth có sẵn. Có thể chạy lại, không xóa hoặc backfill dữ liệu người dùng. `init-db` không thay thế nâng index trên bảng đã tồn tại.
4. Readiness kiểm toàn bộ bảng/cột metadata; API mới không được coi sẵn sàng nếu schema thiếu. Kiểm GET công khai, thử tài khoản hợp lệ và kiểm Origin/quyền trước mở traffic. Giữ quy trình giữ version/guest không bị buộc đăng nhập.
5. Công cụ chuyển snapshot MySQL → SQLite dùng metadata mới và tự giữ hai bảng/index; nguồn cũ thiếu bảng mới được tạo rỗng. Vì thống kê lấy row hiện có nên không cần sửa công cụ transfer hoặc đánh dấu từng attempt đã đếm.

## Kiểm chứng

`backend/tests/test_exam_discovery.py`: 18 test mới, chạy cùng cấu hình `TEST_DATABASE_URL` của suite. Bao gồm quyền/hết phiên/Origin, cap và race nhiều tab, timezone đầu ngày/thứ Hai/đổi năm/29-2, limit, top 5/hòa hạng/gộp version, không lộ đáp án, nộp lặp, retention/dry-run/rollback/cleanup đồng thời và migration lặp/legacy. Hai fixture migration cũ được bổ sung cột schema lượt làm thật để kiểm index mới; giữ nguyên assertion bảo toàn dữ liệu.

`python scripts/discovery_acceptance.py` chạy FastAPI thật với file SQLite QA mới, React/Vite proxy loopback và agent-browser. Tạo 9 lượt bằng HTTP trên 3 đề tự biên soạn, kiểm cả 3 kỳ trả 4/3/2, API cá nhân khách trả 401, focus/bàn phím và ảnh 1440/390. Không giả lập API hoặc tạo phiên Google trong browser. Script đã thêm vào CI backend sau bước chuẩn bị browser; ảnh/JSON được lưu vào acceptance artifact. Database QA ở `artifacts/`, không ghi Git.

MySQL row lock/upsert/transfer được suite kiểm tra trong CI MySQL 8.0.46; kết quả local SQLite không thay bằng chứng MySQL. Chưa nghiệm thu Google thật, migration/traffic production hoặc tải lớn. Bàn giao DOCX và PR Artifact ghi đúng revision và trạng thái các phần này.
