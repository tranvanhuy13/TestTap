---
name: testtap-workflow
description: Điều phối luồng TestTap từ khảo sát, lập kế hoạch, triển khai, kiểm thử đến review và bàn giao PR trong Antigravity hoặc Codex. Dùng khi cần luồng đầu-cuối; yêu cầu chỉ plan hoặc review không cấp quyền triển khai.
---

# Luồng làm việc TestTap

Các đường dẫn dưới đây tính từ root repository, không tính từ thư mục skill.

1. Đọc `AGENTS.md` và tài liệu bắt buộc tại đó. Xác định phạm vi đã được giao, trạng thái workspace, nhánh/base và thay đổi đang có. Nếu chỉ plan hoặc review, dừng ở kết quả tương ứng; không tự sửa/commit.
2. Khi cần kế hoạch, dùng `.agent/skills/testtap-plan/SKILL.md`, nêu hành vi, tiêu chí nghiệm thu, phụ thuộc và điều chưa rõ. Với lỗi, tái hiện và tìm nguyên nhân trước khi sửa; không nới assertion để test xanh.
3. Triển khai phần được giao, giữ contract web/API/worker. Chọn skill trong bảng bên dưới; đọc riêng phần cần dùng. Không cài dependency chỉ vì hướng dẫn có ví dụ import.
4. Chọn lệnh theo `.antigravity/testing.md` và cấu hình hiện tại; chạy kiểm tra phù hợp. Dùng MySQL QA cô lập cho integration, fixture được phép cho PDF/browser. Ghi lệnh, môi trường, revision và kết quả thực tế; thiếu DB/OAuth/browser là bị chặn hoặc chưa chạy.
5. Tự review diff bằng `.agent/skills/testtap-review/SKILL.md`, kiểm tra quyền từng lượt, đáp án trước nộp, nộp lặp/hết hạn và dữ liệu riêng khi liên quan. Chỉ sửa phát hiện trong phạm vi nhiệm vụ.
6. Khi đã được yêu cầu tạo/cập nhật PR, đọc hai skill CI/nhãn và các tài liệu Git/bàn giao/artifact hiện hành. Tạo nhánh riêng từ base đúng, chỉ stage file thuộc nhiệm vụ, kiểm tra diff rồi commit/push. Attribution chỉ theo yêu cầu của nhiệm vụ; không cấu hình co-author dùng chung.
7. Cập nhật `docs/design/TestTap-Thiet-ke-he-thong.docx`, giữ định dạng, render/kiểm tra trang hoặc báo bị chặn. Publish báo cáo và ảnh chạy thật bằng `gh pr-artifact publish`, gắn revision đã kiểm tra, đọc lại artifact/attachment và quyền truy cập. Description chỉ chứa link artifact và tóm tắt, không nhúng ảnh.
8. Mở PR về base đã xác minh, `draft: false`; gán và đọc lại nhãn thật, theo dõi CI trên HEAD hiện tại. Phân biệt đã có mã/đã test/đã merge. Checklist chưa xong để chưa tick. Không tự merge, deploy hoặc bỏ qua check. Rà soát/dọn nhánh đã merge theo quy trình dự án, kiểm tra SHA và PR phụ thuộc trước khi xóa.

## Chọn skill

| Công việc | Skill dưới `.agent/skills/` |
| --- | --- |
| Kế hoạch | `testtap-plan/SKILL.md` |
| Crawl/PDF/JSON | `testtap-exam-import/SKILL.md` |
| Review luồng thi/dữ liệu | `testtap-review/SKILL.md` |
| UI/UX | `ui-ux-pro-max/SKILL.md` |
| React | `vercel-react-best-practices/SKILL.md`, cùng UI/UX nếu đổi giao diện |
| Browser QA | Ưu tiên host theo AGENTS.md, fallback `agent-browser/SKILL.md` khi phù hợp |
| Mọi PR | `testtap-ci/SKILL.md` và `testtap-pr-labels/SKILL.md` |

Luồng thủ công tương ứng nằm tại `.agent/workflows/testtap-*.md`. Chúng không tự cấp quyền thao tác ngoài nhiệm vụ hiện tại.
