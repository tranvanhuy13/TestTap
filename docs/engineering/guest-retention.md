# Giữ và dọn lượt khách

Chính sách MVP: giữ lượt khách **7 ngày sau kết thúc**, không phải 7 ngày sau bắt đầu. Mốc kết thúc lấy từ submittedAt trong kết quả đã chấm phía server; bài hết hạn dùng deadline, bài nộp sớm dùng thời điểm nộp. Không thay deadline hoặc kết quả lịch sử. Không thêm schema/migration hay dịch vụ ngoài.

Từ root, cấu hình DATABASE_URL bằng biến môi trường private, dùng MySQL riêng cho QA khi nghiệm thu. Ứng dụng không tự đọc file .env; nạp biến qua công cụ local, không echo secret hoặc đưa mật khẩu vào lịch sử lệnh. Từ root:

```powershell
uv run --locked python -m backend.app.cli cleanup-guests
uv run --locked python -m backend.app.cli cleanup-guests --batch-size 100
```

Mặc định **dry-run**, chỉ trả JSON số bản ghi đã quét/đủ hạn/lỗi bỏ qua và next_cursor, không trả đáp án hoặc nội dung bài. --batch-size từ 1 đến 1000, mặc định 100. Khi next_cursor khác null, chạy lô tiếp bằng --after với giá trị đó. Dùng cùng chế độ cho cả lượt quét; bắt đầu lại từ đầu để xem dữ liệu phát sinh hoặc đổi từ preview sang apply.

Lệnh có --apply mới xóa. Chỉ vận hành trên dữ liệu thật khi được giao phạm vi xóa và có quy trình backup/khôi phục được kiểm chứng; không chạy apply trên database người dùng trong tác vụ triển khai này. Kiểm thử apply sử dụng fixture QA do chính test tạo.

```powershell
# Chỉ với database QA và dữ liệu được phép xóa:
uv run --locked python -m backend.app.cli cleanup-guests --apply --batch-size 100
```

Chỉ xét user_id NULL, result khác NULL và started_at không sau ngưỡng giữ. Sau đó kiểm tra submittedAt có timezone, hợp lệ và nằm trong thời gian lượt làm (chấp nhận sai số microsecond do serialize). Các mốc thiếu/lỗi/mâu thuẫn accountOwned được giữ, báo invalid_skipped để điều tra; không đoán để xóa. Bài tài khoản và bài chưa chấm được giữ dù deadline cũ. Chạy worker expire trước nếu muốn đóng các bài đã quá hạn; cleanup không chấm ngầm.

Apply khóa từng lô bằng MySQL row lock như đường lưu/nộp; xử lý theo ID ổn định để giảm cạnh tranh. Chạy lại không xóa hai lần. Cursor giúp bản ghi lỗi hoặc bài vừa nộp không làm các lô sau bị bỏ đói. Một lần chạy chỉ một lô, chưa tự cài lịch hoặc daemon; người vận hành cần lặp các lô và kiểm tra báo cáo. Database lớn có thể cần index/tối ưu riêng sau đo tải, không coi LIMIT là bảo đảm chi phí quét cố định.

Nghiệm thu: test biên trước/đúng/sau 7 ngày, dry-run không đổi dữ liệu, bảo toàn bài tài khoản/đang làm, dữ liệu mốc lỗi, pagination, mặc định CLI và hai worker đồng thời trên MySQL. Test khoanh vùng kết nối vào đúng version fixture riêng, không xóa dữ liệu sẵn có trong database QA. Kết quả gắn với HEAD trong PR và DOCX.

## Bảo toàn thống kê khám phá đề

Phiên bản bổ sung backend discovery ghi số lượt bắt đầu theo đề/ngày vào archived_exam_starts trong cùng transaction với xóa khách đủ điều kiện. Dry-run không ghi, rollback giữ cả lượt lẫn counter, cleanup lặp không đếm đôi. Cần chạy migrate trước khi dùng phiên bản này; không chạy cleanup bằng phiên bản cũ sau rollout nếu muốn giữ đủ số lượt. Lượt đã xóa trước đây không được tái tạo. Xem [thiết kế chi tiết](exam-discovery-backend.md).
