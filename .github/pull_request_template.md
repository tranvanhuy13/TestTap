## Thay đổi

<!-- Mô tả vấn đề và hành vi sau thay đổi. -->

## Phân loại PR

<!-- Gán nhãn thực tế theo docs/engineering/pr-labels.md, không chỉ điền tại đây. -->
- Type (một):
- Risk (một, kèm căn cứ):
- Area (một hoặc nhiều):
- Priority (một, mặc định p2):

## Kiểm tra

<!-- Ghi lệnh/thao tác, kết quả thực tế và phần chưa kiểm tra. -->

## Ảnh minh chứng

<!-- Bắt buộc đính kèm ảnh hoặc link artifact mà reviewer truy cập được.
UI: chụp ứng dụng chạy thật, ghi màn hình/trạng thái và viewport; thêm trước/sau khi sửa lỗi nếu có.
Không có UI: chụp kết quả test/build hoặc đầu ra phù hợp.
Ghi revision được kiểm tra. Không dùng ảnh Figma thay bằng chứng chạy thật.
Che secret/dữ liệu cá nhân. Đường dẫn ảnh local không hiển thị cho reviewer trên GitHub.
Nếu chưa có ảnh, nêu lý do và đánh dấu thiếu bằng chứng; chưa sẵn sàng review. -->

- Revision được kiểm tra:
- Màn hình/trạng thái hoặc kiểm tra:
- Viewport (nếu có UI):
- Ảnh/link artifact:

## Checklist

- [ ] Sau merge: chuyển base PR phụ thuộc nếu có, xóa và xác minh nhánh nguồn riêng của PR theo Git workflow (giữ nhánh chung).

- [ ] Đã áp dụng skill testtap-ci và ghi kết quả CI trên HEAD mới nhất.
- [ ] Đã áp dụng skill testtap-pr-labels, gán và xác minh nhãn trên PR.
- [ ] Đã đính kèm ảnh minh chứng phù hợp và kiểm tra reviewer truy cập được.
- [ ] Ảnh không chứa secret hoặc dữ liệu cá nhân.
- [ ] Đã ghi kết quả kiểm tra thực tế và giới hạn còn lại.
