# Worker nhập đề THPT

Admin có thể tạo tác vụ discovery/nhập PDF và xem trạng thái qua `/admin/crawl`. API chỉ ghi hàng đợi, chạy `uv run --locked python -m worker.admin_jobs` từ root để xử lý một tác vụ. Xem [hướng dẫn quản trị](../docs/data/admin-crawl.md); không tự duyệt hoặc xuất bản.

Worker CLI chạy ngoài API, dùng Python 3.12. Hỗ trợ nguồn đề chính thức (`official`), đề thử trường (`school_trial`), đề thử tỉnh (`provincial_trial`). Đã cấu hình trang nguồn thật của Cục Quản lý chất lượng, Báo Chính phủ, trường thuộc hệ thống giáo dục Hà Nội và nguồn tổng hợp TOANMATH; chưa xác minh quyền số hóa/xuất bản từng tài liệu. Không có job định kỳ hay dịch vụ triển khai.

## Danh mục nguồn đã kiểm tra

| Cấu hình | Nguồn | Vai trò và tình trạng |
| --- | --- | --- |
| `source.example.json` | [Cục Quản lý chất lượng — Bộ GDĐT](https://vqa.moet.gov.vn/vi/news/tin-tuc-su-kien/cong-bo-dap-an-cac-mon-thi-cua-ky-thi-tot-nghiep-thpt-2025-208.html) | Ưu tiên đáp án chính thức; liên kết ra thư mục Drive, chưa có adapter Drive |
| `sources/government-answers-2025.json` | [Báo Chính phủ](https://baochinhphu.vn/dap-an-tat-ca-mon-thi-tot-nghiep-thpt-2025-102250706155659245.htm) | Đối chiếu thông tin Bộ công bố |
| `sources/hanoi-survey.json` | [THPT Nguyễn Quốc Trinh đăng tài liệu Sở Hà Nội](https://thptnguyenquoctrinh.hanoi.edu.vn/thi-va-tuyen-sinh/de-thi-va-dap-an-ky-thi-khao-sat-chat-luong-khoi-11-12-nam-hoc-2024-2025-cua-so/ct/21706/24134) | Có đáp án PDF/XLSX khảo sát; cần chọn đúng khối 12, môn và mã đề |
| `sources/socson-survey.json` | [THPT Sóc Sơn](https://thptsocson.hanoi.edu.vn/hoat-dong-chuyen-mon/cmb/980/1) | Nguồn trường; chọn bài khảo sát khối 12, không lấy danh sách học sinh |
| `sources/toanmath-long-an-2025.json` | [TOANMATH — đề thử Long An](https://toanmath.com/2025/05/de-thi-thu-tot-nghiep-thpt-nam-2025-mon-toan-so-gddt-long-an.html) | Nguồn tổng hợp phụ để đối chiếu, không phải cơ quan chính thức; Toán mới chưa được parser hỗ trợ đầy đủ |

Kiểm tra trang công bố ngày 14/12/2026 bằng công cụ web. Đây là xác minh liên kết/nội dung trang, chưa phải chạy crawler hay kiểm chứng toàn bộ PDF. Không có số liệu so sánh lưu lượng để xếp hạng “nhiều người dùng”. Danh mục TOANMATH có phản hồi xác minh truy cập; không vượt chống bot. Các nguồn vẫn mặc định `download_allowed: false` và không chứa URL PDF/mã đề giả.

## Cài và chạy

Chạy từ root repository trong môi trường Python riêng:

```powershell
uv sync --locked
Copy-Item worker/source.example.json data/normalized/source.local.json
uv run --locked python -m worker discover data/normalized/source.local.json --max-pages 10
# Sau khi thêm cặp PDF đã đối chiếu và metadata đề vào cấu hình:
uv run --locked python -m worker ingest data/normalized/source.local.json
# PDF tự tạo/được phép đã nằm local:
uv run --locked python -m worker ingest data/normalized/source.local.json --local
uv run --locked python -m unittest discover -s worker/tests -v
```

File mẫu là cấu hình discovery có URL thật, cố ý chưa bật tải. Có thể copy một file trong `worker/sources/` thay mẫu mặc định. Ghi bằng chứng quyền tải/chuyển đổi và bật `download_allowed` sau xác minh. Muốn ingest, bổ sung `exam_pdf.url`, `answer_pdf.url`, `expected_count` và `exam` theo contract (id, version, title, subject, exam_code, duration_seconds, scoring_policy); chỉ điền từ cặp tài liệu đã đối chiếu. Tạo cấu hình riêng cho từng mã đề. `path` trong hai mục PDF chỉ dùng với `--local`, vẫn giữ URL gốc trong provenance. Lưu cấu hình thực ở `data/normalized/` để được Git bỏ qua. Discovery không yêu cầu metadata đề; ingest từ cấu hình chỉ có trang nguồn sẽ báo thiếu cặp PDF.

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
