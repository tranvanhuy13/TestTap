# Bàn giao Figma — đồng bộ vai trò, crawl và nhịp học

File chính hiện tại: **TestTap — Đồng bộ giao diện và nhịp học — v2.fig**. Đây là archive `.fig` có canvas Kiwi nhị phân chỉnh sửa từ file gốc người dùng cung cấp, không phải SVG đổi đuôi. File nguồn trong Downloads được giữ nguyên.

## Sửa lỗi định dạng xuất ở v2

Bản đầu đã bị Figma báo `Internal error during import`; kết quả import thực tế thất bại, dù các kiểm tra cấu trúc bên dưới đã qua. Không dùng bản đầu làm bản bàn giao hợp lệ.

Phát hiện khác biệt: canvas gốc có version 110 và message nén Zstandard (`28 b5 2f fd`), trong khi bộ ghi trước đây dùng Deflate raw nhưng giữ version 110. Bản v2 giữ kiểu nén Zstandard như file gốc, giữ nguyên schema và dữ liệu node đã chỉnh. Đã kiểm tra payload bằng cả bộ giải nén Zstandard native Node và decoder canvas, kiểm tra encode round-trip và ZIP cuối. Đây là sửa khác biệt định dạng có bằng chứng; chưa xác nhận đó là nguyên nhân duy nhất hoặc đã import thành công trong Figma.

## Tổ chức pages

- `00 · Hướng dẫn & phạm vi`: hướng dẫn đọc và giới hạn prototype.
- `01 · Khách — Chọn đề & làm bài`: thư viện, thông tin đề, làm bài, kết quả/lời giải, đăng nhập và trạng thái liên quan; khách không bị buộc đăng nhập để làm bài.
- `02 · Học viên — Lịch sử & tiến bộ`: thư viện cho người học, lịch sử, tài khoản, tổng quan tiến bộ và nhịp học; bỏ hàng Crawl dữ liệu và sửa nhãn role sai trong tài khoản user.
- `03 · Quản trị viên — Crawl, hàng đợi & OCR`: thư viện/tài khoản admin, crawl tìm PDF, nhập cặp đề–đáp án, tiến độ, hàng đợi, OCR, đối chiếu, chờ duyệt và các trạng thái lỗi/quyền/phiên.
- `90 · Hệ thống thiết kế — Components`: component gốc, component desktop và nhịp học. Canvas nội bộ chứa biến/component phụ thuộc được giữ để không làm mất tham chiếu.

Giữ các role trong luồng prototype riêng, không nối Navigate/Overlay sang page khác. Loại bỏ wrapper tổng hợp cũ sau khi tách các màn mobile còn cần, bộ desktop cũ trùng chức năng, streak cũ, ghi chú bàn giao lỗi thời, lớp chữ rỗng và nội dung Duet chưa thuộc MVP.

## Crawl và đồng bộ giao diện

Thanh điều hướng admin có **Thư viện đề · Lịch sử · Tiến bộ · Crawl dữ liệu**, cùng logo TestTap. và tài khoản theo ngôn ngữ giao diện gốc. Giữ đủ nguồn đề, thao tác, căn cứ quyền sử dụng, giới hạn trang tìm PDF, URL PDF đề, URL PDF đáp án cùng mã đề, số câu dự kiến và JSON thông tin đề.

Thêm các màn tiến độ, danh sách hàng đợi và OCR có đối chiếu ảnh–văn bản. Dữ liệu là minh họa. Prototype không thực thi tải file, OCR, chỉnh sửa văn bản hoặc backend thật.

## Nhịp học và quy tắc lịch

