# Nhịp học: dữ liệu và tích hợp

Tích hợp tiếp frontend PR #32 (đã merge vào develop tại `96d5202`). Nhịp học dùng FastAPI/SQLAlchemy/MySQL hiện có; luồng khách vẫn làm/nộp/xem kết quả không cần đăng nhập. Duet chỉ hiển thị “Sắp ra mắt”.

## Quy tắc sản phẩm

- Ngày theo UTC+7, tuần thứ Hai–Chủ nhật. Ngày học có ít nhất một lượt hoàn thành hợp lệ. Đáp án sai vẫn hợp lệ; nộp rỗng không hợp lệ.
- Server chấm và xác nhận trong cùng giao dịch có khóa lượt làm: có ít nhất một đáp án thuộc lựa chọn của đề bất biến, lượt gắn với tài khoản và đã được bật ghi nhận Nhịp học. Nộp lặp không tạo thêm bài/ngày học. Hết hạn có đáp án hợp lệ cũng được tính tại hạn nộp, không theo giờ worker chạy.
- Lượt tạo mới cho tài khoản có `rhythm_eligible_since`. Lượt cũ đang còn hạn chỉ được bật từ heartbeat đầu sau nâng cấp; lượt cũ đã kết thúc hoặc hết hạn trước nâng cấp không được xác nhận hồi tố. Không sửa snapshot kết quả cũ; không chuyển bài khách sang tài khoản.
- Streak hiện tại tính lùi từ hôm nay nếu có bài hợp lệ, nếu không thì từ hôm qua; giữ chuỗi đến hết hôm nay. Kỷ lục tính trên toàn bộ ngày hoàn thành đã xác nhận, kể cả xuyên năm; không mất khi chuỗi đứt.
- Bốn thẻ giữ phạm vi FE #32: ngày học tuần hiện tại, số bài hợp lệ của khoảng chọn, streak hiện tại, tổng thời gian chủ động của khoảng chọn. Chọn năm không thay streak/kỷ lục hoặc lịch tuần hiện tại.
- Heatmap: 0 giây xám; >0 đến <900 giây mức 1 (kể cả dưới một phút), 900–<1800 mức 2, 1800–<3600 mức 3, ≥3600 mức 4. Dưới 60 giây hiển thị `<1 phút`. Current từ hôm nay UTC+7 lùi một năm theo lịch, gồm hai mốc; 29/2 chặn về 28/2 năm trước. Chọn năm chỉ 01/01–31/12 năm đó. Cả desktop/mobile giữ đủ ô theo từng tháng trong vùng cuộn ngang, kể cả dữ liệu rỗng và ngày tương lai; năm nhuận có 29/2. Current đọc hai năm qua API hiện có, hợp nhất theo ngày; không bổ sung endpoint hoặc ghi dữ liệu.
- Chi tiết ngày gồm giây chủ động và bài có hoạt động/hoàn thành trong ngày. Bài còn mở xuất hiện với 0 giây trước tương tác, không làm tăng thời gian/ngày học. Trạng thái `in-progress` trên ngày lịch sử là trạng thái tại ngày đó; không chuyển toàn bộ ngày trước thành hoàn thành khi bài được nộp sau nửa đêm. `ended` biểu diễn bài đã kết thúc nhưng ngày đó không có hoàn thành được xác nhận.

## Đo thời gian chủ động

Chỉ bật hook tại màn hình bài luyện của tài khoản, trước khi nộp. Không có hook ở thư viện, kết quả hoặc trang Nhịp học. Khách không gửi heartbeat.

1. Cần tương tác thật (`Event.isTrusted`) bằng bàn phím, con trỏ, cuộn hoặc chạm trong tab có focus và hiển thị. Mở trang đơn thuần không bắt đầu đo. `performance.now()` đo khoảng thời gian, không dùng giờ thiết bị để chọn ngày.
2. Idle sau **60 giây** không tương tác. Mỗi **5 giây** gửi phần hoạt động từ lần lấy mẫu trước; cắt phần đuôi idle chính xác, kể cả qua nửa đêm. Tab ẩn, blur, offline, rời trang, nộp bài hoặc hết hạn dừng đo. Gói cuối gửi best effort bằng keepalive; nộp bài chờ flush hữu hạn trước khi chấm, lỗi đo không chặn nộp.
3. Server khóa dòng User, Attempt, Lease rồi Time theo cùng thứ tự. MySQL locking read đọc dữ liệu hiện tại cả khi xác thực đã mở snapshot REPEATABLE READ. Một tài khoản chỉ có một lease, kể cả nhiều lượt/bộ xử lý khác nhau. Tab khác nhận `busy`, thử lại khi tương tác. Lease bỏ dở hết hiệu lực sau **30 giây**; release cho phép tab mới nhận ngay. Stream đã release được FE thay UUID khi tiếp tục.
4. `stream` + `sequence` tăng dần: gói trùng/cũ không ghi thêm. Gói đầu nhận lease chỉ đặt baseline (0 giây). Gói tiếp chỉ ghi tối đa phần client đo và khoảng server nhận giữa hai gói, trần **15 giây**. Hai gói đến cùng thời điểm không nhân đôi thời gian. Mỗi attempt/ngày chỉ có một dòng cộng dồn. Lưu tombstone `study_streams` để stream bị thay/release không nhận lease lại qua gói trễ, kể cả khi lease hiện tại đã đổi.
5. Mất mạng, timeout 4 giây, timer bị treo hoặc khoảng nhận >15 giây: bỏ khoảng chưa xác nhận, không hàng đợi offline, không replay/cộng bù từ `elapsedSeconds`. Nếu server đã commit mà mất ACK, sequence mới vẫn không thể ghi vượt khoảng nhận mới. Có thể mất một đoạn ngắn trước khi tải trang đầu/đóng đột ngột; không suy đoán đoạn thiếu.
6. Khoảng được chấp nhận kết thúc tại giờ nhận server trừ đuôi idle client báo; tách tại từng mốc 00:00 UTC+7 rồi lưu giây dạng số thực. Phân bổ theo thời gian server nhận, không nhận ngày hoặc timestamp thiết bị do client tùy chọn. Độ trễ mạng có thể dịch mốc đo theo thời điểm nhận; đây là telemetry hoạt động, không phải chứng minh chống gian lận. Server vẫn là nguồn thẩm quyền cho quyền sở hữu, hạn bài, giới hạn thời gian, tính duy nhất và hoàn thành hợp lệ.

