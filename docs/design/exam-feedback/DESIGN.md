# Thiết kế tính năng đánh giá trải nghiệm sau nộp bài (Post-Submission Rating & Feedback)

Trạng thái: **thiết kế đề xuất** theo yêu cầu chủ dự án (27/12/2026); chưa triển khai frontend/backend, chưa migration MySQL và chưa triển khai production. Đối chiếu giao diện và mã hiện có tại `frontend/src/pages/Results.tsx`, `frontend/src/styles.css`, `backend/app/main.py` và `backend/app/service.py` ở revision `eef5dc7` (`develop`).

## 1. Mục tiêu và nguyên tắc thiết kế

- Thu thập tín hiệu chất lượng đề thi, lời giải và trải nghiệm làm bài ngay tại thời điểm người học có cảm nhận rõ nhất: **sau khi nộp bài lần đầu tiên trên hệ thống**.
- **Không cản luồng thi và không ép đăng nhập:** Không hiển thị khi đang làm bài, không dùng modal che bảng điểm hoặc danh sách câu hỏi, và cho phép cả **khách chưa đăng nhập** lẫn **người đã đăng nhập** gửi đánh giá.
- **Ưu tiên câu hỏi có lựa chọn sẵn (structured-first) kết hợp nhận xét tùy chọn:** Người học chỉ cần chọn **1–5 sao** và chạm các lựa chọn có sẵn trong form (hoàn thành trong < 10 giây); ô nhận xét ngắn là **tùy chọn**, không bắt buộc gõ chữ.
- **Tôn trọng sự tập trung (anti-fatigue):** Áp dụng cơ chế **cooldown** rõ ràng sau khi gửi hoặc sau khi bỏ qua để không làm phiền người học trong các lượt luyện tập tiếp theo.

## 2. Luồng người dùng và vị trí hiển thị

1. Người dùng (khách hoặc đã đăng nhập) hoàn thành lượt làm bài và được chuyển tới trang **Kết quả và lời giải** (`/results/:attemptId`).
2. Server đánh giá điều kiện hiển thị (`feedbackPrompt.eligible`) dựa trên lịch sử nộp bài và trạng thái cooldown.
3. Khi đủ điều kiện, một **thẻ đánh giá inline** xuất hiện ngay dưới khối tổng kết điểm (`result-summary`) và phía trên khu vực xem lại từng câu (`review-workspace`):
   - Không che điểm số, không che nút `Làm bài tiếp` hoặc `Đăng nhập để dùng lịch sử`, không khóa cuộn trang.
   - Có nút đóng gọn **Để lần sau** (vùng bấm tối thiểu `44×44` CSS px) ngay góc trên bên phải thẻ.
4. **Trạng thái thu gọn ban đầu (Initial):** Hiển thị lời mời ngắn + dãy **5 ngôi sao** + nhãn mô tả mức đánh giá. Khi chưa chọn sao, form giữ chiều cao gọn để không đẩy phần xem lại câu hỏi xuống quá sâu.
5. **Trạng thái mở rộng (Progressive Disclosure):** Ngay khi người dùng chọn từ 1 đến 5 sao, thẻ mở rộng mượt (tôn trọng `prefers-reduced-motion`) hiển thị:
   - **Câu hỏi 1 — Chọn nhanh nhiều mục (checkbox chips, tùy chọn, tối đa 3 lựa chọn)**, nội dung tự điều chỉnh theo nhóm điểm sao:
     - **Nhóm 4–5 sao** (*“Điểm nào bạn hài lòng nhất?”*):
       - `Giao diện làm bài dễ nhìn`
       - `Đồng hồ và chuyển câu mượt`
       - `Lời giải chi tiết, dễ hiểu`
       - `Nội dung đề sát đề THPT`
       - `Không cần đăng nhập vẫn làm được`
     - **Nhóm 1–3 sao** (*“Bạn gặp khó khăn ở điểm nào?”*):
       - `Đề hoặc đáp án có lỗi / khó hiểu`
       - `Lời giải chưa đủ chi tiết`
       - `Giao diện khó thao tác / bị che`
       - `Tải chậm hoặc lỗi kết nối`
       - `Khó tìm đề phù hợp`
   - **Câu hỏi 2 — Lựa chọn đơn (radio, tùy chọn):** *“Bạn có muốn tiếp tục luyện tập trên TestTap không?”*
     - `Chắc chắn có` · `Có thể` · `Chưa rõ` · `Không`
   - **Nhận xét bổ sung (tùy chọn):** Ô văn bản ngắn (tối đa **300 ký tự**, có bộ đếm ký tự) cho phép người dùng ghi chú thêm nếu muốn; có thể bỏ trống hoàn toàn. Có ghi chú nhắc không nhập thông tin cá nhân nhạy cảm.
   - **Hành động:** Nút chính **Gửi đánh giá** (chỉ bật khi đã chọn 1–5 sao) và nút phụ **Để lần sau**.
