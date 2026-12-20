# Thiết kế quyền quản trị crawl

Bản thiết kế chuẩn bị trước thay đổi mã ứng dụng ngày 20/12/2026, dựa trên `develop` tại `bba1133`. Giữ nội dung và các trường tạo tác vụ hiện tại. Font theo hệ thống Inter; màu brand `#0b6b50`, nền `#f6f8f6`, đường viền `#e2e7e3`. Dữ liệu trong thiết kế là nội dung tổng hợp.

## Các màn hình

- [Desktop 1440 px](crawl-desktop.svg): nút Crawl dữ liệu chỉ dành cho admin, bỏ vùng nhập khóa, xác nhận phiên Google; giữ nguồn/thao tác/quyền sử dụng/số trang và theo dõi tác vụ.
- [Tài khoản admin](admin-account.svg): thêm liên kết Crawl dữ liệu cạnh các chức năng tài khoản đã có.
- [Mobile 390 px](crawl-mobile.svg): các trường xếp dọc, vùng bấm tối thiểu 44 px.
- [Từ chối truy cập](access-denied.svg): user không có quyền và vẫn có đường về thư viện; khách cần đăng nhập Google.

SVG gồm các lớp chữ và vector chỉnh sửa được, không nhúng ảnh raster UI. Đây là thiết kế, không phải ảnh minh chứng ứng dụng đã chạy.

## Trạng thái Figma

Đích cập nhật là [TestTap — Giao diện MVP](https://www.figma.com/design/NbBO6ExwHbxnwh3md32KMW), theo xác nhận của chủ dự án. File mới từng được tạo trong lượt trước không phải đích bàn giao. Công cụ trả lỗi “You've reached the Figma MCP tool call limit on the Starter plan” khi tìm design system; chưa có node thiết kế, auto-layout hay component/library được xác minh. Không coi SVG local là đã cập nhật canvas Figma. Có thể nhập các SVG vào Figma thủ công sau khi có quyền truy cập phù hợp; việc nhập chưa được xác minh.

Chủ dự án đã cho phép triển khai và tạo PR trước, cập nhật trực tiếp vào file Figma MVP sau. Thiết kế SVG chỉ là bản tham khảo local; không đánh dấu đã hoàn tất Figma. Phần tạo tác vụ giữ nguyên; trạng thái từ chối quyền và liên kết admin được triển khai ở server/frontend.
