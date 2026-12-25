# Crawl theo website

## Rà soát trước triển khai

Nền mã 8db4a00 (PR38, phụ thuộc PR37); develop hiện tại 2da8409. Hai PR còn mở; không ghi đè workspace gốc đang có thay đổi chưa commit.

| Công đoạn | Tái sử dụng | Bổ sung trong lượt này |
| --- | --- | --- |
| HTTP/admin | Phiên admin, Origin, danh mục nguồn | Lệnh `site_import`, chỉ URL bài đã cấu hình |
| Hàng đợi | FIFO, chống trùng, giới hạn 20, một worker | Cùng slot crawl xử lý toàn bộ tải/OCR |
| Tải | HTTPS, host cụ thể, robots, timeout/retry/kích thước | Giới hạn HTML 5 MB và ảnh theo contract OCR |
| Chính phủ | Engine OCR vie+eng | Tách mục 401 khỏi mã khác; ảnh đề theo DOM, bảng đáp án riêng |
| ZIM | Engine OCR, ảnh gốc/so sánh/TXT | 4 ảnh đề, ảnh đáp án; tách HTML lời giải và đáp án ứng viên |
| Bản nháp | MySQL OcrJob và file riêng tư | Liên kết crawl–OCR, provenance, lỗi từng tài liệu, cổng JSON |
| Xuất bản | Validator nguồn/review/hash hiện tại | Không tự xuất bản hoặc sửa hai ExamVersion local đã có |

Các URL nguồn không phải chứng nhận quyền phân phối. Không thêm lại trường căn cứ bắt buộc cho crawl/OCR.

## Contract và cách vận hành

Chọn nguồn “Báo Chính phủ — Tiếng Anh 2023 / 401” hoặc “ZIM — Tiếng Anh 2024 / 401”, bấm “Dùng URL mẫu của nguồn”. Lệnh `site_import` dùng đúng URL cấu hình trong `worker/site_adapters.py`; mỗi URL một tác vụ. Các nguồn cũ vẫn dùng discovery/PDF text. Không nhận host, parser hoặc đường dẫn file từ request.

`POST /api/admin/crawl/jobs` nhận `{source_id, command:"site_import", page_url, max_pages:1}`. HTTP chỉ enqueue; worker `python -m worker.admin_jobs --data-root <IMPORT_DATA_ROOT>` xử lý một tác vụ trong lock hiện có. Không chạy thêm worker riêng cho adapter. Giữ root file riêng tư và cùng MySQL với API; không dùng SQLite cho ứng dụng. SQLite chỉ dùng test cô lập. Không cần migration mới vì dữ liệu bổ sung nằm trong JSON của `OcrJob`.

Trạng thái: `queued → running → needs_review | partial_failed | failed`. `result.ocr_job_id` liên kết tới API OCR riêng tư hiện có. Tiến độ gồm `stage`, `completed`, `total`, `unit`; các stage `fetch_article`, `download_assets`, `ocr`. Không biết tổng thì `total:null`; không ETA/phần trăm suy đoán. Tác vụ crawl hiển thị kết quả tại thời điểm worker kết thúc; sau đó trạng thái sửa/duyệt nằm ở tác vụ OCR liên kết.

`OcrJob.content.site_import` giữ phiên bản adapter, URL nguồn, checksum HTML, thời điểm tải, metadata năm/mã/50 câu, danh sách ảnh có role/order/url/file/checksum/error, HTML trích dạng text, đáp án ứng viên, cảnh báo và JSON chuẩn hóa riêng. File được đặt tên nội bộ, thư mục UUID; HTML không được render/chạy. Giới hạn HTML 5 MB; ảnh PNG/JPEG/WebP theo magic và decoder; tối đa 10 MiB/file, 50 MiB tổng, 20 trang, 20 triệu pixel/trang như OCR upload. Chính hai adapter này đòi đúng 4 ảnh đề và 1 bảng đáp án.

Ảnh lỗi/tải lỗi có lý do riêng; không mất trang OCR thành công. Retry OCR giữ kết quả trang thành công; lỗi tải vẫn giữ và chặn duyệt, cần thử lại tác vụ crawl để tải lại tài liệu. Lỗi engine giữ file tải được và cho thử lại OCR sau khi cấu hình engine. Không tự đọc cột đáp án nhiều mã hoặc suy đoán công thức, gạch chân, đoạn đọc từ OCR.

Tesseract và `vie+eng` phải cài trên worker; engine hiện có được tái sử dụng, không thêm dependency ứng dụng/dịch vụ trả phí. Windows hiện chưa có Tesseract; QA engine chạy trong WSL. API capabilities phản ánh máy HTTP hiện tại, không chứng minh một worker ở môi trường khác đã sẵn sàng.

