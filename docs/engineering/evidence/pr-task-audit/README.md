# Bằng chứng rà soát PR — 15/12/2026

- `pr5-ci-84fe7e9.png`: screenshot GitHub Actions thật run 49297927320, HEAD #5 84fe7e9, viewport 1440×1000; không chạy lại mã cũ.
- `history-login-1440.png`, `login-error-390.png`: frontend mã 0f05277 (tích hợp nguyên mã #7 09cb1d6), FastAPI/MySQL QA; form khách bị chuyển từ lịch sử và lỗi thiếu Google client. Không phải Google thật/UI sau login.
- `admin-queue-1440.png`, `admin-queue-1280.png`, `admin-queue-390.png`, `admin-full-1440.png`, `admin-full-390.png`: mã #11 5545d4e/725a552, UI/API chạy thật local, khóa QA tổng hợp hợp lệ, hàng đợi cô lập. Đã xác thực và enqueue/theo dõi queued; không chạy worker/crawl/PDF thật. Khóa được che bằng password input, không có dữ liệu người dùng.
- Đã xem lại toàn bộ ảnh; full-page có chiều cao dài hơn viewport. Chưa nghiệm thu E2E ingest, PDF thật hoặc mọi trạng thái lỗi. Không dùng ảnh để tuyên bố Google đăng nhập hoặc OCR hoạt động.