6. **Sau khi gửi thành công:** Thẻ chuyển sang trạng thái cảm ơn gọn 1 dòng (*“Cảm ơn bạn đã góp ý cho TestTap!”*) kèm thông tin ngắn gọn rằng hệ thống sẽ không hỏi lại trong thời gian cooldown, có nút đóng.
7. **Khi xảy ra lỗi gửi:** Hiển thị thông báo lỗi inline ngay cạnh nút gửi, **giữ nguyên toàn bộ số sao, lựa chọn và nội dung đã nhập** để người dùng bấm **Thử lại** mà không mất thao tác.

## 3. Thang đánh giá 1–5 sao

| Mức sao | Nhãn hiển thị | Nhánh câu hỏi 1 |
| --- | --- | --- |
| 1 sao | Chưa tốt — cần cải thiện nhiều | Khó khăn gặp phải (1–3 sao) |
| 2 sao | Dưới kỳ vọng | Khó khăn gặp phải (1–3 sao) |
| 3 sao | Bình thường | Khó khăn gặp phải (1–3 sao) |
| 4 sao | Tốt, dễ sử dụng | Điểm hài lòng nhất (4–5 sao) |
| 5 sao | Rất hài lòng | Điểm hài lòng nhất (4–5 sao) |

**Quy tắc tương tác và accessibility:**
- Dùng `role="radiogroup"` cho dãy 5 sao (`role="radio"`, `aria-checked`, `aria-label="1 sao — Chưa tốt"` ... `"5 sao — Rất hài lòng"`), hỗ trợ phím mũi tên trái/phải và Space/Enter.
- Không truyền đạt trạng thái chỉ bằng màu: luôn hiển thị nhãn chữ tương ứng bên cạnh dãy sao và biểu tượng kiểm/chọn trên chip.
- Vùng bấm từng ngôi sao, chip và nút hành động tối thiểu `44×44` CSS px; tương phản chữ tối thiểu `4.5:1` trên nền trắng/tint.

## 4. Điều kiện kích hoạt và chính sách Cooldown (đề xuất)

### 4.1. Điều kiện xuất hiện lần đầu

Thẻ đánh giá chỉ được phép hiển thị khi đồng thời thỏa mãn:
1. Lượt làm bài đang xem có trạng thái đã nộp (`submitted` hoặc `expired_submitted`).
2. Đây là **lần nộp bài hoàn tất đầu tiên** trở đi của người dùng trên hệ thống (`completedAttemptsCount >= 1`).
3. Người dùng **không nằm trong thời gian cooldown** đang hiệu lực.
4. Người dùng chưa đóng hoặc chưa gửi đánh giá trong chính lượt xem kết quả này (chặn xuất hiện lại khi reload cùng `attemptId`).

### 4.2. Chính sách Cooldown theo hành vi

| Sự kiện | Cooldown đề xuất | Mục đích |
| --- | --- | --- |
| **Đã gửi đánh giá thành công** (`submitted`) | **30 ngày** VÀ có thêm ít nhất **5 lượt nộp bài mới** | Cho phép thu nhận lại cảm nhận theo chu kỳ ôn thi mà không hỏi lặp lại sau vài đề liên tiếp. |
| **Bấm “Để lần sau” / đóng lần 1** (`dismissed #1`) | **7 ngày** (hoặc **3 lượt nộp mới**, lấy mốc đến sau — tối thiểu 7 ngày) | Cho người học không gian xem đáp án ngay, chỉ nhắc lại sau một tuần. |
| **Bỏ qua lần 2 liên tiếp** (`dismissed #2`) | **30 ngày** | Giảm tần suất rõ rệt nếu người dùng tiếp tục chưa muốn đánh giá. |
| **Bỏ qua từ lần 3 liên tiếp** (`dismissed >= 3`) | **90 ngày** | Tạm dừng dài hạn trong suốt giai đoạn ôn thi hiện tại. |
| **Giới hạn theo phiên / lượt kết quả** | Tối đa **1 lần hiển thị / attempt** | Reload trang kết quả sau khi đóng/gửi không bật lại thẻ. |

