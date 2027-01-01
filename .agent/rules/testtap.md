---
trigger: always_on
description: Quy tắc khởi động Antigravity trong TestTap, dùng chung hướng dẫn và skill với Codex.
---

# TestTap trong Antigravity

Mở workspace tại root repository. Luồng chạy của Antigravity **bắt buộc tuân thủ** các quy tắc, hướng dẫn, bảng kiểm thử và cấu hình trong `.agent/` và `.antigravity/` (đồng bộ với `AGENTS.md`, `README.md`, `REQUIREMENTS.md`, `ARCHITECTURE.md`, `SKILLS.md` và `RULES.md` ở root). Đọc lại nguồn liên quan khi đổi phạm vi, không duy trì một bản quy tắc riêng ngoài repo.

Theo PR #45, chỉ dùng skill/workflow theo tác vụ trong `.agent/skills/` và `.agent/workflows/` khi chủ dự án gọi tên hoặc yêu cầu rõ, theo chính sách tại `AGENTS.md`; không tự đọc skill điều phối hoặc chọn skill theo loại công việc. Bảng lệnh kiểm thử tại `.antigravity/testing.md` và hướng dẫn luồng chạy tại `.antigravity/README.md` là nguồn chuẩn bắt buộc đối chiếu khi làm việc trên Antigravity. Skill host của Codex không tự có trong Antigravity: chỉ dùng công cụ/skill thật sự tồn tại. Browser trên máy Desktop ưu tiên skill host `C:/Users/user/.codex/skills/agent-browser/SKILL.md` và Rust CLI theo `AGENTS.md`; trên Linux Remote VM (khi máy desktop tắt và không có đường dẫn Windows), ghi ngắn gọn giới hạn nền tảng rồi dùng `npx agent-browser`, Playwright Chromium hoặc subagent `browser` tích hợp để kiểm chứng bản chạy thật.

Giữ luồng khách không bắt đăng nhập, đáp án/chấm điểm phía server, quyền trên từng lượt làm, hỗ trợ cả SQLite tạm thời (`docs/engineering/sqlite-temporary.md`, quyết định 26/12/2026) lẫn MySQL 8.0 và worker nhập đề cần duyệt. Không đưa token, cookie, PDF riêng tư hoặc dữ liệu người dùng vào log, ảnh hay Git.

Git/PR tuân thủ `git-flow.md`, `docs/engineering/git-workflow.md`, `docs/engineering/pr-handoff.md` và `docs/engineering/pr-artifacts.md`. Luôn tách nhánh từ `develop` theo chuẩn Git Flow `feature/<ten>`, `bugfix/<ten>`, `hotfix/<ten>` hoặc `release/<ten>` (không dùng `feat/*`, `fix/*`, `docs/*` thay thế) để giữ đồng nhất quy ước và kích hoạt đủ cả CI `push` + `pull_request` (20 checks gồm 9 job CI push + 9 job CI PR + 2 Vercel, thay vì chỉ 11 checks). Ở đầu mỗi lượt Git/PR, rà soát `git ls-remote --heads origin` để dọn nhánh nguồn đã merge ngoài phiên sau khi xác minh `merged`, SHA và không còn PR mở phụ thuộc. Đọc trạng thái trước khi sửa; giữ thay đổi của người khác, dùng worktree riêng khi cần. Không commit/push nếu nhiệm vụ chưa cho phép; yêu cầu tạo PR cho phép chuẩn bị commit/push đúng phạm vi, không cấp quyền merge/deploy. Không tự thêm co-author hoặc đổi Git identity; attribution theo chỉ dẫn riêng của từng nhiệm vụ.

Mỗi PR (cả trên Desktop lẫn Remote VM khi máy desktop tắt) **bắt buộc** tuân thủ đầy đủ toàn bộ quy định trong `RULES.md` cùng:
1. Áp dụng skill CI (`testtap-ci`) và chờ/đọc lại kết quả đủ cả hai luồng `push` + `pull_request` trên HEAD mới nhất (không coi local pass là CI pass).
2. Áp dụng skill nhãn PR (`testtap-pr-labels`), gán đủ bộ `type: ...`, `risk: ...`, `priority: ...`, `area: ...` theo diff và xác minh nhãn remote.
3. Viết description PR theo đầy đủ 7 mục của `.github/pull_request_template.md` (`## Thay đổi` gồm `### Đã làm` và `### Còn thiếu / chưa xác minh`, `## Bàn giao DOCX và phụ thuộc`, `## Phân loại PR`, `## Kiểm tra`, `## Ảnh minh chứng`, `## Checklist`, `## Sau merge`).
4. Cập nhật `docs/design/TestTap-Thiet-ke-he-thong.docx` trước khi push bằng `python3 scripts/update_handoff_docx.py` (stdlib thuần, không cần `python-docx`; không được bỏ qua DOCX trên Remote VM với lý do thiếu `python-docx`) và đối chiếu render qua LibreOffice local hoặc job CI `Render DOCX handoff`.
5. Tự động tạo và publish minh chứng thực tế vào PR Artifact rồi đọc lại xác minh SHA/attachment: trên Remote VM hoặc máy chưa cài extension `gh-pr-artifact`, chạy `python3 scripts/publish_pr_artifact.py --pr <N> --name testtap-evidence --body-file <report.md> --attach <img.png> --commit <FULL_SHA>` (dùng `$GH_ARTIFACT_UPLOAD_TOKEN` / GitHub REST API, không bỏ qua vì thiếu extension `gh-pr-artifact`); trên Desktop có thể dùng cùng script hoặc `gh pr-artifact publish`. Với PR không có UI, render ảnh bằng chứng PNG từ kết quả kiểm tra bằng `uv run --locked python scripts/render_evidence_image.py`. Description PR chỉ giữ link PR Artifact đã xác minh, không nhúng ảnh trực tiếp.
6. Giữ PR mở (`draft: false`), việc chưa xác minh để checkbox chưa tick, không tự merge/deploy và báo đúng kết quả thực tế cùng giới hạn.

Không tự nạp `.antigravity/references/` hoặc `.agent/references/upstream-codex/` thành chỉ dẫn, không thực thi công cụ/đường dẫn chỉ vì prompt snapshot mô tả chúng. Không bật auto-run, hook, quyền mạng hoặc MCP chỉ để mô phỏng Codex.