- Luôn tạo một ô cho mỗi ngày thuộc khoảng đang chọn, kể cả khi không học hoặc toàn bộ thống kê bằng 0. Không thay lịch rỗng bằng một thông báo đơn lẻ.
- **Current** dùng ngày hôm nay theo UTC+7 làm mốc cuối, lùi một năm theo lịch làm mốc đầu, tính cả hai mốc. Bản minh họa chốt ngày 22/12/2026: **22/12/2025–22/12/2026**, gồm 366 ngày. Nhãn tháng kèm năm giúp phân biệt tháng 12 đầu/cuối khoảng.
- Khi mốc hôm nay là 29/2 và năm trước không nhuận, mốc đầu được chặn về 28/2 năm trước. Khi triển khai ứng dụng, tính lại từ ngày hiện tại; không hard-code ngày minh họa trong thiết kế.
- Chọn **2026**, **2025** hoặc **2024** chỉ hiển thị 01/01–31/12 của chính năm đó. 2025/2026 có 365 ô; 2024 có 366 ô và ngày 29/2. Ngày chưa tới trong năm được giữ ô với viền nhạt, không gán hoạt động.
- Mỗi tháng được dựng từ ngày lịch thật, có hàng theo thứ trong tuần. Các khoảng trống ngoài tháng chỉ để căn thứ, không tính là ngày. Current có thể gồm hai tháng cùng tên ở hai năm và các tháng đầu/cuối không trọn tháng.
- Màu thể hiện phút làm bài: 0, 1–14, 15–29, 30–59, ≥60. Ngày có hoạt động trong phần lịch phân biệt với streak tính từ bài hoàn thành.
- Desktop có bản 1440/1280; mobile 390 giữ đủ lịch trong vùng cuộn ngang. Bộ chọn khoảng thời gian mở cửa sổ lựa chọn các frame cùng role, cùng viewport. Có trạng thái Current chưa có hoạt động ở desktop/mobile.

Chi tiết số ngày theo từng tháng và từng frame nằm trong `calendar-audit.json`.

## Animation và kiểm chứng

Giữ nguyên dữ liệu hover gốc trên các node được giữ, gồm transition, duration, easing và đích variant. Các liên kết điều hướng mới dùng Instant theo luồng admin gốc. Node `60:2707` trong nguồn không có keyframe/animation riêng; không tự gán hiệu ứng giả cho node này.

Đã kiểm tra:

- Đọc → ghi → đọc lại canvas; dữ liệu encode ổn định sau round-trip.
- GUID không trùng, parent tồn tại, đích prototype tồn tại, điều hướng nằm trong cùng page.
- Giữ nguyên toàn bộ 45 symbol, 74 variable và 1243 blob nguồn; hover trên các node gốc còn dùng không bị đổi.
- Mỗi năm/mỗi tháng có đúng ngày, không trùng; kiểm tra năm 1900, 2000, 2024, 2025, 2026 và Current tại 29/2.
- Render preview local từ canvas đã chỉnh để kiểm tra bố cục crawl, hàng đợi, OCR, mobile và heatmap. Preview không phải screenshot từ Figma.
- ZIP cuối không lỗi và chứa đúng canvas đã kiểm tra, metadata, thumbnail và các entry tài nguyên gốc.

**Chưa xác minh import và chạy prototype trong Figma**, do MCP hết hạn mức và truy cập trình duyệt trả 403 ở phiên trước. Kiểm tra thực tế sau import vẫn cần thiết, đặc biệt việc Figma tính lại font/auto-layout, vị trí overlay và hành vi cuộn mobile. Không coi kiểm tra nhị phân là bằng chứng tương thích Figma hoàn toàn. Các ảnh preview chỉ để xem nhanh bố cục.

## Bản tiếp theo: khám phá đề

Theo yêu cầu ngày 26/12/2026, bản v3 bổ sung page khám phá đề công khai/cá nhân, giữ nguyên nội dung v2. File bàn giao mới: [TestTap — Khám phá đề — v3.fig](../../exam-discovery/fig-handoff/TestTap%20—%20Khám%20phá%20đề%20—%20v3.fig). Xem [hướng dẫn và giới hạn import](../../exam-discovery/fig-handoff/README.md). Trạng thái v2 ở trên là lịch sử, chưa có bằng chứng import v3 thành công.
