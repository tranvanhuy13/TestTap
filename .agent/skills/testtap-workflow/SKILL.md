---
name: testtap-workflow
description: Điều phối luồng TestTap từ khảo sát, lập kế hoạch, triển khai, kiểm thử đến review và bàn giao PR trong Claude Code, Codex hoặc Antigravity. Dùng khi cần luồng đầu-cuối; yêu cầu chỉ plan hoặc review không cấp quyền triển khai.
---

# Luồng làm việc TestTap

Các đường dẫn dưới đây tính từ root repository, không tính từ thư mục skill. Áp dụng đồng nhất cho **Claude Code**, **Codex** và **Antigravity** (chỉ kích hoạt khi chủ dự án gọi tên hoặc yêu cầu rõ theo PR #45).

1. Đọc `AGENTS.md`, `RULES.md` và rule khởi động của agent hiện tại (`.claude/rules/testtap.md` hoặc `.agent/rules/testtap.md`). Xác định phạm vi đã được giao, trạng thái workspace (`git status -sb`), nhánh/base và giữ nguyên thay đổi đang có của phiên/agent khác. Áp dụng 4 nguyên tắc Karpathy (nêu giả định, đơn giản, sửa gọn, có tiêu chí kiểm chứng). Nếu chỉ plan hoặc review, dừng ở kết quả tương ứng; không tự sửa/commit.
2. Khi cần kế hoạch, dùng `.agent/skills/testtap-plan/SKILL.md`, nêu hành vi, tiêu chí nghiệm thu, phụ thuộc và điều chưa rõ. Với lỗi, tái hiện và tìm nguyên nhân trước khi sửa; không nới assertion để test xanh.
3. Triển khai phần được giao, giữ contract web/API/worker. Chỉ đọc thêm skill chuyên môn trong bảng bên dưới khi chủ dự án yêu cầu rõ (trừ ngoại lệ CI/nhãn PR và ưu tiên browser trong `AGENTS.md`). Không cài dependency chỉ vì hướng dẫn có ví dụ import.
4. Chọn lệnh theo `.antigravity/testing.md` và cấu hình hiện tại; chạy kiểm tra phù hợp. Hỗ trợ SQLite QA tạm thời (`docs/engineering/sqlite-temporary.md`, quyết định 26/12/2026) song song với MySQL 8.0 QA cô lập cho integration, fixture được phép cho PDF/browser. Ghi lệnh, môi trường, revision và kết quả thực tế; thiếu DB/OAuth/browser là bị chặn hoặc chưa chạy.
5. Tự review diff bằng `.agent/skills/testtap-review/SKILL.md`, kiểm tra quyền từng lượt, đáp án trước nộp, nộp lặp/hết hạn và dữ liệu riêng khi liên quan. Chỉ sửa phát hiện trong phạm vi nhiệm vụ.
6. Khi đã được yêu cầu tạo/cập nhật PR, đọc hai skill CI/nhãn và các tài liệu Git/bàn giao/artifact hiện hành. Tách nhánh riêng từ `develop` theo tiền tố Git Flow (`feature/*`, `bugfix/*`, `hotfix/*`, `release/*`) để chạy đủ CI `push` + `pull_request`; chỉ stage file thuộc nhiệm vụ, kiểm tra diff rồi commit/push. Không tự thêm `Co-Authored-By` hoặc đổi Git identity khi nhiệm vụ chưa yêu cầu.
7. Cập nhật `docs/design/TestTap-Thiet-ke-he-thong.docx` bằng `python3 scripts/update_handoff_docx.py` (stdlib thuần; trên Windows dùng `python` hoặc `uv run --locked python`), giữ định dạng, render/kiểm tra trang qua LibreOffice hoặc CI job `Render DOCX handoff`. Tạo ảnh minh chứng (hoặc render PNG bằng `uv run --locked python scripts/render_evidence_image.py` cho PR không có UI) và publish qua `python3 scripts/publish_pr_artifact.py` hoặc `gh pr-artifact publish`, gắn revision đã kiểm tra, đọc lại artifact/attachment và quyền truy cập. Description chỉ chứa link artifact và tóm tắt, không nhúng ảnh.
8. Mở PR về base đã xác minh, `draft: false`, đầy đủ 7 mục của `.github/pull_request_template.md`; gán và đọc lại nhãn thật, theo dõi đủ cả CI `push` + `pull_request` trên HEAD hiện tại. Phân biệt đã có mã/đã test/đã merge. Checklist chưa xong để chưa tick. Không tự merge, deploy hoặc bỏ qua check. Rà soát/dọn nhánh đã merge theo quy trình dự án, kiểm tra SHA và PR phụ thuộc trước khi xóa.

## Chọn skill

| Công việc | Skill dưới `.agent/skills/` |
| --- | --- |
| Nguyên tắc hành vi lập trình | `karpathy-guidelines/SKILL.md` (cũng nạp sẵn ở mức rule) |
| Kế hoạch | `testtap-plan/SKILL.md` |
| Crawl/PDF/JSON | `testtap-exam-import/SKILL.md` |
| Review luồng thi/dữ liệu | `testtap-review/SKILL.md` |
| UI/UX | `ui-ux-pro-max/SKILL.md` |
| React | `vercel-react-best-practices/SKILL.md`, cùng UI/UX nếu đổi giao diện |
| Browser QA | Ưu tiên host theo AGENTS.md, fallback `agent-browser/SKILL.md` khi phù hợp |
| Mọi PR | `testtap-ci/SKILL.md` và `testtap-pr-labels/SKILL.md` |

Luồng thủ công tương ứng nằm tại `.agent/workflows/testtap-*.md`. Chúng không tự cấp quyền thao tác ngoài nhiệm vụ hiện tại.
