# Yêu cầu sản phẩm

Phạm vi review: PR #1 chứa CI, quy tắc và yêu cầu hệ thống; mã frontend và ảnh chạy thật nằm riêng trong PR #2. Các mô tả FE đã hoạt động bên dưới nói về nhánh PR #2, chưa phải develop.

## Phạm vi đã chốt và trạng thái

Ưu tiên website PC 1440/1280 px, frontend React + TypeScript + Vite, backend Python và database MySQL. Frontend hiện có bài Tiếng Anh tự biên soạn với API mẫu cục bộ; backend, MySQL, tài khoản và pipeline chưa triển khai. Các yêu cầu dưới đây là tiêu chí sản phẩm đích, không phải danh sách tính năng đã hoàn thành. Lịch sử và tiến bộ hiện chỉ là demo lưu trên trình duyệt.

## Khách chưa đăng nhập

- Chỉ sử dụng luồng chọn đề → làm bài → xem kết quả thử. Khi chọn lịch sử, thống kê hoặc chức năng tài khoản, yêu cầu đăng ký/đăng nhập Google rồi quay lại chức năng đó; không cung cấp lịch sử cục bộ như một chức năng khách.

- Xem danh sách đề đã xuất bản, lọc theo môn và năm khi dữ liệu có sẵn.
- Chọn đề và bắt đầu làm ngay, không gặp bước bắt buộc đăng nhập.
- Xem câu hỏi, chọn và đổi đáp án trước khi nộp; có đồng hồ theo thời lượng đề.
- Nộp bài hoặc tự kết thúc khi hết giờ theo thời gian server.
- Xem điểm, số câu đúng/sai/chưa trả lời và đáp án sau khi nộp.
- Không cam kết lưu lịch sử lâu dài cho khách; cần thông báo rõ trên giao diện.

## Người đã đăng nhập

- Có toàn bộ chức năng của khách.
- Lưu lượt làm đã nộp, thời gian làm và kết quả theo tài khoản.
- Xem lại bài đã làm và thống kê: số lượt làm, điểm trung bình, điểm theo môn, tiến bộ theo thời gian.
- Chỉ xem được dữ liệu cá nhân của mình.
- MVP không tự ghép lượt làm khách trước đó vào tài khoản.

## Nhập và duyệt đề

- Crawl từ danh mục nguồn được phép, có URL nguồn, thời điểm lấy và checksum để phát hiện trùng.
- Giữ PDF gốc để đối chiếu; hỗ trợ text PDF, OCR cho bản scan ở giai đoạn sau.
- Chuẩn hóa thành JSON: thông tin đề, phần thi, câu hỏi, lựa chọn và đáp án.
- Hình ảnh, công thức và bảng phải được bảo toàn hoặc đánh dấu cần sửa; không tự xuất bản dữ liệu lỗi.
- Thiếu đáp án, lệch mã đề hoặc đáp án không hợp lệ phải chặn xuất bản.
- Người phụ trách kiểm tra dữ liệu và đáp án trước khi xuất bản; MVP có thể duyệt bằng công cụ nội bộ thay vì xây dashboard quản trị.
- Đề đã có lượt làm phải giữ phiên bản để kết quả cũ không thay đổi khi sửa đề.

## Giới hạn MVP đề xuất

- Bắt đầu với câu trắc nghiệm một đáp án đúng, điểm theo cấu hình đề; chưa khẳng định mô phỏng đầy đủ mọi dạng bài THPT.
- Dạng đúng/sai, trả lời ngắn và quy tắc điểm tương ứng cần mở rộng hợp đồng dữ liệu trước khi hỗ trợ.
- Chưa bao gồm thanh toán, bảng xếp hạng, thi trực tuyến có giám sát, AI giải bài hoặc app di động riêng.

## Tiêu chí nghiệm thu trọng tâm

1. Trình duyệt chưa đăng nhập hoàn thành được chọn đề → làm bài → nộp → xem kết quả.
2. API trả đề không lộ đáp án đúng hoặc lời giải trước khi nộp.
3. Nộp cùng lượt làm nhiều lần trả cùng kết quả, không nhân đôi lịch sử.
4. Lượt làm của tài khoản xuất hiện trong lịch sử và thống kê của đúng tài khoản.
5. JSON thiếu đáp án hoặc có câu hỏi lỗi bị chặn xuất bản.
