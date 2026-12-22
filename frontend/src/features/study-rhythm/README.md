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

Kiểm tra local ngày 22/12/2026: build/typecheck và 6 test (5 logic, 1 API mẫu) qua. Browser agent-browser mở localhost bị `ERR_CONNECTION_TIMED_OUT`, nên chưa xác minh trực quan, thao tác bàn phím/cảm ứng, responsive bằng trình duyệt hoặc tài khoản thật user/admin. Không có screenshot chạy thật. Chưa push, tạo PR hoặc xác minh CI remote trong lượt này.
