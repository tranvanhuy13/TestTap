# Quy tắc đơn giản

Người thực hiện merge chịu trách nhiệm dọn nhánh nguồn remote riêng ngay trong lượt merge. Nếu merge ngoài phiên agent, agent rà soát PR đã merge ở đầu lượt Git/PR tiếp theo. Xác minh trạng thái merged, SHA hiện tại và commit phát sinh sau merge, PR mở dùng nhánh làm head/base; chỉ xóa khi đã tích hợp đầy đủ và không còn phụ thuộc. Đọc lại remote sau khi xóa. Không xóa `main`, `master`, `develop`, nhánh mặc định hoặc nhánh dùng chung; release/hotfix phải hoàn tất các lần merge theo Git Flow. Nếu phải giữ nhánh, ghi lý do, SHA và bước xử lý trong checklist sau merge. Nhánh local chỉ xóa khi không còn thay đổi/commit cần giữ, không được worktree sử dụng và đã chuyển khỏi nhánh; không force-delete. Giữ local không ngăn dọn remote. Chi tiết tại `docs/engineering/git-workflow.md`; quy tắc này không cấp quyền tự merge PR hoặc sửa bảo vệ nhánh.

Nhãn PR bắt buộc: đúng một `type: ...`, một `risk: ...`, một `priority: ...` và ít nhất một `area: ...`, theo `docs/engineering/pr-labels.md` và `.github/pr-labels.json`. Chọn theo diff cuối, không suy ưu tiên từ rủi ro; mặc định priority: p2 khi chưa có chỉ dẫn khác.

Quy ước PR: tạo và giữ PR ở trạng thái mở, sẵn sàng review (`draft: false`), theo yêu cầu chủ dự án ngày 15/12/2026. Không tự chuyển về draft khi còn việc thiếu; ghi việc thiếu bằng checkbox chưa tick. Chỉ dùng draft/đóng PR khi có yêu cầu rõ; quy tắc này không mở lại PR đã merge/đóng và không cho phép tự merge/deploy. Trạng thái mở không thay thế kiểm thử, ảnh minh chứng hoặc approval.

Mỗi lượt tạo/cập nhật PR (mã, tài liệu, phạm vi, mô tả hoặc trạng thái) phải cập nhật `docs/design/TestTap-Thiet-ke-he-thong.docx` để bàn giao phần đã làm, phần còn thiếu/chưa xác minh, kiểm thử và bằng chứng, revision nguồn, trạng thái tích hợp và bước tiếp theo. Mô tả PR dùng `- [x]` cho việc đã có bằng chứng và `- [ ]` cho việc chưa xong/bị chặn; không tick chỉ vì đã có mã. Gắn link DOCX và ghi rõ phụ thuộc. Áp dụng hồi tố cho PR cũ bằng mô tả/snapshot mới, giữ lịch sử và trạng thái đã merge. Chi tiết tại `docs/engineering/pr-handoff.md`.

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
