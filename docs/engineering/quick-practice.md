# Luyện nhanh: contract và bàn giao

Nhánh `feature/quick-practice`, nền `develop@ba7c85f` (đã gồm PR #52). Giao diện giữ header, thư viện khám phá, component và màu sắc hiện có. Ba phần frontend, backend và tích hợp/CI được triển khai song song trong worktree riêng; workspace gốc được giữ nguyên. Chưa merge/deploy, chưa thay dữ liệu production.

## Hành vi và contract

Trang chi tiết đề có Nguyên đề và các mốc 10/15/20/30 phút nhỏ hơn thời lượng gốc. Số câu mục tiêu là `max(1, floor(N × thời lượng chọn / thời lượng gốc))`. Server chọn tổng câu lớn nhất không vượt mục tiêu, giữ nguyên nhóm cùng đoạn đọc hoặc nhóm phụ thuộc khai báo. Mốc không chứa được nhóm nào bị khóa có lý do. Ví dụ 40 câu/50 phút, câu độc lập: 8/12/16/24 câu. Không cam kết đồng đều độ khó hay mọi lượt có tập câu khác nhau.

`GET /api/exams/{id}` trả thêm `practiceOptions[]` gồm `durationMinutes`, `targetQuestionCount`, `questionCount`, `available`, `reason` khi không khả dụng; cùng `shuffleQuestionsAvailable`, `shuffleOptionsAvailable`. Không trả câu được chọn hoặc đáp án trong preview.

`POST /api/attempts` nhận `examId`, tùy chọn `mode: full|quick`, `durationMinutes: 10|15|20|30`, `shuffleQuestions`, `shuffleOptions`, `expectedVersion`. Request cũ chỉ có examId giữ nguyên đề không trộn. Sai cấu hình trả 422, phiên bản preview đã thay đổi trả 409; UI yêu cầu tải lại cấu hình, không tự gửi lại POST. Thời hạn do server đặt theo mốc chọn.

Attempt/result trả `practice` gồm `mode`, `durationSeconds`, `originalQuestionCount`, `selectedQuestionCount`, `percentage`, `shuffleQuestions`, `shuffleOptions`. `exam` vẫn là metadata đề gốc; số câu/điểm/tiến độ dựa vào tập câu lượt. Tiếp tục bài từ thư viện dùng số câu thực tế. Lịch sử, kết quả và màn hình thi ghi rõ Luyện nhanh.

Migration bổ sung `attempts.configuration JSON NULL`: phiên bản thuật toán `grouped-v1`, chế độ, thời lượng, ID câu theo thứ tự và ID lựa chọn theo thứ tự mỗi câu. NULL giữ hành vi lượt cũ; kết quả đã chấm không chấm lại. Chạy migration với ứng dụng dừng theo quy trình hiện có, trên database QA trước; thay đổi này chưa chạy migration production. Giữ hỗ trợ MySQL và fixture SQLite theo mã hiện hành.

## Duyệt khả năng trộn

Trong package nhập, `exam.practice.shuffle_questions` và `exam.practice.shuffle_options` là boolean tùy chọn; mặc định false cho dữ liệu cũ. Chỉ người duyệt nội dung bật chúng sau khi xác minh an toàn. `questions[].practice.group_id` nối các câu phụ thuộc, kể cả khác đoạn đọc; nhóm này hợp nhất bắc cầu với nhóm passage_id. `questions[].practice.shuffle_options: false` giữ thứ tự đáp án câu đó ngay cả khi đề cho phép đảo.

Việc thay metadata nằm trong hash nội dung cần duyệt và phiên bản bất biến; không sửa âm thầm phiên bản đã có lượt làm. Các câu “cả A và B”, “đáp án trên”, lựa chọn theo thứ tự hoặc lời giải dùng nhãn cũ phải giữ nguyên thứ tự cho tới khi nội dung được chuẩn hóa và duyệt. Không tự phân tích văn bản để phán đoán tính an toàn khi tạo lượt.

Hoán vị chỉ thay thứ tự; giữ ID để lưu/chấm/định dạng. A/B/C/D được hiển thị theo vị trí mới trên trang thi, kết quả người học và kết quả quản trị. Đáp án được công nhận vẫn được chấm đúng. Chỉ gửi đoạn đọc liên quan; trước nộp giữ kín đáp án và lời giải. Endpoint lưu đáp án chỉ nhận câu thuộc lượt. Reload, worker hết hạn và nộp lặp dùng cùng cấu hình đã lưu.

## Kiểm chứng

Các test backend mới được unittest discovery chạy tự động trong cả job SQLite và MySQL. Mock có regression contract luyện nhanh; browser acceptance mới tại `scripts/quick_practice_acceptance.py` dùng FastAPI/database QA thật và dữ liệu tổng hợp đã duyệt. Job MySQL CI chạy suite này, upload ảnh và báo cáo dưới `artifacts/quick-practice/`. Local không có MySQL QA thì script dùng SQLite tạm trong thư mục tự tạo; kết quả đó không thay bằng chứng MySQL CI.

Đối chiếu CI trên HEAD cuối của PR; không coi build/test local là CI. Bộ kiểm tra đầy đủ còn giữ worker, quyền, nộp lặp/hết hạn, proxy/gateway, UI hiện có, Docker/Caddy/Terraform và render DOCX. Chưa nghiệm thu Google thật hoặc production trong phạm vi này.

## Rà soát sau merge ngoài phiên

Đã đọc lại PR đang mở: không có PR phụ thuộc nhánh PR #52. Nhánh `feature/admin-management-api` có SHA `08af74ef4d46d805941d5edfaf99a498c5eb5250`, là ancestor của develop mới. Đã xóa remote bằng lease đúng SHA và đọc lại xác nhận không còn; giữ local vì worktree đang tồn tại. Nhánh nguồn PR #50/#51 đã không còn trên remote lúc kiểm tra. Không tự merge PR tính năng này.