Không lưu thao tác phím/nội dung con trỏ hoặc đáp án trong telemetry. API không trả đáp án đề qua Nhịp học.

## API

`GET /api/me/study-rhythm?year=2026`: cookie tài khoản bắt buộc; năm mặc định là hiện tại UTC+7, cho phép 1970 đến năm hiện tại. User/admin chỉ nhận dữ liệu của mình; không có tham số user ID.

```json
{
  "source": "server", "today": "2026-12-22", "year": 2026,
  "availableYears": [2026],
  "summary": {"weekStart":"2026-12-21", "weekDays":["2026-12-21","2026-12-22","2026-12-23","2026-12-24","2026-12-25","2026-12-26","2026-12-27"], "learned":1, "streak":1, "best":1},
  "policy": {"idleSeconds":60,"heartbeatSeconds":5,"maxGapSeconds":15,"leaseSeconds":30},
  "days": [{"date":"2026-12-22", "activities":[{"id":"attempt-uuid", "title":"Tên bài", "activeSeconds":0.5,"status":"completed","validCompletion":true}]}]
}
```

`days` trả năm chọn và tuần hiện tại để lịch tuần luôn đầy đủ khi chọn năm cũ; không có ngày rỗng. `summary` lấy toàn bộ lịch sử hoàn thành đã xác nhận, không suy từ riêng năm được tải. `availableYears` gồm năm hiện tại và năm có thời gian/hoàn thành; số liệu cũ chưa đo không được điền giả.

`POST /api/attempts/{id}/study-heartbeat`:

```json
{"stream":"canonical-lowercase-uuid", "sequence":1, "activeSeconds":4.5,"inactiveSeconds":0.5,"release":false}
```

`stream` thực tế phải là UUID chuẩn 36 ký tự; ví dụ trên mô tả ý nghĩa. `sequence` số nguyên 0–2.000.000.000; số giây hữu hạn 0–15. Không nhận trường lạ. Phản hồi `accepted`, `creditedSeconds`, tùy trường hợp `reason` = `busy`, `duplicate`, `ended`. 401 khi thiếu/hết phiên, 404 nếu không sở hữu lượt (kể cả admin), 409 nếu tái dùng stream cho lượt khác, 422 với dữ liệu sai. Bảo vệ origin/cache dùng middleware hiện có. Lượt đã nộp/hết hạn nhận 0 giây.

## Migration và vận hành

Dừng API/worker phiên bản cũ; backup theo quy trình hiện có; cấu hình DATABASE_URL MySQL đúng môi trường, chạy `uv run --locked python -m backend.app.cli migrate` rồi khởi động API/worker mới và frontend tương thích. Không chạy nâng cấp production từ nhiệm vụ này. `init-db`/`create_all` không bổ sung cột vào bảng cũ.

Migration lặp an toàn: thêm `attempts.rhythm_completed_at` và `rhythm_eligible_since` nullable; tạo `study_leases`, `study_streams` và `study_times`. Không UPDATE/backfill, không xóa dữ liệu, không đổi result/answers. MySQL DDL tự commit: nếu gián đoạn chạy lại migrate với ứng dụng dừng. Rollback mã giữ nguyên bảng/cột bổ sung; không dùng rollback phá dữ liệu. Lease không FK đến attempt vì chỉ là trạng thái điều phối tạm theo user; ledger có FK đến attempt, chỉ được ghi cho bài tài khoản (không ảnh hưởng cleanup khách).

## Kiểm chứng

`backend/tests/test_study_rhythm.py` kiểm tra quyền user/admin/khách/hết phiên; nộp rỗng/lặp; lượt cũ; UTC+7/nửa đêm/idle đuôi; streak xuyên năm/kỷ lục; lease, mất mạng, heartbeat trùng/thứ tự và cạnh tranh thực trên MySQL. Test migration dùng schema legacy và chạy nâng cấp hai lần. MySQL QA riêng dùng cấu hình local, không log URL kết nối.

Frontend: `npm run build`, `npm run test:coverage`; logic thời gian và ngưỡng màu ở Node, browser runner `python scripts/study_rhythm_ui_acceptance.py` chạy React thật với API fixture có banner TEST UI, không tạo phiên Google hay ghi DB. Browser xác minh bốn thẻ, lịch, phím, Current/năm, lỗi/rỗng/hết phiên và hook hoạt động bằng sự kiện thật; idle dùng đồng hồ monotonic QA tăng 61 giây. CI hiện có chạy cùng runner và upload ảnh. OAuth thật và cảm ứng thiết bị vật lý vẫn cần nghiệm thu riêng; không gọi API fixture là E2E tài khoản thật.
