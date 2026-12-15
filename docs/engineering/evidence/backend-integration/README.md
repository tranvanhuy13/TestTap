# Bằng chứng tích hợp FastAPI và frontend

Chụp từ ứng dụng chạy thật ngày 14/12/2026 bằng agent-browser 0.45.0, trên mã nguồn đi cùng commit chứa bộ ảnh này. React/Vite cổng 5173 proxy đến FastAPI cổng 8000. Dùng SQLite cô lập và câu hỏi tự tạo; không phải bằng chứng MySQL production hoặc nội dung đã duyệt cho xuất bản thực tế. Không lưu database, cookie hay token vào Git.

| Ảnh | Viewport | Trạng thái đã kiểm tra |
| --- | --- | --- |
| library-1440.png | 1440 × 1000 | Danh sách đề từ Python API, bộ lọc môn |
| attempt-1440.png | 1440 × 1000 | Chọn B, reload và đáp án vẫn được lưu trên server |
| results-1440.png | 1440 × 1000 | Nộp qua API, 1/1 đúng, điểm 10/10 và lời giải |
| history-1440.png | 1440 × 1000 | Chủ động lưu kết quả và xem lịch sử thiết bị |
| expired-1440.png | 1440 × 1000 | Đề test 5 giây tự nộp; 0 đúng, 1 bỏ trống, thời gian 00:05 |
| expired-1280.png | 1280 × 900 | Cùng kết quả hết giờ trên desktop nhỏ |

Đã kiểm tra thêm màn hình kết quả ở 390 × 844: documentWidth = viewport = 390, không tràn ngang. Không có lỗi JavaScript được agent-browser báo trong luồng kiểm tra. Chưa kiểm tra đầy đủ bàn phím/screen reader, lỗi mạng trong lúc lưu hoặc độ trễ đồng hồ. MySQL local không chạy do Docker daemon chưa hoạt động; ca lock đồng thời được giao cho CI MySQL riêng. Tài khoản và lịch sử theo tài khoản chưa triển khai.
