# Nhịp học — frontend

Mở **Tiến bộ → Nhịp học** (`/progress?view=rhythm`). Tổng quan điểm và bộ lọc cũ được giữ nguyên. Tính năng nằm trong `RequireAccount` hiện có, dùng chung cho user và admin, không thay đổi luồng làm bài khách.

## Dữ liệu và giới hạn

Đã kiểm tra `backend/app/statistics.py`, `backend/app/service.py` và các endpoint `/api/me/statistics`, `/api/me/attempts`. API hiện cung cấp kết quả đã kết thúc và `elapsedSeconds` tính từ thời điểm bắt đầu đến kết thúc. Không có số giây làm bài chủ động, hoạt động theo ngày cho bài đang làm hoặc xác nhận hoàn thành hợp lệ. Không dùng thời gian này để suy ra Nhịp học.

Mặc định hiển thị trạng thái chưa được API hỗ trợ; người dùng chủ động chọn **Xem bản minh họa**. Banner mock luôn hiện phía trên số liệu. Có bộ chọn dữ liệu/rỗng/lỗi và độ trễ tải. Fixture được import động, không ghi localStorage, không gửi hoạt động lên server, không tạo liên kết tới lượt làm giả. Duet chỉ hiện “Sắp ra mắt”.

`types.ts` tách kiểu dữ liệu; `service.ts` là điểm thay adapter sau này. Backend cần trả ngày `YYYY-MM-DD` theo UTC+7, giây hoạt động trong từng ngày, trạng thái bài và xác nhận `validCompletion`. Cần đủ lịch sử để tính kỷ lục/streak xuyên năm, hoặc trả chỉ số này từ server. Lịch sử bài đang làm cần biểu diễn đúng trạng thái theo ngày, không suy từ trạng thái cuối cùng. Contract hiện là đề xuất FE, chưa phải API đã được thống nhất/triển khai.

Backend tương lai cần chốt idle, tab ẩn, tạm dừng, chống cộng trùng và tiêu chí bài hợp lệ. FE này không thêm timer và không suy bài hợp lệ từ việc nộp bài. Không được đổi `source` sang dữ liệu thật trước khi có adapter và nghiệm thu contract.

## Quy tắc và kiểm tra

Ngày học chỉ tính bài có `status=completed` và `validCompletion=true`. Streak giữ chuỗi kết thúc hôm qua đến hết hôm nay; kỷ lục không bị xóa khi đứt chuỗi. Tuần từ thứ Hai đến Chủ nhật. Hai thẻ theo năm được ghi nhãn riêng với chỉ số tuần/streak hiện tại.

Heatmap desktop hiển thị năm, mobile (≤760px) hiển thị quý. Phím mũi tên lên/xuống đổi một ngày; trái/phải đổi một tuần; Home/End đầu/cuối tuần; Enter/Space chọn. Ngày tương lai bị vô hiệu. Chi tiết ngày có vùng thông báo cho trình đọc màn hình. Màu chỉ thể hiện thời gian, không đánh giá chất lượng.

Chạy `npm test` và `npm run build` trong `frontend/`. Test logic gồm UTC+7, mốc tuần, bài chưa hoàn thành/không hợp lệ, streak xuyên năm, năm nhuận, các ngưỡng màu và thời gian dưới một phút.

Kiểm tra local ngày 22/12/2026: build/typecheck và 6 test (5 logic, 1 API mẫu) qua. Lượt đầu browser gặp timeout localhost; lượt bổ sung phục vụ bản build bằng HTTP fixture riêng và đã chạy agent-browser thành công.

Sau build, chạy `python scripts/study_rhythm_ui_acceptance.py` từ root. Script tạo server loopback, API fixture user/admin có banner TEST UI, không tạo phiên đăng nhập hoặc ghi DB. Kiểm tra opt-in mock, trạng thái tải/rỗng/lỗi/retry, 4 chỉ số, ngày chỉ có bài đang làm, phím mũi tên/Home/End/Enter/Space, chọn quý/năm, tap và viewport 1440/1280/390 không tràn ngang. Kết quả JSON và 8 ảnh chụp ứng dụng thật nằm trong `artifacts/study-rhythm-ui/`. CI chạy cùng script và upload trong `acceptance-evidence`. Đây là kiểm tra FE bằng fixture, chưa nghiệm thu Google, dữ liệu thật hoặc cảm ứng trên thiết bị vật lý. Trạng thái CI và link PR Artifact theo revision nằm tại PR #32.
