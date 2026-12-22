# Nhịp học

Trang `/progress?view=rhythm` dùng API thật `GET /api/me/study-rhythm`, chỉ hiển thị dữ liệu có `source=server` và contract hợp lệ. Không fallback về fixture khi API lỗi; giữ tải/rỗng/lỗi/thử lại và xử lý 401 qua AuthProvider. User/admin xem thống kê cá nhân; khách vẫn làm bài không bắt buộc đăng nhập. Duet chỉ “Sắp ra mắt”.

`api.ts` gọi HTTP, `types.ts` định nghĩa contract, `service.ts` kiểm tra dữ liệu, `StudyRhythm.tsx` hiển thị. `activeTime.ts` đo bằng đồng hồ monotonic và `useActiveStudy.ts` chỉ được gắn trong ExamWorkspace tài khoản. Fixture cũ giữ làm dữ liệu phát triển, không được import trong sản phẩm.

Các chỉ số tuần/streak/kỷ lục lấy từ server trên toàn lịch sử, hai thẻ bài/thời gian theo năm chọn. Desktop hiển thị năm, mobile ≤760px hiển thị quý. Màu 0 xám; >0–<15, 15–<30, 30–<60, ≥60 phút; dưới một phút vẫn có màu và nhãn `<1 phút`.

Idle 60 giây; heartbeat 5 giây; một lease/tài khoản; không tính tab ẩn/blur/website mở đơn thuần; không cộng bù offline. Chi tiết quyền, hoàn thành hợp lệ, nửa đêm, giới hạn telemetry và migration tại [contract Nhịp học](../../../../docs/engineering/study-rhythm.md).

Kiểm thử: `npm run build`, `npm run test:coverage`, từ root chạy `python scripts/study_rhythm_ui_acceptance.py`. Runner UI dùng API fixture gắn banner, không thay nghiệm thu Google thật. Kết quả theo revision ghi tại PR Artifact/DOCX bàn giao.
