# Quản trị nhập đề qua web

Công cụ tại `/admin/crawl` chỉ dành cho tài khoản Google có quyền admin. Không còn ô nhập khóa hoặc xác thực `ADMIN_CRAWL_TOKEN`; khóa cũ và header Bearer không cấp quyền. Luồng làm bài khách vẫn hoạt động như trước.

## Cấu hình và mở trang

1. Cấu hình Google OAuth theo [hướng dẫn](../engineering/google-auth.md), MySQL và `APP_ORIGIN=http://127.0.0.1:5173` cho local. Backend không tự nạp `.env`; launcher local hoặc terminal phải cấp các biến môi trường.
2. Đặt `ADMIN_GOOGLE_EMAILS` trong cấu hình **server**, gồm các Gmail được phép, phân cách bằng dấu phẩy. Không đưa địa chỉ quản trị thật hoặc credentials vào mã, ảnh hay Git. Ví dụ tổng hợp: `admin@example.test` chỉ minh họa cú pháp; quyền admin thực tế chỉ chấp nhận địa chỉ kết thúc bằng `@gmail.com` đã được Google xác minh.
3. Chạy FastAPI cổng 8000 và `npm run dev` trong `frontend/`; đăng nhập Google tại `http://127.0.0.1:5173`. Local chỉ dùng `COOKIE_SECURE=false` cho HTTP loopback. Dev/preview proxy chuyển cả `/api` và `/admin` về FastAPI.
4. Admin có nút **Crawl dữ liệu** trong điều hướng chính và menu tài khoản. Bấm để mở trang; danh mục và tác vụ tự tải, không cần khóa hoặc bước kết nối. Các trường tạo tác vụ và quy trình bên dưới giữ nguyên.

Role trả tại `/api/auth/me`: `admin` khi Gmail khớp allowlist, `user` cho tài khoản khác. So khớp không phân biệt hoa/thường; không gộp dấu chấm hoặc alias `+`. Danh tính gắn `google_sub`, chỉ cập nhật email từ claims đã xác minh khi đăng nhập; không liên kết tài khoản theo email. Không cần đổi schema. Xóa Gmail khỏi cấu hình rồi restart API để thu hồi quyền, kể cả phiên đang tồn tại.

Danh mục nguồn chỉ lấy từ `worker/`; web không cho thêm host, đường dẫn file hoặc URL seed tùy ý. Cấu hình nguồn mặc định vẫn tắt tải; căn cứ do admin nhập chỉ áp dụng tác vụ đó. Người vận hành phải xác minh căn cứ, không coi trường văn bản là phê duyệt xuất bản.

Giao diện đăng nhập Google hiện có được giữ nguyên; chỉ bổ sung đích quay lại `/admin/crawl` trong allowlist điều hướng.

## Tạo và xử lý tác vụ

1. Chọn “Tìm liên kết PDF”, giới hạn 1–20 trang. Gửi chỉ tạo trạng thái `queued`, không crawl trong request HTTP.
2. Ở terminal khác, chạy `uv run --locked python -m worker.admin_jobs`. Mỗi lần xử lý một tác vụ cũ nhất rồi thoát. Chạy lại lệnh để xử lý tác vụ tiếp theo; chưa có lịch chạy hoặc daemon tự khởi động.
3. Tải lại trạng thái trên web, xem `result.pdf_urls`. Kết quả discovery chưa ghép đề–đáp án. Chọn đúng tài liệu, môn, mã đề và số câu bằng cách đối chiếu nguồn.
4. Chọn “Nhập cặp PDF để duyệt”, điền URL cùng host được phép và metadata theo contract, chạy worker tiếp. Kết quả `needs_review` chứa đường dẫn staging, số câu và cảnh báo; không có thao tác tự xuất bản.
5. Đối chiếu PDF và sửa candidate, bổ sung đoạn đọc/lời giải/quyền; xuất bản bằng CLI đã có sau khi duyệt hash theo `backend/README.md`.

## Quyền truy cập và vận hành

