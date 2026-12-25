# OCR local và bản nháp văn bản

Nguồn triển khai: develop c34d9a1 (PR #34). Không tự xuất bản hoặc chuyển text bất kỳ thành đề JSON.

## Dependency và chạy local

`uv sync --locked`; cài Tesseract 5 và bộ ngôn ngữ `vie`, `eng` theo [hướng dẫn Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation). Ubuntu: `apt-get install tesseract-ocr tesseract-ocr-vie`. Windows cần cài engine riêng và đặt `TESSERACT_CMD` đến executable tin cậy. Không nhận đường dẫn engine từ request. API/worker cùng cấu hình engine; kiểm tra `tesseract --list-langs` trước vận hành.

Chạy migration hiện có `uv run --locked python -m backend.app.cli migrate` trên MySQL QA trước. Migration `Base.metadata.create_all` thêm bảng `ocr_jobs`, không sửa bảng người dùng/lượt làm. API dùng `DATABASE_URL` MySQL và `IMPORT_DATA_ROOT` riêng tư, cùng giá trị với worker. Chạy từng lượt `uv run --locked python -m worker.admin_jobs --data-root <private-root>`; chung khóa `.worker-lock`, không chạy nhiều máy. Lock còn sau crash phải kiểm tra tiến trình và trạng thái running trước khi phục hồi thủ công; không tự xóa lock.

Container bổ sung Tesseract/vie, profile ops có import-worker one-shot 1 CPU/1 GiB/64 PID, không daemon tự chạy. Chỉ người vận hành được cấp quyền mới chạy; thay đổi này không deploy. Giới hạn bộ nhớ container áp dụng cho giải mã ảnh/PDF; Tesseract timeout 90 giây/trang, một thread. Chưa có timeout riêng cho native decoder hoặc quota tổng dung lượng lưu lâu dài; cần hardening và nghiệm thu trước mở upload production.

## Contract HTTP

Mọi route `/api/admin/crawl/ocr` kiểm tra phiên admin. Ghi bắt buộc Origin khớp `APP_ORIGIN`, giữ kiểm tra cross-site. Response không cache. Lỗi dùng cấu trúc `{message: string}` hiện có, HTTP 401/403/404/409/413/422.

- GET `/capabilities`: available/message; thiếu engine hoặc vie+eng khóa upload UI.
- GET root: tối đa 100 job mới nhất; GET `/{id}`: chi tiết và tiến độ.
- POST root: JSON `{rights_evidence, files:[{data:base64}]}` theo thứ tự. Không gửi tên/path người dùng; API sinh UUID/tên nội bộ, kiểm tra chữ ký thực; worker kiểm tra decoder/file hỏng.
- Tối đa 10 file PNG/JPEG/WebP/PDF, 10 MiB/file, 50 MiB tổng, 70 MiB JSON truyền tải, 20 trang tổng, 20 triệu pixel/trang. PDF raster 144 DPI. Ảnh động bị chặn.
- GET `/{id}/files/{index}`: bản gốc dạng attachment; GET `/{id}/pages/{index}/image`: PNG riêng tư để đối chiếu.
- POST `/{id}/pages/{index}`: `{text, confirmed}`; giữ `original_text` bất biến và `edited_text` riêng, tối đa 2 triệu ký tự/trang. Sửa sau đối chiếu phải xác nhận lại; trang OCR lỗi không được xác nhận.
- GET `/{id}/text`: TXT UTF-8, phân trang bằng form feed, chỉ dùng kết quả có thật. Không phải JSON đề.
- POST `/{id}/retry`: chỉ failed/partial_failed, dùng lại hàng đợi; giữ bản sửa/xác nhận của trang thành công, chỉ nhận dạng lại trang lỗi.
- POST `/{id}/review`: chỉ needs_review với mọi trang đã xác nhận, không có lỗi trang/file; chuyển `text_review`, không xuất bản.

Trạng thái queued → running → needs_review/partial_failed/failed → text_review. Tiến độ gồm completed/total (null khi chưa biết tổng); không phần trăm/ETA giả. Lỗi file giữ các trang tốt. Không cung cấp confidence/vùng vì cấu hình engine chỉ xuất plain text; không suy đoán công thức/bảng/đáp án.

Hàng đợi OCR lưu MySQL, file riêng tư ở `<root>/ocr/<uuid>`, chung giới hạn 20 queued/running với crawl. Upload trùng căn cứ quyền và bytes trong job active trả job hiện có. Crawl cũ giữ hàng đợi file để tương thích #34. Discovery có tiến độ số trang tải được và retry job failed. Ingest PDF text vẫn qua validator đáp án/mã đề/JSON và duyệt riêng.

## Giới hạn nghiệm thu

Đã có OCR thật tiếng Việt/Anh, PNG và PDF hai trang, file hỏng và giữ trang tốt. API test quyền/Origin, chống trùng, lưu sửa/TXT/chuyển duyệt và worker persistence dùng ảnh tự tạo; mock engine chỉ bổ sung cho test API, không dùng trong sản phẩm. UI screenshot API fixture, không xác nhận Google thật. Chưa nghiệm thu nguồn PDF thật có quyền, cảm ứng vật lý, upload production, quota lưu trữ, hard timeout decoder hoặc crash recovery tự động. Chưa có trình biên tập JSON đề từ bản nháp text; bước xuất bản vẫn dùng quy trình JSON đã duyệt hiện hữu.

## Cập nhật tác vụ theo URL

Crawl admin yêu cầu `page_url` HTTPS thuộc host nguồn đã chọn. Mỗi request tạo một tác vụ cho đúng URL đó; max_pages cố định 1. Worker chỉ đọc trang này, liệt kê liên kết có đuôi .pdf và không tải trang HTML/PDF liên kết khi discovery. Các URL PDF không có đuôi .pdf chưa được nhận diện trong chế độ này. Robots và kiểm tra địa chỉ/host vẫn áp dụng. Request giống nhau đang active vẫn chống trùng; URL khác là job khác.

Bỏ trường căn cứ bắt buộc ở UI crawl/OCR. API vẫn nhận rights_evidence tùy chọn (mặc định rỗng, tối đa 4000 ký tự) để giữ tương thích dữ liệu; không tự tạo bằng chứng hay đổi trạng thái quyền/duyệt/xuất bản. Cặp PDF vẫn cần đáp án đúng mã và validator trước xuất bản.
