# Quy tắc đơn giản

Sau khi PR đã merge, xóa nhánh nguồn remote riêng của PR và xác minh đã xóa. Không xóa `main`, `master`, `develop`, nhánh mặc định hoặc nhánh dùng chung. Trước khi xóa, chuyển base các PR đang phụ thuộc sang nhánh đích phù hợp; release/hotfix phải hoàn tất các lần merge theo Git Flow. Nhánh local chỉ xóa khi không còn thay đổi/commit cần giữ hoặc worktree đang dùng; không force-delete. Quy tắc này không cấp quyền tự merge PR.

Nhãn PR bắt buộc: đúng một `type: ...`, một `risk: ...`, một `priority: ...` và ít nhất một `area: ...`, theo `docs/engineering/pr-labels.md` và `.github/pr-labels.json`. Chọn theo diff cuối, không suy ưu tiên từ rủi ro; mặc định priority: p2 khi chưa có chỉ dẫn khác.

Quy ước PR: mặc định tạo PR ở trạng thái mở, sẵn sàng review (`draft: false`). Chỉ tạo draft khi chủ dự án yêu cầu rõ. Trạng thái mở không thay thế kiểm thử, ảnh minh chứng hoặc approval và không cho phép tự merge/deploy.

Mọi PR phải dùng skill `testtap-ci` và `testtap-pr-labels`: chọn kiểm tra phù hợp, xác minh CI trên HEAD mới nhất và gán nhãn theo diff bằng nhãn có thật trong repo. Không coi test local là CI; nếu CI pending/failed/blocked phải báo đúng trạng thái. Đọc lại nhãn và kết quả check sau khi tạo/cập nhật PR.

1. Khách được chọn đề, làm bài và xem kết quả mà không cần tài khoản.
2. Đáp án đúng và logic chấm nằm phía server; không gửi kèm đề trước khi nộp.
3. Chỉ xuất bản đề đã kiểm tra nội dung, đáp án và nguồn sử dụng. Không tự đoán câu hoặc đáp án bị thiếu.
4. Không vượt đăng nhập, paywall hoặc cơ chế chống truy cập khi crawl. Tôn trọng điều khoản nguồn, robots.txt và giới hạn tốc độ.
5. Không đưa secret, thông tin cá nhân, PDF thu thập hoặc dữ liệu chạy thực tế vào Git. Dữ liệu mẫu phải tự tạo hoặc có quyền sử dụng.
6. Lịch sử cá nhân phải kiểm tra quyền truy cập phía server. Không ghi token, mật khẩu hoặc nội dung nhạy cảm vào log.
7. Đề đã được dùng giữ phiên bản; thay đổi nội dung không làm sai kết quả lịch sử.
8. Mỗi thay đổi tập trung một mục tiêu, có kiểm tra phù hợp; không thêm công nghệ khi chưa có nhu cầu rõ.
9. Tài liệu mô tả đúng trạng thái thực tế; phân biệt đề xuất với phần đã triển khai.
10. Chủ dự án đã cho phép first commit và tạo develop ngày 14/12/2026. Commit khởi đầu trên main là ngoại lệ bootstrap; những thay đổi tiếp theo tuân thủ Git Flow, không tự triển khai.
11. Tuân thủ Git Flow trong `docs/engineering/git-workflow.md`; main/master là nhánh phát hành, thay đổi đi qua PR. Cấu hình bảo vệ GitHub phải được xác minh thực tế, không coi file local là đã bảo vệ remote.
12. Khi tạo PR phải kèm ảnh minh chứng cho phần thay đổi. Với giao diện, dùng screenshot từ bản chạy thực tế, ghi màn hình, viewport và trạng thái được kiểm tra; thêm ảnh trước/sau khi sửa lỗi hiển thị nếu có bản trước. Với thay đổi không có UI, dùng ảnh kết quả kiểm tra phù hợp. Không dùng ảnh Figma thay bằng chứng ứng dụng đã chạy, không chụp secret/dữ liệu cá nhân, không bịa ảnh hoặc kết quả kiểm thử. Nếu chưa có ảnh, ghi rõ lý do và đánh dấu PR chưa đủ bằng chứng để review.
