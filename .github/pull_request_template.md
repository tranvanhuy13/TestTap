## Thay đổi

<!-- Mô tả vấn đề và hành vi sau thay đổi. -->

### Đã làm

- [ ] <!-- Hạng mục thực tế đã hoàn thành; chỉ tick khi có bằng chứng. -->

### Còn thiếu / chưa xác minh

- [ ] <!-- Việc còn thiếu, lý do/bị chặn và bước tiếp theo. Nếu không còn, ghi rõ không áp dụng. -->

## Bàn giao DOCX và phụ thuộc

- DOCX: <!-- Link docs/design/TestTap-Thiet-ke-he-thong.docx tại revision/nhánh truy cập được. Cập nhật trên Desktop hoặc Remote VM bằng: python3 scripts/update_handoff_docx.py -->
- Ngày / revision nguồn được bàn giao:
- Trạng thái tích hợp và PR phụ thuộc / thứ tự merge:
- [ ] Đã cập nhật DOCX trong lượt thay đổi PR này: phần đã làm, còn thiếu, kiểm chứng và bước tiếp theo.
- [ ] Đã render và kiểm tra trình bày DOCX; nếu chưa, ghi lý do tại phần còn thiếu.

## Phân loại PR

<!-- Gán nhãn thực tế theo docs/engineering/pr-labels.md, không chỉ điền tại đây. -->
- Type (một):
- Risk (một, kèm căn cứ):
- Area (một hoặc nhiều):
- Priority (một, mặc định p2):

## Kiểm tra

<!-- Ghi lệnh/thao tác, kết quả thực tế (gồm đủ CI push + pull_request trên HEAD mới nhất) và phần chưa kiểm tra. -->

## Ảnh minh chứng

<!-- Publish báo cáo/ảnh bằng python3 scripts/publish_pr_artifact.py (hoạt động trên cả Remote VM và Desktop) hoặc gh pr-artifact publish theo docs/engineering/pr-artifacts.md.
Description chỉ đặt link PR Artifact, không nhúng ảnh trực tiếp.
UI: chụp ứng dụng chạy thật, ghi màn hình/trạng thái và viewport; thêm trước/sau khi sửa lỗi nếu có.
Không có UI: chụp kết quả test/build hoặc render PNG bằng uv run --locked python scripts/render_evidence_image.py.
Ghi revision được kiểm tra. Không dùng ảnh Figma thay bằng chứng chạy thật.
Che secret/dữ liệu cá nhân. Đường dẫn ảnh local không hiển thị cho reviewer trên GitHub.
Nếu chưa có ảnh, nêu lý do và đánh dấu thiếu bằng chứng; PR vẫn open/non-draft nhưng chưa đủ bằng chứng nghiệm thu. -->

- Revision được kiểm tra:
- Màn hình/trạng thái hoặc kiểm tra:
- Viewport (nếu có UI):
- Link PR Artifact:

## Checklist

- [ ] PR đang mở, sẵn sàng review (`draft: false`); không tự merge/deploy.

- [ ] Đã áp dụng skill testtap-ci và ghi kết quả CI trên HEAD mới nhất.
- [ ] Đã áp dụng skill testtap-pr-labels, gán và xác minh nhãn trên PR.
- [ ] Đã publish PR Artifact với ảnh minh chứng, xác minh SHA/attachment và reviewer truy cập được.
- [ ] Ảnh không chứa secret hoặc dữ liệu cá nhân.
- [ ] Đã ghi kết quả kiểm tra thực tế và giới hạn còn lại.

## Sau merge

<!-- Chỉ tick sau khi xác minh thao tác đã hoàn thành; giữ nhánh dùng chung. -->
- Người phụ trách dọn: người thực hiện merge; agent rà soát ở lượt Git/PR kế tiếp nếu merge ngoài phiên.
- [ ] Xác minh merged, SHA nguồn hiện tại, commit sau merge và PR mở dùng nhánh làm head/base; hoàn tất tích hợp/chuyển base trước khi dọn.
- [ ] Xóa nhánh nguồn remote riêng và đọc lại remote xác nhận không còn; giữ nhánh chung.
- Nếu giữ/chưa dọn: ghi tên nhánh, SHA, lý do, bước xử lý tiếp theo; phân biệt remote với local.