API: `GET /api/admin/crawl/sources`, `GET /api/admin/crawl/jobs`, `POST /api/admin/crawl/jobs`, `GET /api/admin/crawl/jobs/{id}`. Mỗi request kiểm tra cookie phiên Google và role phía server. Khách/phiên hết hạn trả 401; user thường hoặc Gmail không còn trong allowlist trả 403. Trang HTML cũng được bảo vệ, người không có quyền không nhận form tạo tác vụ. Trang báo lỗi có liên kết đăng nhập/về thư viện; không chứa dữ liệu hàng đợi. Header do client tự khai role/email không có hiệu lực.

Request ghi phải có `Origin` khớp `APP_ORIGIN`, kể cả khi không có Fetch Metadata; cross-site bị từ chối, không bật CORS. Khi phiên hết hạn trong trang đang mở, giao diện ẩn workspace và yêu cầu đăng nhập lại. Lỗi tải thông thường có nút thử lại.

API và worker dùng cùng thư mục dữ liệu. API đọc `IMPORT_DATA_ROOT` (mặc định `<repo>/data`); worker dùng `--data-root` nếu đổi. Job lưu trong `data/admin-jobs/`, được Git bỏ qua; không phục vụ thư mục này qua static server. Thay đổi này không mở các đường dẫn admin public: Caddy/Vercel vẫn giữ chính sách mạng nội bộ đã có; nút admin không thay quyền truy cập hạ tầng. Chưa triển khai production hoặc nghiệm thu crawl PDF thật.

Hàng đợi giới hạn 20 job chờ/chạy, gộp request giống nhau khi còn hoạt động, trả tối đa 100 job gần đây. Một worker giữ lock thư mục để không chạy đồng thời. Nếu process bị dừng đột ngột, job `running` và lock có thể còn: dừng/xác minh không còn process, kiểm tra dữ liệu, khôi phục lock `.worker-lock`/`.enqueue-lock` và trạng thái job bằng công cụ nội bộ trước khi gửi lại; không tự retry tác vụ không rõ đã hoàn tất. Chưa có tự phục hồi lock, hủy job, dashboard sửa candidate hoặc dashboard quản lý vai trò người dùng. Không dùng hàng đợi file trên nhiều máy/NFS.

Nguồn Cục Quản lý chất lượng/Báo Chính phủ/trường Hà Nội/TOANMATH kế thừa danh mục đã khảo sát. Không xác nhận lại quyền hay khả năng tải thực tế trong thay đổi này. Drive/redirect, OCR, dạng câu mới và bảng đáp án nhiều mã chưa được hỗ trợ. Kiểm thử bằng mẫu tự tạo và mock mạng, chưa nghiệm thu PDF THPT thật có quyền.

## Giao diện theo SVG ngày 22/12/2026

Nguồn thiết kế local: `docs/design/admin-crawl/v2/` và các SVG trong `fig-handoff/`. Số liệu trong thiết kế không được đưa vào UI như dữ liệu thật. Thanh điều hướng giữ **Crawl dữ liệu** sau **Tiến bộ**, chỉ admin; trang server vẫn kiểm tra quyền trước khi trả HTML và từng API vẫn kiểm tra phiên/quyền/Origin.

Form giữ đủ nguồn, thao tác, căn cứ quyền, giới hạn trang 1–20, URL PDF đề/đáp án cùng mã đề, số câu dự kiến và JSON metadata theo contract. Chọn liên kết discovery làm đề/đáp án chỉ điền form, chưa tạo tác vụ mới. Mã đề nằm trong `exam.exam_code` của JSON, không thêm trường ngoài contract. Khi nhập cặp PDF, giới hạn trang discovery bị khóa vì không áp dụng.

| Giao diện | Hoạt động hiện có | Cần API/worker bổ sung |
| --- | --- | --- |
| Tạo crawl/nhập PDF | POST tác vụ; worker riêng xử lý, không xuất bản | Chưa nghiệm thu nguồn/PDF thật có quyền |
| Tiến độ | Trạng thái queued/running/discovered/needs_review/failed từ server | Chưa có số trang/ảnh hoàn thành và tổng, ETA; không hiển thị phần trăm giả |
| Hàng đợi | Sắp FIFO theo created_at, tìm tên/ID, lọc trạng thái, mở chi tiết; giới hạn 20 chờ/chạy | Hủy/retry, daemon, phục hồi lock, vận hành nhiều máy chưa có |
| OCR đối chiếu | Chọn tối đa 10 PNG/JPEG/WebP, 10 MB/ảnh để xem local theo thứ tự; xoay/phóng to, báo lỗi; giải phóng object URL | Upload/lưu ảnh server, job OCR, confidence/vùng cảnh báo, chỉnh và lưu text, TXT, xác nhận mọi ảnh và chuyển kiểm duyệt chưa có; các nút này bị khóa |