## Chuẩn hóa và kiểm duyệt

Mở ảnh/OCR từ hàng đợi, chọn từng trang, xoay/phóng to, sửa và xác nhận. TXT là văn bản OCR/sửa có thật. Mục “Chuẩn hóa đề từ website” hiển thị nguồn và đáp án ứng viên chưa xác minh; JSON do quản trị viên chuẩn hóa, không tự tạo đề hợp lệ từ text bất kỳ.

`POST /api/admin/crawl/ocr/{id}/normalized` nhận `text` (chuỗi JSON tối đa 2 triệu ký tự), `answer_reference` (URL HTTPS), `verification_notes`. Cần mọi trang đã xác nhận và không lỗi; schema hợp lệ; đủ q1–q50 theo thứ tự; 4 lựa chọn A–D; mã 401; đáp án/tham chiếu đoạn đọc hợp lệ; nguồn/checksum khớp HTML đã tải. JSON tự nhận approved bị đặt lại draft. Lưu ghi lại chênh lệch đáp án ứng viên với đáp án quản trị đã đối chiếu, không âm thầm sửa đáp án nguồn.

`POST .../normalized/review` chỉ chuyển JSON hợp lệ đã đối chiếu sang `needs_review`. Không tạo ExamVersion. Sửa văn bản trang hủy JSON chuẩn hóa và xác minh trước đó. Endpoint review văn bản cũ vẫn chỉ chuyển văn bản OCR, không biểu thị đề JSON hợp lệ. Xuất bản vẫn qua validator nguồn, review/hash và lời giải đã duyệt hiện có. Mọi endpoint, ảnh, text, save/review dùng admin session; ghi kiểm tra Origin và phiên; hết phiên ẩn workspace. Không thay đổi thư viện/luồng khách hoặc hai phiên bản đề local đã xuất bản trước lượt này.

## Kiểm chứng và giới hạn

- Bộ kiểm thử dùng HTML/ảnh tự tạo; có integration đi hết adapter/network fixture → OCR Tesseract thật → lưu bản nháp, nhận đúng tiếng Việt/Anh. Không gọi website thật trong CI.
- QA website thật đọc HTML hai URL người dùng chỉ định: mỗi nguồn nhận 4 ảnh đề/1 ảnh đáp án; ZIM có 50 đáp án ứng viên. Phải báo riêng kết quả tải ảnh/OCR, không lấy kết quả fixture làm bằng chứng website thật.
- QA thực tế nguồn Chính phủ: tải 5/5 ảnh, Tesseract WSL tạo 5 trang không lỗi; số ký tự lần lượt 3267/2757/3881/3984/138. Bảng đáp án nhiều cột chỉ có 138 ký tự OCR, chưa được hiểu thành đáp án 50 câu và vẫn cần đọc ảnh/đối chiếu. Mọi trang còn `confirmed:false`, trạng thái `needs_review`; không nhập/xuất bản lại hai đề đang làm được ở local. QA file này dùng DB SQLite cô lập, không phải bằng chứng ghi MySQL ứng dụng.
- Local regression: backend 106 test, 100 PASS/6 test đồng thời cần MySQL skipped; frontend build và 9 test PASS; WSL 21 test worker PASS, gồm 2 bài engine thật. UI 15 nhóm PASS bằng agent-browser/API fixture. CI kiểm MySQL riêng trên HEAD cuối.
- Chính sách robots: `404/410` chỉ tại `/robots.txt` được hiểu là không có chính sách, theo [RFC 9309 §2.3.1.3](https://www.rfc-editor.org/rfc/rfc9309.html#section-2.3.1.3). `401/403`, redirect, lỗi mạng/5xx và Disallow vẫn chặn; tài liệu trả 404 vẫn lỗi. Không đổi user-agent, đi đường vòng hoặc bỏ kiểm tra để vượt CDN.
- `media.zim.vn/robots.txt` trả HTTP403 tại lần kiểm tra này; phần tải ảnh của ZIM bị chặn và chuẩn hóa/duyệt bị khóa. Có thể đối chiếu HTML ứng viên; chưa nghiệm thu OCR trực tiếp từ CDN ZIM. Không tự thay ảnh đã upload trước đó vào chức năng crawl.
- UI agent-browser 1440/1280/390 dùng server API fixture riêng có nhãn, không giả Google OAuth/admin thật. Quyền và endpoint kiểm bằng test API riêng. Chưa có đăng nhập admin thật trong phiên browser QA này.
- Nhánh phụ thuộc PR38/PR37 còn mở, chưa tích hợp develop; không merge/deploy. Báo cáo/ảnh và CI HEAD cuối nằm trên PR bàn giao.
