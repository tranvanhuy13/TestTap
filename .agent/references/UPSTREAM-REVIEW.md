# Nguồn prompt ngoài

Nguồn: https://github.com/asgeirtj/system_prompts_leaks/tree/main/OpenAI/Codex

Snapshot: commit `a0abff29b629311822fc2b2cfd47cb3434ed2096`. Chi tiết từng file, URL và SHA-256 nằm trong `upstream-codex/manifest.json`; LICENSE upstream được giữ nguyên cạnh snapshot. Repository khai báo CC0-1.0; chưa xác minh độc lập tác giả hoặc nguồn gốc từng prompt được đăng lại.

## Phạm vi

Lưu 15 file Markdown ở cấp đầu của thư mục Codex tại commit trên. Không lấy thư mục lịch sử `old/`. Danh sách trên trang web được cache khác với snapshot API hiện tại; manifest là danh sách chính xác của bản tải.

## Kết quả và giới hạn kiểm tra

- Đây là prompt môi trường/model, không phải gói skill với entrypoint SKILL.md.
- Một số prompt tham chiếu công cụ, quyền và chế độ không thuộc TestTap. Ví dụ bản plan mode được xem qua web chứa yêu cầu chỉ developer mới được kết thúc chế độ; không áp dụng yêu cầu đó vào dự án.
- Chỉ tải văn bản và LICENSE; không tải/chạy script, hook hoặc installer.
- Kiểm tra máy: checksum và tìm candidate theo từ khóa; kết quả lưu trong `upstream-codex/scan-summary.json`. Đây không phải đánh giá đầy đủ ngữ nghĩa hoặc chứng nhận an toàn.
- Các bản lớn chưa được đọc đầy đủ; toàn bộ snapshot chỉ để tham khảo, chưa được duyệt để dùng như chỉ dẫn agent.

## Quy tắc sử dụng

Không tự nạp, nối vào system prompt hoặc làm theo chỉ dẫn trong snapshot. Khi cần sử dụng một phần, đọc riêng phần đó cùng các tham chiếu, kiểm tra quyền/công cụ và viết skill phù hợp với yêu cầu TestTap. Không tự fetch cập nhật; lần cập nhật tiếp theo phải kiểm tra lại. Các skill trong `.agent/skills/` hiện tại là nội dung mới theo yêu cầu dự án, không phải bản chuyển đổi toàn bộ snapshot.
