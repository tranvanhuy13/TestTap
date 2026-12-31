# Bàn giao sau mỗi lượt cập nhật PR

Áp dụng từ 15/12/2026 cho mọi PR TestTap, gồm PR cũ được cập nhật hồi tố. Tài liệu Word chuẩn là [TestTap-Thiet-ke-he-thong.docx](../design/TestTap-Thiet-ke-he-thong.docx).

## Trạng thái PR và checklist

Tạo/giữ PR mở, sẵn sàng review (`draft: false`). Không dùng draft để thay cho việc báo thiếu kiểm thử, ảnh hoặc cấu hình. Chỉ đổi draft/đóng khi chủ dự án yêu cầu rõ; không mở lại PR đã merge/đóng hoặc tự merge/deploy.

Mô tả dùng `- [x]` cho kết quả đã xác minh, `- [ ]` cho việc chưa xong/bị chặn. Tách "đã có mã", "đã kiểm thử" và "đã tích hợp/merge" thành các mục riêng. Không tự tick approval, triển khai hoặc công việc sau merge. Việc không áp dụng ghi rõ lý do, không để checkbox mơ hồ.

## Một lượt cập nhật

1. Đọc diff/phạm vi cuối, trạng thái và HEAD thực tế của PR; xác định PR phụ thuộc. Dùng cả skill CI và nhãn PR.
2. Cập nhật DOCX trong cùng lượt bàn giao: ngày, PR, revision mã được kiểm tra; phần đã làm; kiểm thử/ảnh/CI đúng revision; phần thiếu/chưa xác minh, nguyên nhân và bước tiếp theo; phần đã merge và phần chỉ có trên nhánh PR. Dùng [`scripts/update_handoff_docx.py`](../../scripts/update_handoff_docx.py) (stdlib thuần `zipfile` + `xml.etree.ElementTree`, không cần `python-docx`, idempotent theo tiêu đề `Heading2`) để chạy đồng nhất trên cả Desktop và Linux Remote VM; không bỏ qua bước DOCX trên Remote VM chỉ vì thiếu `python-docx`. Không đưa secret hoặc dữ liệu người dùng vào DOCX/ảnh.
3. Giữ kiểu trình bày tài liệu hiện có, sửa đoạn trạng thái lỗi thời; giữ nội dung lịch sử có ghi thời điểm. Render và kiểm tra các trang (qua LibreOffice local hoặc CI job `Render DOCX handoff`); nếu chưa kiểm tra trực quan các trang PNG, ghi rõ giới hạn và để mục kiểm tra trình bày chưa tick.
4. Đưa thay đổi tài liệu qua nhánh/PR phù hợp theo Git Flow; cập nhật mô tả checklist, link DOCX tại revision/nhánh reviewer truy cập được và quan hệ phụ thuộc. Không cần tạo thêm PR chỉ vì một PR đã có thể chứa bản cập nhật tài liệu; thay đổi quy tắc dùng PR tài liệu riêng khi cần.
5. Đọc lại trạng thái `open`, `draft: false`, checklist, link, nhãn thực tế và CI trên HEAD mới nhất. PR đã merge giữ nguyên merged; chỉ bổ sung bản bàn giao hồi tố, không rewrite lịch sử hoặc khẳng định đã test lại mã cũ.

Một lượt có thể gồm nhiều thao tác push, cập nhật mô tả/nhãn và đọc CI. Chốt một snapshot DOCX cho cả lượt; không tạo vòng lặp commit DOCX chỉ để tự nhúng SHA của chính file đó. Ghi revision nguồn và thời điểm kiểm tra trong DOCX; SHA cuối chứa tài liệu và CI sau push ghi ở mô tả PR. Khi phạm vi hoặc kết quả nghiệm thu thay đổi ở lượt tiếp theo, cập nhật DOCX lại.

## Bàn giao sau merge

Người merge dọn nhánh trong cùng lượt; nếu merge ngoài phiên agent, agent rà soát PR đã merge ở đầu lượt Git/PR tiếp theo theo [Git workflow](git-workflow.md#dọn-nhánh-sau-merge). Checklist ghi riêng: merged; SHA và phụ thuộc đã kiểm tra; remote đã xóa và đọc lại; local giữ/xóa cùng lý do. Nếu bị chặn, ghi tên nhánh, SHA, lý do và bước tiếp theo, giữ checkbox chưa tick. Cập nhật hồi tố dưới mục có ngày, giữ mô tả và trạng thái lịch sử. Có thể dùng một snapshot DOCX và báo cáo chung cho nhiều PR; không tạo commit trên nhánh đã merge chỉ để cập nhật bàn giao.

## Nội dung bàn giao tối thiểu

| Mục | Nội dung |
| --- | --- |
| Đã làm | Hành vi/tài liệu đã có và PR thực hiện |
| Kiểm chứng | Lệnh/thao tác, kết quả, môi trường, revision, link bằng chứng |
| Còn thiếu | Việc chưa xong, chưa chạy, bị chặn hoặc giới hạn hỗ trợ |
| Tích hợp | Đã merge vào đâu hay còn ở PR; thứ tự PR phụ thuộc |
| Tiếp theo | Cấu hình/kiểm tra/nghiệm thu còn cần; không tự đặt chủ sở hữu hoặc hạn |

PR cũ được bổ sung checklist hồi tố và link cùng snapshot DOCX tổng hợp, giữ phần mô tả gốc làm bối cảnh tại thời điểm thực hiện. Thiếu bằng chứng lịch sử phải nêu thiếu; kết quả hiện tại không thay kết quả của revision cũ.
