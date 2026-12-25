# Làm thử đề THPT 2023/2024 mã 401 ở local

Hai bộ ảnh đề và bảng đáp án do chủ dự án cung cấp, xử lý và lưu riêng ngoài Git. Không đưa ảnh, JSON có đáp án hoặc dữ liệu MySQL vào repository/CI. Mọi thao tác nhập ở lượt này chỉ dùng MySQL localhost, không VPS/Aiven.

## Contract bổ sung

- Câu hỏi public có `passage` đúng `passage_id`, rỗng khi câu không dùng đoạn đọc; giữ `Attempt.passage` tổng hợp để tương thích client cũ. API không trả answer/accepted_answers/lời giải trước nộp.
- `formatting.stem_underlines` và `formatting.option_underlines` là danh sách đoạn chữ cần gạch chân. React dựng text/u an toàn, không diễn giải HTML từ file nhập. Phần chữ gạch chân trong stem khớp nguyên từ; phần phát âm trong lựa chọn có thể là ký tự con, gạch chân lần xuất hiện đầu của mỗi đoạn chỉ định để không gạch chân thêm chữ t cuối trong artist.
- `accepted_answers` tùy chọn trong JSON nội bộ: người làm vẫn chọn một lựa chọn; chỉ cần thuộc tập này là đúng. Nếu thiếu, dùng answer cũ. Validator kiểm tra tập không rỗng, không trùng, có answer chính và mọi phần tử là option hợp lệ.
- Sau nộp trả `correctOptions` và `isCorrect`; kết quả cũ thiếu các trường mới vẫn hiển thị được. Filter/màu trên màn kết quả dùng mọi lựa chọn được công nhận. Snapshot đã chấm giữ nguyên.
- Bỏ giới hạn một passage của validator sau khi đã bổ sung ánh xạ từng câu. Giữ kiểm tra source/review/hash, quyền lượt làm, thời gian và nộp lặp.

## Kiểm chứng đáp án

2023: bảng công bố trên [Báo Chính phủ](https://xaydungchinhsach.chinhphu.vn/thi-tot-nghiep-thpt-nam-2023-de-thi-mon-tieng-anh-va-goi-y-loi-giai-119230629185515019.htm), đối chiếu cột 401; câu 24 D, câu 50 B khác ảnh đáp án ban đầu. Câu31 chấp nhận B/C theo thông báo điều chỉnh ngày 5/7/2023, đối chiếu [Tiền Phong](https://tienphong.vn/post-1548976.tpo) và [OEA](https://oea-vietnam.com/dap-an-de-thi-tot-nghiep-thpt-2023-mon-tieng-anh-cua-bo-giao-duc-dao-tao/). Không thêm đáp án tranh luận khác ngoài đính chính.

2024: đối chiếu cột401 bảng công bố trên [Báo Chính phủ](https://xaydungchinhsach.chinhphu.vn/thi-tot-nghiep-thpt-2024-de-thi-goi-y-dap-an-mon-tieng-anh-119240628164000976.htm); khớp 50 đáp án người dùng gửi.

Giữ nguyên file nháp/ảnh và answer key gốc; bản verified-local riêng ghi rõ các thay đổi và phạm vi chỉ làm thử local. Lời giải ngắn được biên soạn từ câu hỏi, không chép lời giải web; chưa có phân tích riêng từng phương án sai thì UI thông báo đúng tình trạng.

## Sử dụng

Bật `run-local.bat` của workspace đang trỏ worktree này. Mở `/exams/thpt-english-2023-401` hoặc `/exams/thpt-english-2024-401`, chọn Bắt đầu làm bài. Không cần đăng nhập; 50 câu/60 phút. Đề chỉ có trên MySQL local đã nhập, không tự có trên VPS hoặc máy khác khi checkout mã. Không tự tạo user/admin hoặc seed production.

Kiểm thử local qua API/MySQL thật đã tạo ba lượt khách QA: 2023 chọn B/C riêng ở câu31, 2024 toàn bộ key; cả ba 50/50, 10/10, không lộ đáp án và nộp lặp cùng kết quả. Browser thực tế desktop/mobile được chụp riêng, không fixture. Kết quả CI trên HEAD và DOCX cuối được ghi trong PR.
