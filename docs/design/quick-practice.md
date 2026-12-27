# Luyện nhanh theo thời gian từ một đề

Trạng thái: đã triển khai mã frontend/API, migration additive và kiểm thử trong nhánh `feature/quick-practice`, từ `develop@ba7c85f`. Chưa merge hoặc triển khai production. Kết quả kiểm chứng và giới hạn bàn giao tại `docs/engineering/quick-practice.md`. Thiết kế bên dưới mô tả hành vi và tiêu chí triển khai; không thay bằng chứng kiểm thử.

## Luồng sử dụng

Khách và tài khoản đều chọn một đề → chọn **Nguyên đề / 10 phút / 15 phút / 20 phút / 30 phút** → xem số câu, tỷ lệ và quy tắc trộn → bấm **Bắt đầu luyện**. Chỉ lúc server tạo lượt thành công mới bắt đầu đồng hồ. Giữ Nguyên đề làm mặc định để không thay đổi hành vi cũ.

Đặt lựa chọn trong panel bắt đầu ở trang chi tiết. Hành động Luyện nhanh trên thẻ thư viện mở trang chi tiết với khu vực lựa chọn được focus; không tạo lượt ngay. Hiển thị lựa chọn bằng radio có nhãn, dùng được bằng bàn phím, vùng bấm tối thiểu 44 px, xếp xuống dòng trên mobile. Dùng component và token hiện có.

Ví dụ phần tóm tắt: **20 phút · 16/40 câu · 40% đề gốc**. Bên dưới ghi “Chọn ngẫu nhiên câu hỏi, trộn thứ tự câu và đáp án. Câu dùng chung đoạn đọc được giữ theo nhóm.” Có hai tùy chọn **Trộn thứ tự câu hỏi** và **Đảo thứ tự đáp án**, mặc định bật trong Luyện nhanh; chọn ngẫu nhiên tập câu luôn được thực hiện trong chế độ này. Nguyên đề mặc định tắt hai tùy chọn nhưng cho phép bật với nội dung đủ điều kiện.

Ẩn các mốc lớn hơn hoặc bằng thời lượng gốc vì không còn là chia nhỏ; Nguyên đề vẫn hiển thị đúng thời lượng gốc. Đề quá ngắn hoặc không thể tách nhóm có thông báo giải thích, không có nút chọn vô tác dụng. Trong lúc tạo lượt, khóa lựa chọn/nút; lỗi giữ nguyên cấu hình và có thể thử lại. Không tự gửi lại POST khi timeout vì có thể đã tạo lượt.

## Tính số câu

Với N câu, thời lượng gốc T giây và thời lượng chọn t giây:

- Tỷ lệ mục tiêu = t / T.
- Số câu mục tiêu K = max(1, min(N, floor(N × t / T))). Làm tròn xuống để không vượt khối lượng theo tỷ lệ.
- Tỷ lệ hiển thị thực tế = số câu đã chọn / N × 100%, làm tròn một chữ số thập phân khi cần.
- Thời hạn của lượt luôn bằng thời lượng đã chọn; không tự tăng khi số câu được điều chỉnh theo nhóm.

Ví dụ đề 40 câu trong 50 phút, khi mọi câu độc lập:

| Thời lượng | Tỷ lệ thời gian | Số câu | Tỷ lệ câu |
| --- | --- | --- | --- |
| 10 phút | 20% | 8 | 20% |
| 15 phút | 30% | 12 | 30% |
| 20 phút | 40% | 16 | 40% |
| 30 phút | 60% | 24 | 60% |

Đây là ước lượng theo tốc độ trung bình của đề gốc, không cam kết thời gian thực tế của từng người hoặc độ khó tương đương đề đầy đủ.

## Chọn câu và bảo toàn nội dung

Server tạo các đơn vị không thể tách: câu độc lập là một đơn vị; toàn bộ câu cùng `passage_id` là một nhóm. Giữ thứ tự nội bộ nhóm đọc hiểu để bảo toàn câu tham chiếu và chỗ trống; chỉ trộn vị trí các nhóm. Chỉ gửi các đoạn đọc thực sự liên quan đến tập câu được chọn.

Với nhóm, tìm các tổng số câu có thể đạt mà không vượt K, chọn tổng lớn nhất. Trong các cách chọn đạt tổng đó, dùng lựa chọn ngẫu nhiên phía server; không cần cam kết phân phối đều trên mọi tập con. Công bố số câu khả dụng của từng mốc trong dữ liệu cấu hình trước khi bắt đầu. Nếu không có nhóm nào vừa K, vô hiệu hóa mốc đó với thông báo “Nhóm câu nhỏ nhất cần thời lượng dài hơn”; không âm thầm lấy quá K hoặc cắt nhóm. Có thể chọn mốc khác hoặc Nguyên đề.

Tập câu không trùng ID. Mỗi lượt mới có thể trùng câu với lượt trước; không hứa mọi lượt đều khác nhau. Giữ phiên bản đề bất biến. Không tự thêm cân bằng độ khó hoặc phân tầng nội dung khi nguồn chưa có metadata đã duyệt.

Các câu phụ thuộc ngoài `passage_id` cần được đánh dấu nhóm khi duyệt đề; không suy đoán quan hệ bằng regex lúc tạo lượt. Câu có lựa chọn “cả A và B”, “tất cả đáp án trên”, lựa chọn có thứ tự bắt buộc hoặc tham chiếu nhãn phải được đánh dấu không cho đảo. Nội dung chưa được duyệt tính an toàn khi trộn giữ thứ tự gốc và UI giải thích giới hạn; không tự coi mọi đề cũ là đảo được.

