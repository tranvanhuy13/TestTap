# Minh chứng frontend PC

Ảnh chụp ứng dụng chạy thật bằng agent-browser ngày 14/12/2026, từ mã nguồn frontend trong commit giới thiệu giao diện PC của nhánh `feature/desktop-frontend`. Các commit sau chỉ bổ sung mô tả PR nếu không ghi khác.

| Ảnh | Viewport | Trạng thái |
| --- | --- | --- |
| [Thư viện](library-1440.png) | 1440 × 1000 | Sáu bài minh họa tự biên soạn, khách làm ngay |
| [Làm bài](exam-1280.png) | 1280 × 900 | Chọn câu 1, đồng bộ lựa chọn và đánh dấu xem lại |
| [Kết quả](results-1280.png) | 1280 × 900 | 1 đúng, 1 sai, 8 bỏ trống; lời giải sau nộp |
| [Lịch sử](history-1280.png) | 1280 × 900 | Bản kết quả chủ động lưu trên trình duyệt |
| [Tiến bộ](progress-1280.png) | 1280 × 900 | Thống kê từ bản kết quả đã lưu |

## Kiểm tra

- `npm run build`: TypeScript và Vite build thành công trên Node 22.19.
- `npm test`: 1 test API tích hợp pass, gồm ẩn đáp án trước nộp, cách ly phiên khách, kiểm tra lựa chọn, nộp idempotent và hết giờ phía API mẫu.
- Browser: tìm kiếm không có kết quả và xóa bộ lọc; làm bài khách, chọn hai câu, đánh dấu, xác nhận nộp khi còn trống; lọc câu sai, xem lời giải, lưu kết quả, mở lịch sử và tiến bộ.
- Không ghi nhận uncaught JavaScript errors trong phiên kiểm tra. Thư viện không tràn ngang ở viewport 1440 và 390 px; trang tiến bộ không tràn ngang ở 1280 px.
- Ảnh dùng dữ liệu demo tự biên soạn, không chứa tài khoản hoặc dữ liệu cá nhân thực.

Chưa có backend Python, DB hay OAuth. API Node chỉ mô phỏng cục bộ; kiểm tra trên không chứng minh hệ thống production. Chưa đối chiếu pixel từng node Figma vì giới hạn lượt gọi connector.
