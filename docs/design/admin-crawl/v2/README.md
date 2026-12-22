# Thiết kế crawl và OCR — phiên bản 2

Ngày 22/12/2026. Thiết kế SVG chỉnh sửa được, dùng Inter/Segoe UI, màu TestTap `#0b6b50`, nền `#f6f8f6`. Nội dung và số liệu đều là minh họa.

## File bàn giao

Điều chỉnh theo phản hồi: giữ nút **Crawl dữ liệu** và **Tài khoản admin** trên thanh điều hướng như bản admin cũ. Nút **Crawl dữ liệu** nằm ngay sau **Tiến bộ** (x=538 trên desktop), không đặt sát tài khoản bên phải. Sidebar dùng mục **Crawl dữ liệu**, không thay bằng Tổng quan. Ba file bên dưới là thiết kế crawl chính, thay cho phần tạo tác vụ rút gọn trong bản tổng quan đầu tiên:

- `crawl-discovery-desktop.svg` — 1440 × 1580: giữ nguồn đề, thao tác, căn cứ quyền sử dụng dạng nhiều dòng, số trang web 1–20, đưa vào hàng đợi, tải lại trạng thái; thêm tiến độ crawl, kết quả liên kết PDF và lựa chọn vai trò đề/đáp án.
- `crawl-import-desktop.svg` — 1440 × 1690: trạng thái chọn **Nhập cặp PDF để duyệt**, đủ URL đề, URL đáp án cùng mã đề, số câu dự kiến và JSON thông tin đề theo contract; bổ sung tiến độ, hàng đợi.
- `crawl-import-mobile.svg` — 390 × 1770: đầy đủ form nhập cặp PDF, điều hướng Crawl dữ liệu/Tài khoản admin, theo dõi và lối vào OCR.

- `crawl-overview-desktop.svg` — 1440 × 1100: tạo tác vụ, thanh tiến độ theo trang, bước xử lý, thời gian ước tính và các tác vụ kế tiếp.
- `crawl-queue-desktop.svg` — 1440 × 1100: thứ tự chờ, bộ lọc/tìm kiếm, trạng thái, tiến độ từng tác vụ và thông báo lỗi.
- `crawl-ocr-desktop.svg` — 1440 × 1250: tải ảnh, đưa vào hàng đợi OCR, tiến độ theo ảnh, đối chiếu ảnh–văn bản, cảnh báo vùng cần sửa, tải TXT và chuyển kiểm duyệt.
- `crawl-mobile.svg` — 390 × 1520: bố cục một cột; chuyển tab ảnh gốc/văn bản thay cho hai cột.

Kéo từng SVG vào Figma để nhập các lớp chữ và vector. SVG không chứa tương tác prototype hoặc auto-layout Figma. Script `generate.py` tái tạo file và kiểm tra cú pháp XML.

## Hành vi cần triển khai theo thiết kế

- Crawl sử dụng danh mục nguồn đã được cấp quyền; quyền admin được kiểm tra phía server. Giữ bước khai báo căn cứ quyền sử dụng.
- Thanh tiến độ dùng số đơn vị hoàn thành/tổng đơn vị do worker cung cấp. Khi chưa biết tổng, hiển thị trạng thái đang xử lý và số đã xử lý, không tạo phần trăm giả. Thời gian còn lại chỉ hiển thị khi đủ dữ liệu và luôn ghi là ước tính.
- Hàng đợi theo thứ tự FIFO, tối đa 20 tác vụ đang chờ/chạy theo giới hạn hiện tại. Bộ lọc và tìm kiếm cập nhật danh sách; chọn Mở để xem chi tiết. Lỗi kết nối có nút cập nhật/thử lại; chưa có job thì mời tạo tác vụ. Hàng đợi đầy thì khóa nút thêm và nêu lý do.
- OCR cho phép chọn ảnh, giữ thứ tự, xem từng ảnh, xoay/phóng to, sửa nội dung nhận dạng và tải TXT. Giới hạn 10 ảnh/10 MB mỗi ảnh là đề xuất cần thống nhất contract. Ảnh không hợp lệ phải báo lỗi ngay cạnh danh sách tệp. Thanh tiến độ chờ không hiện phần trăm khi chưa bắt đầu.
- Khi OCR chưa hoàn tất, các thao tác sửa/xác nhận kết quả bị khóa. Muốn chuyển kiểm duyệt phải đối chiếu mọi ảnh, sửa/xác nhận các vùng cảnh báo và tick xác nhận. Thiếu đáp án, lệch mã đề hoặc dữ liệu không hợp lệ vẫn chặn xuất bản ở bước duyệt.
- Ảnh, bảng và công thức giữ bản gốc để đối chiếu; không tự suy đoán đáp án. Khi nhận dạng thất bại, hiển thị ảnh lỗi và nguyên nhân, giữ kết quả đã có.
- Phiên hết hạn thì ẩn dữ liệu quản trị, yêu cầu đăng nhập lại; không cho khách/user thường xem hàng đợi.

## Kiểm chứng và giới hạn

Figma đích: https://www.figma.com/design/NbBO6ExwHbxnwh3md32KMW. Đã thử bằng tài khoản người dùng chọn; tạo session thành công nhưng bước đọc canvas bị chặn bởi hạn mức MCP Starter. **Chưa sửa canvas Figma.** Theo yêu cầu người dùng, bàn giao SVG thay thế.

Đã parse XML cả bảy file. Đã đối chiếu trường tạo tác vụ với SVG admin cũ, `backend/app/admin_crawl.html` và contract `CrawlBody`. Chưa kiểm chứng render trên Figma. Không phải ảnh ứng dụng chạy thật; chưa kiểm thử tương tác, bàn phím hoặc accessibility trên ứng dụng. Backend hiện tại chưa hỗ trợ OCR, tiến độ chi tiết, thao tác chỉnh sửa candidate hay tải TXT; các chức năng này là phạm vi thiết kế đề xuất, chưa được triển khai trong lượt này. Không crawl tài liệu thật, không thay đổi dữ liệu hoặc triển khai dịch vụ.