## Đảo đáp án và chấm điểm

Hoán vị mảng lựa chọn, giữ ID ổn định để lưu/chấm. Nhãn A/B/C/D hiển thị theo vị trí mới, không lấy ID cũ làm nhãn. Sau nộp, đáp án đúng, đáp án đã chọn và lời giải dùng cùng ánh xạ ID → nhãn của lượt. Lời giải có tham chiếu nhãn cũ cần định dạng tham chiếu bằng ID trước khi cho phép đảo; không thay chuỗi chữ tùy tiện.

Server lưu cấu hình và hoán vị một lần trong giao dịch tạo lượt. Reload, tiếp tục ở tab khác, lưu đáp án, nộp bài và worker hết hạn đều dùng cùng tập câu/thứ tự. Server từ chối câu thuộc đề gốc nhưng không thuộc lượt và lựa chọn không thuộc câu. Trước nộp không trả đáp án đúng/lời giải hoặc dữ liệu nội bộ có thể suy ra chúng.

Chỉ chấm tập câu của lượt: điểm = 10 × số đúng / số câu đã chọn, làm tròn hai chữ số. Tổng đúng + sai + bỏ trống phải bằng số câu của lượt. Giữ quyền khách/tài khoản và nộp lặp an toàn hiện có.

## Thay đổi contract và dữ liệu dự kiến

`GET /api/exams/{id}` bổ sung `practiceOptions`: các mốc, số câu mục tiêu/thực tế, trạng thái khả dụng/lý do và khả năng trộn. Đây chỉ là metadata, không trả tập câu được bốc hoặc đáp án. API tạo lượt luôn tính lại từ phiên bản hiện tại; nếu cấu hình preview thay đổi, trả lỗi xung đột để người dùng xem lại trước khi tạo.

`POST /api/attempts` giữ `examId`, bổ sung trường tùy chọn `mode` (`full` hoặc `quick`), `durationMinutes` (10/15/20/30 cho quick), `shuffleQuestions`, `shuffleOptions`, `expectedVersion`. Request cũ chỉ có `examId` vẫn tạo nguyên đề không trộn. Từ chối tổ hợp không hợp lệ hoặc yêu cầu chọn thời lượng lớn hơn/bằng đề gốc; không tin số câu/điểm/thời hạn do client gửi.

MySQL bổ sung trường JSON nullable `attempts.configuration` lưu phiên bản thuật toán, chế độ, thời lượng, số câu gốc, danh sách question ID theo thứ tự, option ID theo thứ tự từng câu và các cờ trộn hiệu lực. Không cần sao chép đáp án vào trường này; giữ liên kết ExamVersion. NULL nghĩa là nguyên đề theo thứ tự cũ để tương thích lượt lịch sử. Migration additive, có thể chạy lại; không sửa dữ liệu đề hoặc kết quả cũ.

Response attempt/result bổ sung `practice` với mode, durationSeconds, originalQuestionCount, selectedQuestionCount và tỷ lệ thực tế. Giữ `exam` là metadata đề gốc; giao diện dùng `questions.length` và `practice` cho tiến độ/tóm tắt, `endsAt/serverNow` cho đồng hồ. Kết quả và lịch sử ghi rõ “Luyện nhanh · 20 phút · 16/40 câu”; không trình bày như đã hoàn thành nguyên đề. Giữ thống kê hiện có nhưng hiển thị chế độ từng lượt, không tuyên bố hai chế độ có độ khó tương đương.

## Thứ tự triển khai và nghiệm thu

1. Bổ sung metadata nhóm/khả năng đảo vào schema nhập và bước duyệt; các bản cũ mặc định thận trọng. Kiểm tra lựa chọn và lời giải có tham chiếu nhãn.
2. Migration cấu hình lượt, service chọn nhóm/hoán vị, metadata preview và validation POST; cập nhật đồng bộ public_attempt, answer, grade và worker expiry. Tránh để endpoint lưu đáp án tiếp tục chấp nhận mọi câu của đề gốc như hiện tại.
3. Cập nhật type/API client, panel chọn thời lượng và cả hai điểm bắt đầu ở Library/ExamDetail; màn hình thi/kết quả/lịch sử dùng metadata lượt. Cập nhật mock theo cùng contract nếu vẫn sử dụng trong QA.
4. Test backend: công thức/làm tròn/ít câu, nhóm không vừa, không trùng câu, trộn ổn định sau reload, chấm đúng sau đảo, chặn câu ngoài lượt, không lộ đáp án, quyền sở hữu, hết hạn/nộp lặp, tương thích NULL và request cũ. Dùng RNG có thể kiểm soát trong test; không viết assertion ngẫu nhiên dễ chập chờn.
5. Kiểm tra migration trên MySQL QA, frontend build/typecheck; browser QA desktop 1440/1280 và mobile 390, bàn phím, cấu hình không khả dụng, lỗi tải/tạo lượt, tiếp tục bài, đủ giờ/hết giờ và kết quả đúng số câu. Không cần triển khai DB/worker production để làm tính năng.
6. Khi tạo/cập nhật PR: áp dụng skill CI/labels, ảnh ứng dụng chạy thật qua PR Artifacts và DOCX bàn giao theo quy định dự án. Thiết kế này chưa phải bằng chứng chạy tính năng hoặc CI.
