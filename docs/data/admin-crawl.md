# Quản trị nhập đề qua web

Chạy từ root repository, Python 3.12 theo `uv.lock`. Trang nội bộ tại `/admin/crawl` được phục vụ bởi FastAPI, tách khỏi luồng làm bài khách. Backend Google OAuth #6 đã vào develop nhưng chưa có vai trò admin; công cụ crawl chưa nối Google OAuth. API dùng khóa quản trị riêng; không đặt khóa trong Vite hoặc URL, không dùng khóa này cho người làm bài.

```powershell
# Sinh khóa ngẫu nhiên và đặt ADMIN_CRAWL_TOKEN trong môi trường API (ít nhất 32 ký tự).
# Không commit hoặc chia sẻ khóa qua log, ảnh chụp.
$env:APP_ORIGIN='http://127.0.0.1:8000'
uv run --locked python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Mở `http://127.0.0.1:8000/admin/crawl`, nhập khóa, chọn nguồn và ghi bằng chứng cho phép tải/chuyển đổi tài liệu. Danh mục chỉ lấy từ cấu hình trong `worker/`; web không cho thêm host, đường dẫn file hoặc URL seed tùy ý. Cấu hình nguồn mặc định vẫn tắt tải; căn cứ do admin nhập chỉ áp dụng tác vụ đó, không sửa trạng thái quyền của cả domain. Người vận hành chịu trách nhiệm xác minh căn cứ, không coi trường văn bản là phê duyệt xuất bản.

1. Chọn “Tìm liên kết PDF”, giới hạn 1–20 trang. Gửi chỉ tạo trạng thái `queued`, không crawl trong request HTTP.
2. Ở terminal khác, chạy `uv run --locked python -m worker.admin_jobs`. Mỗi lần xử lý một tác vụ cũ nhất rồi thoát. Chạy lại lệnh để xử lý tác vụ tiếp theo; chưa có lịch chạy hoặc daemon tự khởi động.
3. Tải lại trạng thái trên web, xem `result.pdf_urls`. Kết quả discovery chưa ghép đề–đáp án. Chọn đúng tài liệu, môn, mã đề và số câu bằng cách đối chiếu nguồn.
4. Chọn “Nhập cặp PDF để duyệt”, điền URL cùng host được phép và metadata theo contract, chạy worker tiếp. Kết quả `needs_review` chứa đường dẫn staging, số câu và cảnh báo; không có thao tác tự xuất bản.
5. Đối chiếu PDF và sửa candidate, bổ sung đoạn đọc/lời giải/quyền; xuất bản bằng CLI đã có sau khi duyệt hash theo `backend/README.md`.

API: `GET /api/admin/crawl/sources`, `GET /api/admin/crawl/jobs`, `POST /api/admin/crawl/jobs`, `GET /api/admin/crawl/jobs/{id}`. Tất cả cần `Authorization: Bearer <khóa>`. Trang HTML chỉ là bộ khung công khai, không chứa đề/đáp án/khóa. Thiếu cấu hình trả 503, sai khóa trả 401. Request ghi bị kiểm tra Origin theo `APP_ORIGIN`; không bật CORS. Khi chạy cùng frontend 5173, mở trang quản trị qua proxy cùng origin hoặc dùng API instance nội bộ riêng với Origin phù hợp.

API và worker dùng cùng thư mục dữ liệu. API đọc `IMPORT_DATA_ROOT` (mặc định `<repo>/data`); worker dùng `--data-root` nếu đổi. Job lưu trong `data/admin-jobs/`, được Git bỏ qua; không phục vụ thư mục này qua static server. Khóa chỉ tồn tại trong ô nhập trên trang đang mở. Chỉ triển khai truy cập qua HTTPS và giới hạn mạng khi vận hành ngoài loopback; chưa triển khai production.

Hàng đợi giới hạn 20 job chờ/chạy, gộp request giống nhau khi còn hoạt động, trả tối đa 100 job gần đây. Một worker giữ lock thư mục để không chạy đồng thời. Nếu process bị dừng đột ngột, job `running` và lock có thể còn: dừng/xác minh không còn process, kiểm tra dữ liệu, khôi phục lock `.worker-lock`/`.enqueue-lock` và trạng thái job bằng công cụ nội bộ trước khi gửi lại; không tự retry tác vụ không rõ đã hoàn tất. Chưa có tự phục hồi lock, hủy job, dashboard sửa candidate hoặc tài khoản admin theo người dùng. Không dùng hàng đợi file trên nhiều máy/NFS.

Nguồn Cục Quản lý chất lượng/Báo Chính phủ/trường Hà Nội/TOANMATH kế thừa danh mục đã khảo sát. Không xác nhận lại quyền hay khả năng tải thực tế trong thay đổi này. Drive/redirect, OCR, dạng câu mới và bảng đáp án nhiều mã chưa được hỗ trợ. Kiểm thử bằng mẫu tự tạo và mock mạng, chưa nghiệm thu PDF THPT thật có quyền.
