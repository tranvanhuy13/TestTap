---
name: ui-ux-pro-max
description: Thiết kế và review UI/UX TestTap, gồm giao diện thi, responsive, accessibility, typography, tương tác và thống kê.
---

# UI/UX Pro Max — bản điều chỉnh cho TestTap

Bản hướng dẫn gọn được điều chỉnh từ nextlevelbuilder/ui-ux-pro-max-skill (MIT). Xem LICENSE và nguồn trong `../../references/skill-import-review/IMPORTS.md`. Không bao gồm công cụ Python search, catalog hoặc toàn bộ chức năng upstream; không gọi các đường dẫn scripts/data không được cài.

## Chọn hướng thiết kế

Đọc yêu cầu sản phẩm, UI hiện có và dependency thực tế. Công nghệ trong ARCHITECTURE.md còn là đề xuất nếu chưa có mã. Với trang mới, xác định người dùng, tác vụ chính, màu semantic, typography, khoảng cách và trạng thái tương tác trước khi xây. Với lỗi đơn lẻ, tập trung vào thành phần liên quan.

TestTap mở vào trải nghiệm chọn đề, ưu tiên web PC 1440/1280 px theo quyết định chủ dự án, frontend React + TypeScript và backend Python. Bố trí nội dung dài, đoạn đọc và điều khiển thi trên không gian rộng; màn hình nhỏ là bố cục responsive bổ sung. Giữ bộ đếm giờ và điều hướng câu rõ ràng; không để chúng che câu hỏi. Không thêm đăng nhập bắt buộc hoặc màn hình quảng bá cản việc làm bài.

## Thứ tự kiểm tra

1. Accessibility: label cho control, focus thấy được, dùng bàn phím, alt phù hợp; văn bản thông thường có tương phản tối thiểu 4.5:1. Đúng/sai và câu đã trả lời không chỉ biểu đạt bằng màu.
2. Cảm ứng: vùng bấm đáp án đủ lớn, mục tiêu khoảng 44×44 CSS px; không phụ thuộc hover. Có phản hồi tải, lỗi và nộp bài.
3. Hiệu năng: đặt kích thước ảnh để tránh nhảy layout; tránh animation gây nhiễu lúc thi, tôn trọng reduced motion.
4. Responsive: không tràn ngang trang ở màn hình nhỏ; công thức/bảng rộng có vùng cuộn riêng. Kiểm tra zoom và nội dung dài tiếng Việt.
5. Nhất quán: dùng token và component hiện có; typography dễ đọc, label hiện rõ, lỗi đặt gần trường. Không trộn style chỉ để trang trí.
6. Thống kê: biểu đồ có tên trục/đơn vị, chú giải và cách đọc số liệu bằng văn bản hoặc bảng; phân biệt không có dữ liệu với điểm bằng 0.

## Bàn giao

Kiểm tra trạng thái tải, rỗng, lỗi, hết giờ, đã nộp và phiên đăng nhập hết hạn theo phạm vi. Với UI đã chạy được, kiểm tra desktop/mobile bằng browser theo AGENTS.md. Báo rõ kiểm tra trực quan, bàn phím nào đã làm; không nói đã đạt chuẩn accessibility chỉ từ checklist. Không tự tải font, cài thư viện hoặc ghi đè design system chỉ vì upstream gợi ý.
