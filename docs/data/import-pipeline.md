# Pipeline nhập đề và lời giải

Trạng thái: đã có worker CLI crawl giới hạn host, lưu PDF, trích text và tạo JSON staging trắc nghiệm A–D tại `worker/`; xem [hướng dẫn worker](../../worker/README.md). Đã kiểm tra bằng PDF tự tạo; chưa kiểm chứng đề THPT thực tế, chưa có OCR/LLM hoặc nguồn được tự động duyệt. Contract xuất bản vẫn yêu cầu người duyệt hoàn thiện dữ liệu.

## Hai nhánh công việc

1. Nguồn: tìm nội dung phù hợp, ghi trang nguồn, bằng chứng quyền dùng, định dạng, đáp án, lời giải và phạm vi cho phép. Danh sách ứng viên ở `source-research.md`; chỉ cho phép pipeline tải/nhập nguồn sau khi quyền phù hợp được xác minh.
2. Kỹ thuật: chuẩn hóa hợp đồng dữ liệu, mẫu PDF/text tự tạo, các bước xử lý và báo cáo duyệt. Chưa tự chọn nhà cung cấp AI hoặc gửi tài liệu cho dịch vụ ngoài.

Không coi tài liệu tải công khai, robots.txt cho phép hoặc tác giả ghi “miễn phí” là xác nhận quyền chuyển đổi và đăng lại trên TestTap. Ghi riêng quyền nội dung đề, đoạn đọc/hình ảnh và lời giải.

## Trình tự xử lý

| Bước | Đầu ra | Điều kiện chuyển bước |
| --- | --- | --- |
| Đăng ký nguồn | Source ID, URL, chủ sở hữu, bằng chứng quyền | Quyền tải, chuyển đổi, xuất bản và dùng công cụ ngoài được ghi rõ |
| Lưu PDF | File gốc, SHA-256, mã đề, thời điểm | Nguồn hợp lệ, kiểm tra loại/kích thước file, chống trùng |
| Trích xuất | Text theo trang, ảnh, cảnh báo | Phân biệt lớp text và scan; ảnh/công thức không bị mất âm thầm |
| Tạo câu hỏi | Nhóm câu, đoạn đọc, lựa chọn, trang nguồn | Đủ câu, đúng thứ tự, không chia mất ngữ cảnh đoạn đọc |
| Đối chiếu đáp án | Answer key và vị trí trong tài liệu đáp án | Cùng mã đề/phiên bản, không đoán khi thiếu hoặc mâu thuẫn |
| Soạn lời giải nháp | Vì sao đúng, vì sao lựa chọn khác sai, căn cứ | Dựa trên nội dung câu/đoạn đọc, không sửa đáp án nguồn để hợp lý hóa |
| Người duyệt | Quyết định, ghi chú, bản sửa và hash nội dung | Kiểm tra toàn bộ câu/đáp án/lời giải của bộ đầu tiên |
| Xuất bản | Phiên bản đề bất biến và payload công khai | Schema hợp lệ và vượt kiểm tra nghiệp vụ; nguồn, câu và lời giải đã duyệt |

OCR là nhánh bổ sung cho bản scan, không phải lý do để tự chấp nhận kết quả chất lượng thấp. Trường không đọc rõ phải giữ null/cảnh báo ở staging, chặn tạo package đã duyệt. Contract hiện tại mô tả package đã chuẩn hóa đủ dữ liệu, không phải mọi trạng thái OCR trung gian.

## Hợp đồng nội bộ

Schema dự thảo: `contracts/schemas/exam-import.schema.json`. Ví dụ tự tạo: `contracts/examples/english-import.sample.json`.

- `question.type` phân biệt `single_choice`, `true_false`, `short_answer`; schema mở cho cả ba, chưa có giao diện hoặc bộ chấm triển khai tương ứng.
- `passages` dùng chung đoạn đọc; câu tham chiếu `passage_id`, tránh lặp/đứt đoạn.
- `source_pages` và `answer_pages` giữ vị trí để đối chiếu; trường `page` bắt đầu từ 1.
- Đáp án là ID lựa chọn/ID mệnh đề hoặc danh sách giá trị trả lời được chấp nhận. Quy tắc chấm lưu bằng tên và phiên bản, không ngầm áp cùng cách chấm cho mọi năm/môn.
- Lời giải có trạng thái draft/approved; duyệt gắn hash câu, đáp án và lời giải. Sửa một trong các phần đó phải hủy hiệu lực duyệt.
- Package này có đáp án và là dữ liệu nội bộ; không dùng trực tiếp làm API response, HTML, RSC props hoặc file public.

## Validation nghiệp vụ ngoài JSON Schema

1. ID câu, nhóm đoạn đọc, lựa chọn và mệnh đề phải duy nhất trong phạm vi; mọi tham chiếu phải tồn tại.
2. Đáp án single choice thuộc options; đáp án true/false đủ các mệnh đề, không thừa/thiếu; short answer có quy tắc chuẩn hóa cụ thể, không chấm bằng so khớp mơ hồ hoặc LLM mặc định.
3. Số câu và mã đề khớp tài liệu gốc và tài liệu đáp án. Trang tham chiếu không vượt tổng trang.
4. Thang điểm và quy tắc chấm có phiên bản tương ứng dạng câu; schema không tự chứng minh đó là quy tắc kỳ thi hiện hành.
5. Xuất bản yêu cầu nguồn approved, bằng chứng quyền đủ phạm vi, đáp án và lời giải được duyệt, không còn blocker. Hash được tính lại và so với nội dung người duyệt đã xác nhận.
6. Chạy lại cùng source checksum + parser version + cấu hình tạo cùng khóa nhập; không nhân đôi đề. Phiên bản xuất bản cũ không được sửa tại chỗ.

## Giao việc cho AI

Prompt mẫu ở `extraction-and-review-prompts.md`. Tài liệu PDF và output mô hình là dữ liệu không tin cậy. AI không quyết định quyền dùng nguồn, không tự đánh dấu approved và không được tự xuất bản.

Ghi model/version, prompt version và hash đầu vào nếu thực sự sử dụng AI. Chỉ gửi dữ liệu ra nhà cung cấp khi phạm vi sử dụng và cấu hình dịch vụ đã được cho phép. Không đưa token, thông tin học sinh hoặc tài liệu ngoài quyền sử dụng vào prompt.

## Bộ nghiệm thu đầu tiên

- Một fixture tự tạo gồm đoạn đọc dùng chung và ba dạng câu để kiểm tra cấu trúc; đây không phải đề THPT chính thức hoặc đề đã có chuyên gia duyệt.
- Ca lỗi: thiếu đáp án; đáp án không có trong options; lệch mã đề; mất đoạn đọc; nguồn chưa approved; lời giải còn draft; sửa câu sau duyệt; nhập trùng; JSON có đáp án bị dùng làm payload công khai.
- Với PDF thực tế đầu tiên được phép dùng: đối chiếu 100% câu và đáp án, đọc 100% lời giải, lưu thời gian sửa và lỗi parser. Chỉ mở rộng nguồn khi biết chi phí duyệt thực tế.

Đề xuất mục tiêu nội dung: 10 bài Tiếng Anh ngắn, có lời giải đầy đủ. Đây là mục tiêu chuẩn bị nội dung, chưa có 10 bài đã được cấp quyền hoặc kiểm duyệt.
