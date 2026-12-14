# Worker nhập đề THPT

Worker CLI chạy ngoài API, dùng Python 3.12. Hỗ trợ nguồn đề chính thức (`official`), đề thử trường (`school_trial`), đề thử tỉnh (`provincial_trial`) qua cấu hình từng nguồn; chưa có danh mục nguồn thực tế đã xác minh quyền. Không có job định kỳ hay dịch vụ triển khai.

## Cài và chạy

Chạy từ root repository trong môi trường Python riêng:

```powershell
python -m pip install -r backend/requirements.lock -r worker/requirements.txt
Copy-Item worker/source.example.json data/normalized/source.local.json
python -m worker discover data/normalized/source.local.json --max-pages 10
python -m worker ingest data/normalized/source.local.json
# PDF tự tạo/được phép đã nằm local:
python -m worker ingest data/normalized/source.local.json --local
python -m unittest discover -s worker/tests -v
```

File mẫu cố ý chưa bật tải. Thay host/seed URL, cặp URL PDF đề–đáp án, metadata, số câu dự kiến, mã đề; ghi bằng chứng quyền tải/chuyển đổi và bật `download_allowed` sau xác minh. Tạo cấu hình riêng cho từng mã đề. `path` chỉ dùng với `--local`, vẫn giữ URL gốc trong provenance. Lưu cấu hình thực ở `data/normalized/` để được Git bỏ qua.

Discovery theo liên kết HTML (`a`, `iframe`, `embed`), có giới hạn trang và hàng đợi; không thực thi JavaScript. Kết quả chỉ là URL ứng viên tại `data/extracted/discovered.json`, chưa tự suy luận môn, năm, mã đề hoặc ghép tài liệu đáp án. Người vận hành chọn cặp tài liệu rồi chạy ingest.

Crawler chỉ nhận HTTPS trên host khai báo, kiểm tra địa chỉ công khai, không theo redirect, không dùng proxy từ môi trường. Nếu nguồn dùng CDN cần khai báo host và URL cuối đã kiểm tra. Kiểm tra DNS này không thay thế firewall egress; chỉ vận hành với cấu hình nguồn do người quản trị tin cậy. Robots không đọc được (kể cả 404) thì dừng để kiểm tra thủ công. Khoảng cách tối thiểu 2 giây, tăng theo crawl-delay/request-rate; timeout 30 giây, tối đa 3 lần thử cho lỗi mạng/429/5xx. Không vượt đăng nhập, paywall hoặc chống bot. PDF giới hạn 25 MB và 200 trang; chạy parser trong tiến trình/container giới hạn RAM/CPU khi đưa vào vận hành với tài liệu ngoài.

## Đầu ra và chống trùng

- `data/raw/<sha256>.pdf`: PDF gốc, dùng chung khi trùng nội dung.
- `data/extracted/<import-key>.json`: text từng trang, dấu hiệu scan/đồ họa.
- `data/normalized/<config-hash>.job.json`: trạng thái và lỗi, URL, thời điểm lấy, checksum cả đề và đáp án.
- `data/normalized/<import-key>.json`: envelope staging gồm candidate, cảnh báo, provenance và phiên bản parser. Khóa nhập phụ thuộc cả checksum đề, đáp án, cấu hình và phiên bản parser. Tải lại để phát hiện nội dung URL đã đổi; không nhân đôi output nếu nội dung giống.

Lỗi được lưu `failed`; kết quả luôn `needs_review`. Chạy lại cùng config cập nhật báo cáo job, giữ output theo hash. Không gửi PDF/JSON có đáp án vào thư mục frontend/public hay commit dữ liệu thu thập. Không phục vụ thư mục data qua web.

## Giới hạn parser và duyệt

Parser v1 nhận `Câu 1.`/`Question 1.` và lựa chọn `A.`…`D.` (hoặc dấu `)`). PDF đáp án phải có mã đề và từng dòng rõ ràng `1: B` (cũng nhận `1. B`, `1- B`). Bảng nhiều cột/nhiều mã đề chưa hỗ trợ; cần bổ sung adapter theo mẫu nguồn và test trước khi dùng. Thiếu/lệch mã đề hoặc trùng đáp án thì không ghép đáp án. Thiếu câu/đáp án và sai thứ tự được báo lỗi. Chưa OCR; chưa hỗ trợ dạng đúng–sai/trả lời ngắn hoặc suy luận lời giải.

Text gốc từng trang và PDF được giữ để rà đoạn đọc chung, công thức, hình và bảng. Parser đánh dấu trang có XObject nhưng không cam kết nhận diện mọi loại đồ họa; mọi bộ đều bắt buộc kiểm tra trực quan. Không tự gán đoạn đọc vào câu. Header/footer có thể còn trong lựa chọn, cần sửa khi duyệt.

Envelope staging cố ý khác `contracts/schemas/exam-import.schema.json`: đáp án thiếu là null, lời giải trống, không hợp lệ để xuất bản. Người phụ trách đối chiếu toàn bộ PDF, sửa candidate/đoạn đọc, bổ sung lời giải và quyền nguồn. Sau đó lấy riêng candidate thành package, validate theo schema, duyệt lời giải, duyệt hash bằng quy trình `backend/app/cli.py` (xem backend/README.md). Không đổi `review.status` thành approved nếu chưa kiểm tra. Worker không có lệnh tự duyệt hoặc xuất bản.

Kiểm thử dùng PDF tự tạo, không dùng đề thu thập. Chưa xác minh end-to-end với PDF THPT thực tế có quyền; độ chính xác cho từng nguồn phải được đo sau khi có mẫu phù hợp. Thư viện pypdf chỉ trích text, không OCR: https://pypdf.readthedocs.io/en/6.1.0/user/extract-text.html.