### 4.3. Đồng bộ Cooldown cho khách và tài khoản

- **Người đã đăng nhập (`user_id`):**
  - Trạng thái cooldown lưu bền vững trên **MySQL** (`feedback_prompt_states`), kiểm tra hoàn toàn phía server và đồng bộ giữa các thiết bị.
  - Khi người dùng gửi hoặc bấm *Để lần sau*, server cập nhật `last_action`, `dismiss_count`, `attempts_at_last_action`, `next_eligible_at`.
- **Khách chưa đăng nhập:**
  - Server kiểm tra theo `guest_session_id` (cookie phiên khách ẩn danh hiện có, vòng đời 7 ngày theo chính sách retention của TestTap).
  - Bổ sung lớp lưu phụ ở trình duyệt (`localStorage`, key `testtap.feedback.cooldown.v1`, chỉ lưu `{ status, nextEligibleAt, dismissCount }`, **không lưu nội dung nhận xét hay thông tin cá nhân**) để khi cookie khách hết hạn sau 7 ngày, trình duyệt vẫn tôn trọng cooldown 30/90 ngày.
  - Không dùng kỹ thuật fingerprinting; nếu khách xóa dữ liệu trình duyệt, hệ thống coi như người dùng mới.
- **Chuyển đổi từ khách sang tài khoản:**
  - Nếu cùng trình duyệt đã gửi đánh giá với tư cách khách trong 30 ngày qua rồi đăng nhập, client có thể ẩn prompt ngay nếu `localStorage` còn hiệu lực, đồng thời trạng thái tài khoản trên server vẫn là nguồn chuẩn cho các thiết bị khác.

## 5. Đề xuất hợp đồng API và mô hình dữ liệu MySQL

> Lưu ý: Đây là đề xuất contract cho giai đoạn triển khai, chưa thay đổi mã hiện có.

### 5.1. Mở rộng `GET /api/attempts/{attemptId}/result`

Bổ sung trường tùy chọn `feedbackPrompt` trong response kết quả (tương thích ngược với client cũ):

```json
{
  "feedbackPrompt": {
    "eligible": true,
    "promptVersion": "v1",
    "reason": "first_submission_eligible",
    "cooldownDays": null,
    "nextEligibleAt": null
  }
}
```

Khi đang trong cooldown hoặc đã gửi cho lượt này:
- `eligible: false`, `reason` thuộc một trong `cooldown_after_submit`, `cooldown_after_dismiss`, `already_submitted_for_attempt`, `feature_disabled`.

### 5.2. `POST /api/feedback` — Gửi đánh giá

- **Quyền truy cập:** Chấp nhận cả phiên tài khoản (cookie HttpOnly) và phiên khách (cookie khách hiện có); **bắt buộc xác minh quyền sở hữu `attemptId`** thuộc đúng phiên hiện tại phía server để tránh gửi đánh giá hộ hoặc spam theo ID tuần tự.
- **Request body:**

```json
{
  "attemptId": "att_01J...",
  "rating": 4,
  "selectedTags": ["clear_explanations", "clean_ui"],
  "continueIntent": "definitely",
  "comment": "Lời giải đọc hiểu rõ ràng, nên thêm giải thích từ vựng khó.",
  "promptVersion": "v1"
}
```

- **Validation phía server:**
  - `rating`: số nguyên bắt buộc `1..5`.
  - `selectedTags`: mảng mã enum hợp lệ thuộc đúng nhóm sao (`1..3` hoặc `4..5`), tối đa `3` phần tử, không trùng lặp; cho phép rỗng `[]`.
  - `continueIntent`: một trong `definitely | maybe | unsure | no` hoặc `null`.
  - `comment`: chuỗi tùy chọn, trim khoảng trắng, tối đa `300` ký tự; lưu nguyên văn an toàn (escape khi hiển thị, không render HTML).
  - **Idempotency / chống gửi trùng:** Mỗi `(attemptId)` chỉ nhận tối đa **1 bản ghi đánh giá** (`UNIQUE(attempt_id)`). Gửi lặp trả về `200`/`409` rõ ràng và không nhân đôi dữ liệu.
- **Response (`201 Created`):**

```json
{
  "id": "fb_01J...",
  "saved": true,
  "cooldown": {
    "nextEligibleAt": "2027-01-26T09:15:00Z",
    "minAdditionalAttempts": 5
  }
}
```

