# Xác minh review PR #17 — 20/12/2026

Nguồn trước sửa: `0af9521`; đồng bộ develop `72c9b43` (đã gồm rule PR #28). Revision chứa bản sửa và CI cuối ghi trong mô tả PR #17.

Đã xác nhận ba nhận xét CodeRabbit:

- `subjectLabel('__proto__')` trả Object.prototype, làm React lỗi khi render option. Kiểm thử browser trên build trước sửa dừng tại `/history?subject=__proto__`, không tìm thấy select. Bản sửa dùng `Object.hasOwn` và giữ chuỗi gốc cho môn chưa biết.
- API lịch sử cũ bỏ qua bộ lọc nhưng trả HTTP 200, thiếu `availableSubjects`; frontend trước sửa vẫn hiển thị kết quả đó.
- API thống kê cũ thiếu `incorrectCount`, `unansweredCount`, `availableSubjects`; frontend trước sửa có thể hiển thị số liệu toàn thời gian dưới bộ lọc và tỷ lệ NaN. Bản sửa từ chối phản hồi thiếu các trường mới, dùng ErrorState hiện có và nút thử lại.

`scripts/account_ui_acceptance.py` chạy build React thật trên loopback với API fixture tổng hợp, session agent-browser riêng. Không gọi Google, không sửa DB. Fixture API cũ cố ý bỏ qua bộ lọc. Kiểm tra cả hai trang với `__proto__`, `constructor`, `toString`, môn lạ; cả API cũ và trường hợp có danh sách môn nhưng thiếu số đếm. Thử lại phục hồi sau khi API tương thích. Bộ kiểm tra sẵn có tiếp tục đạt, gồm 1440/1280/390 px, phân trang, tìm kiếm, lỗi/401.

Ảnh runtime 1440×1000 (full page), dữ liệu tự tạo:

- [Lịch sử với môn __proto__](history-unknown-subject.png)
- [Tiến bộ với môn __proto__](progress-unknown-subject.png)
- [Lịch sử khi API chưa tương thích](history-incompatible-api.png)
- [Tiến bộ khi API chưa tương thích](progress-incompatible-api.png)
- [Kết quả kiểm tra](results.json)

Không thay nghiệm thu Google/MySQL hoặc cloud. Phải triển khai backend tương thích trước hoặc cùng frontend; thông báo lỗi chỉ ngăn trình bày báo cáo sai, không nâng cấp backend cũ.