Giới hạn ảnh chỉ áp dụng xem local trong phiên này, chưa phải contract upload. Ảnh không được gửi lên server. Không tự suy đoán văn bản/đáp án. Trạng thái `needs_review` vẫn bàn giao bằng candidate/CLI như trước, chưa có dashboard duyệt. Tải lại trạng thái là thao tác thủ công; API trả tối đa 100 tác vụ gần đây. Khi hết quyền/phiên, UI ẩn workspace và xóa nội dung ảnh preview, dữ liệu trong bộ nhớ.

QA dùng ứng dụng build thật với API fixture có banner; chứng minh tương tác và responsive, không thay kiểm thử OAuth/MySQL/worker với tài liệu thật. Báo cáo và screenshot publish qua PR Artifacts.

## Đường ống phân tầng nhập đề (DOCX / PDF text / Gemini Vision tùy chọn / Tesseract)

Để khắc phục nhận diện sai công thức Toán/Lý/Hóa 2 chiều, chữ viết tay trên đề chụp và cắt nhầm hình minh họa mà không tốn hạn mức AI cho tài liệu chuẩn, `/admin/crawl` xử lý theo 3 tầng:

1. **Tầng 1 (0 RPD, nội bộ):**
   - **File Word `.docx`:** đọc trực tiếp XML + chuyển công thức OMML sang LaTeX (`\(...\)`) và trích xuất nguyên ảnh nhúng cho từng câu hỏi (`worker/docx_parser.py`). Luôn ưu tiên xử lý nội bộ kể cả khi đã cấu hình `GEMINI_API_KEY`.
   - **PDF có lớp text sạch (môn không nhiều công thức 2 chiều như Tiếng Anh, Lịch sử, Địa lý):** trích xuất trực tiếp bằng `pypdf`, 0 RPD.
2. **Tầng 2 (tùy chọn, ~1–2 RPD/đề — `worker/gemini_vision.py`):**
   - Chỉ kích hoạt khi server có biến môi trường `GEMINI_API_KEY` (khuyến nghị tạo ở **Google AI Studio Project riêng** với `gwen-reviewer` để tách biệt hoàn toàn hạn mức RPD).
   - Gộp nhiều trang trong 1 request (mặc định `GEMINI_OCR_BATCH_PAGES=2`, model `GEMINI_OCR_MODEL=gemini-2.5-flash`, tắt `thinkingBudget` trên `gemini-2.5-*` để tránh vượt timeout/cắt ngắn JSON), gửi khóa qua header `x-goog-api-key` (không đưa vào URL, không ghi log, không lộ qua API).
   - Bỏ qua hoàn toàn nét bút chì/khoanh tay của thí sinh, chuẩn hóa công thức sang KaTeX LaTeX, giữ nguyên số thứ tự câu gốc và **vẽ lại hoàn toàn hình vẽ/đồ thị/bảng biến thiên dưới dạng SVG vector sạch** (không bao giờ cắt ảnh chụp trực tiếp trang đề gốc để tránh lộ đáp án đã khoanh cho người làm bài).
   - Khi gặp `HTTP 429` (hết hạn mức), dừng gọi AI ngay (**0 lần retry**) và chuyển về Tầng 3 kèm cảnh báo rõ.
3. **Tầng 3 (0 RPD, dự phòng):**
   - Tự động fallback sang `pypdf` + Tesseract OCR nội bộ khi chưa bật `GEMINI_API_KEY` hoặc khi Vision AI lỗi/hết quota; tuyệt đối không gắn ảnh chụp trang đề gốc làm hình minh họa (các câu cần hình sẽ được đánh dấu để admin tải hình sạch riêng).
   - Endpoint `GET /api/admin/crawl/capabilities` (chỉ admin) trả trạng thái bật/tắt Vision AI và tên model cho giao diện Bước 1, tuyệt đối không trả giá trị khóa.
