# Rà soát triển khai Crawl/OCR

Nguồn: develop `c34d9a1`, đã gồm PR #34. Worktree riêng `artifacts/crawl-ocr`, nhánh `codex/feature/crawl-ocr`; workspace gốc giữ nguyên thay đổi chưa commit.

| Thành phần | Tái sử dụng | Cần bổ sung |
| --- | --- | --- |
| UI #34 | Điều hướng admin, discovery, nhập cặp PDF, lọc/FIFO, xem ảnh local, xử lý hết phiên | Upload thật, polling tiến độ, retry, đối chiếu kết quả server, lưu sửa/TXT/chuyển duyệt |
| API admin | require_admin, kiểm tra Origin, danh mục nguồn, create/list/detail | Endpoint OCR/file riêng tư, draft, TXT, retry; lỗi có cấu trúc |
| Worker crawl | Host allowlist, robots, timeout/retry, checksum, parser và chặn xuất bản | Tiến độ thực theo đơn vị xử lý |
| Hàng đợi | Tối đa 20 queued/running, chống trùng request, khóa một worker | OCR cùng giới hạn/khóa; trạng thái từng trang; phục hồi có kiểm soát |
| Dữ liệu | SQLAlchemy/MySQL, migration cộng thêm | Bảng OCR job/page, bản gốc và bản sửa riêng, xác nhận từng trang |
| Xuất bản | Validator JSON/đáp án/mã đề và duyệt riêng | OCR text không đi thẳng vào parser hay xuất bản |

## Contract dự kiến cần kiểm chứng

- Tối đa 10 file, 10 MiB/file, 50 MiB/request, 20 trang tổng, 20 triệu pixel/trang. PNG/JPEG/WebP và PDF; xác minh decoder, không tin MIME/tên file.
- Engine local dự kiến Tesseract `vie+eng`, raster PDF bằng PDFium; subprocess timeout, giới hạn pixel trước decode/raster, không shell hoặc đường dẫn từ tên upload.
- Trạng thái OCR: queued/running/needs_review/partial_failed/failed; lỗi từng trang giữ kết quả thành công. Văn bản sửa không ghi đè OCR gốc.
- Chỉ chuyển bản nháp text sang kiểm duyệt khi mọi trang thành công, đã xác nhận và không còn lỗi bắt buộc. Không coi đây là JSON đề hợp lệ.
- Mọi endpoint file, trang, text, sửa, TXT và chuyển duyệt kiểm tra admin; thao tác ghi giữ Origin. File riêng tư ngoài static root, ID do server sinh.

## Trạng thái kiểm chứng

- Đã đọc PR #34 qua GitHub connector: merged, head `2608eca`, merge `c34d9a1`.
- Đã fetch develop và tạo worktree riêng; chưa sửa mã sản phẩm.
- Không tìm thấy `tesseract` trong PATH hoặc thư mục cài đặt chuẩn. Chưa kết luận engine không tồn tại ở vị trí khác.
- Chưa có kiểm thử OCR thật, migration, UI hay PR mới. Không có bằng chứng hoàn tất; các thao tác OCR vẫn khóa như #34.

## Cập nhật triển khai

Đã thêm API/worker/UI OCR thật, MySQL ocr_jobs, dependency Pillow/PDFium, Tesseract container và worker one-shot. Đã chạy OCR thật trong Ubuntu local; xem docs/data/ocr-local.md để biết contract và giới hạn hiện tại. Các ghi chú “chưa sửa mã/chưa OCR” bên trên là snapshot rà soát ban đầu. CI/PR artifact theo HEAD cuối được ghi trong mô tả PR.

Browser acceptance cập nhật PASS 14 nhóm trên mã sản phẩm b600b4c (fixture API có nhãn, không phiên Google thật). Đã sửa test preview local cũ sang luồng kết quả OCR, không bỏ assertion về quyền, form, hàng đợi hoặc hết phiên. #34 merged: SHA remote 2608eca khớp head, ancestor origin/develop, không PR mở dùng head/base; đã xóa remote bằng lease và đọc lại không còn. Giữ local/worktree.