### 5.3. `POST /api/feedback/dismiss` — Ghi nhận bỏ qua (“Để lần sau”)

- **Request body:** `{ "attemptId": "att_01J...", "promptVersion": "v1" }`
- **Hành vi:** Xác minh quyền sở hữu `attemptId`, tăng `dismiss_count`, tính `next_eligible_at` theo bậc 7 / 30 / 90 ngày và trả về metadata cooldown để client đồng bộ `localStorage` (nếu là khách).

### 5.4. Bảng MySQL đề xuất (Additive Migration)

1. **`exam_feedback`**:
   - `id` (`CHAR(36)` PK)
   - `attempt_id` (`CHAR(36)` NOT NULL, `UNIQUE`, FK → `attempts.id`)
   - `exam_version_id` (`CHAR(36)` NOT NULL, index)
   - `user_id` (`CHAR(36)` NULL, index)
   - `guest_session_hash` (`CHAR(64)` NULL, index — chỉ lưu SHA-256 của session khách, không lưu raw token)
   - `rating` (`TINYINT UNSIGNED` NOT NULL, CHECK `1..5`)
   - `selected_tags_json` (`JSON` NOT NULL)
   - `continue_intent` (`VARCHAR(16)` NULL)
   - `comment` (`VARCHAR(300)` NULL)
   - `prompt_version` (`VARCHAR(16)` NOT NULL DEFAULT `'v1'`)
   - `created_at` (`DATETIME(6)` NOT NULL)
2. **`feedback_prompt_states`**:
   - `subject_key` (`VARCHAR(80)` PK — dạng `user:<id>` hoặc `guest:<hash>`)
   - `last_action` (`VARCHAR(16)` NOT NULL — `submitted` | `dismissed`)
   - `dismiss_count` (`SMALLINT UNSIGNED` NOT NULL DEFAULT `0`)
   - `attempts_at_last_action` (`INT UNSIGNED` NOT NULL DEFAULT `0`)
   - `next_eligible_at` (`DATETIME(6)` NOT NULL)
   - `updated_at` (`DATETIME(6)` NOT NULL)

## 6. Bảo mật, quyền riêng tư và giới hạn MVP

- Không ghi nội dung `comment`, token hay cookie vào log ứng dụng.
- Rate limit ở API `/api/feedback` và `/api/feedback/dismiss` để chống spam.
- MVP **chưa** hiển thị bình luận người dùng công khai lên trang thư viện đề (tránh rủi ro kiểm duyệt nội dung và lộ PII); dữ liệu đánh giá chỉ dùng cho thống kê nội bộ / màn hình quản trị ở giai đoạn sau.
- Không chặn hoặc làm chậm quá trình nộp bài và chấm điểm: việc tính `feedbackPrompt` không ảnh hưởng giao dịch chấm điểm (`POST /api/attempts/{id}/submit`).

## 7. Thứ tự triển khai và tiêu chí nghiệm thu đề xuất

1. **Migration & Backend:** Tạo migration additive cho `exam_feedback` và `feedback_prompt_states`; triển khai service đánh giá điều kiện, cooldown 7/30/90 ngày + 30 ngày & 5 lượt nộp sau submit, kiểm tra quyền sở hữu `attemptId`, idempotency `UNIQUE(attempt_id)` và validation enum/độ dài.
2. **Frontend:** Dựng component `FeedbackPromptCard` trên `Results.tsx` theo đúng design tokens trong `frontend/src/styles.css` và bộ SVG tại `docs/design/exam-feedback/`, hỗ trợ bàn phím, `prefers-reduced-motion`, fallback `localStorage` cho khách và đầy đủ trạng thái (thu gọn, mở rộng 4–5 sao, mở rộng 1–3 sao, đang gửi, thành công, lỗi giữ dữ liệu).
3. **Kiểm thử tự động:**
   - Backend unit + MySQL integration: lần nộp đầu đủ điều kiện, gửi thành công kích hoạt cooldown 30 ngày + 5 lượt, dismiss lần 1/2/3 tăng dần 7/30/90 ngày, chặn gửi hộ `attemptId` của phiên khác, gửi lặp không nhân đôi, từ chối tag sai nhánh sao hoặc comment > 300 ký tự.
   - Browser QA desktop `1440`/`1280` px và mobile `390` px: kiểm tra bàn phím, vùng bấm `>= 44 px`, không tràn ngang, lỗi mạng giữ nguyên input, reload sau dismiss/submit không hiện lại.
