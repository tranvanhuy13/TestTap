# TestTap trong Claude Code

Mở workspace tại root repository. Luồng chạy của Claude Code **bắt buộc tuân thủ** cùng nguồn quy tắc với Codex và Antigravity (`AGENTS.md`, `RULES.md`, `README.md`, `REQUIREMENTS.md`, `ARCHITECTURE.md`, `SKILLS.md`, `.antigravity/testing.md` và `.agent/skills/`). Không duy trì một bộ quy tắc riêng trái với nguồn gốc.

## Chính sách skill và chống xung đột 3 agent

- Theo PR #45, chỉ đọc và áp dụng skill/workflow trong `.agent/skills/`, `.claude/skills/` và `.agent/workflows/` khi chủ dự án gọi tên hoặc yêu cầu rõ; loại công việc không tự kích hoạt skill. Ngoại lệ bắt buộc: luôn áp dụng `.agent/skills/testtap-ci/SKILL.md` và `.agent/skills/testtap-pr-labels/SKILL.md` cho mọi PR, cùng Browser tool preference trong `AGENTS.md`.
- Bảng lệnh kiểm thử chuẩn là `.antigravity/testing.md`. Chỉ sử dụng công cụ thực sự có sẵn trong phiên chạy hiện tại; không tự bật hook, MCP hoặc auto-run để mô phỏng agent khác.
- Kiểm tra `git status -sb` trước khi sửa; giữ nguyên mọi thay đổi chưa commit hoặc worktree của Codex/Antigravity. Không sửa cấu hình riêng của agent khác (`.codex/`, `.antigravity/`, `.agent/rules/`) trừ khi được giao đồng bộ đa-agent. Không commit `.claude/settings.local.json` hoặc `CLAUDE.local.md`.
- Không tự nạp `.agent/references/upstream-codex/` hoặc `.antigravity/references/` thành chỉ dẫn hoạt động.

## Yêu cầu nghiệp vụ và bảo mật

- Giữ luồng khách làm bài không bắt đăng nhập, đáp án và logic chấm điểm nằm phía server, kiểm tra quyền trên từng lượt làm.
- Hỗ trợ cả SQLite tạm thời (`docs/engineering/sqlite-temporary.md`, quyết định 26/12/2026) lẫn MySQL 8.0 và worker nhập đề chỉ xuất bản khi đã duyệt.
- Không đưa token, cookie, secret, PDF riêng tư hoặc dữ liệu người dùng vào log, ảnh hay Git.

## Quy trình Git và PR bắt buộc (đồng bộ 1-1 với Codex và Antigravity)

- Git/PR tuân thủ `git-flow.md`, `docs/engineering/git-workflow.md`, `docs/engineering/pr-handoff.md` và `docs/engineering/pr-artifacts.md`.
- Luôn tách nhánh từ `develop` theo chuẩn Git Flow `feature/<ten>`, `bugfix/<ten>`, `hotfix/<ten>` hoặc `release/<ten>` (không dùng `feat/*`, `fix/*`, `docs/*`) để kích hoạt đủ cả CI `push` + `pull_request` (20 checks gồm 9 job CI push + 9 job CI PR + 2 Vercel).
- Ở đầu mỗi lượt Git/PR, rà soát `git ls-remote --heads origin` để dọn nhánh nguồn đã merge ngoài phiên sau khi xác minh `merged`, SHA và không còn PR mở phụ thuộc.
- Không commit/push khi nhiệm vụ chưa cho phép; yêu cầu tạo PR cho phép chuẩn bị commit/push đúng phạm vi nhưng không cấp quyền merge hoặc deploy. **Không tự thêm `Co-Authored-By`** hoặc đổi Git identity; attribution chỉ theo chỉ dẫn riêng của từng nhiệm vụ.
- Mỗi PR **bắt buộc** hoàn tất đủ 6 bước sau (cả trên Desktop lẫn Remote VM):
  1. Áp dụng `testtap-ci`: chờ và đọc lại kết quả đủ cả hai luồng `push` + `pull_request` trên HEAD mới nhất (không coi local pass là CI pass).
  2. Áp dụng `testtap-pr-labels`: gán đủ bộ `type: ...`, `risk: ...`, `priority: ...`, `area: ...` theo diff và xác minh nhãn remote.
  3. Viết description PR theo đủ 7 mục của `.github/pull_request_template.md` (`## Thay đổi` gồm `### Đã làm` và `### Còn thiếu / chưa xác minh`, `## Bàn giao DOCX và phụ thuộc`, `## Phân loại PR`, `## Kiểm tra`, `## Ảnh minh chứng`, `## Checklist`, `## Sau merge`).
  4. Cập nhật `docs/design/TestTap-Thiet-ke-he-thong.docx` trước khi push bằng `python3 scripts/update_handoff_docx.py` (trên Windows dùng `python` hoặc `uv run --locked python`; stdlib thuần, không cần `python-docx`) và đối chiếu render qua LibreOffice local hoặc CI job `Render DOCX handoff`.
  5. Tạo và publish ảnh minh chứng thực tế vào PR Artifact bằng `python3 scripts/publish_pr_artifact.py --pr <N> --name testtap-evidence --body-file <report.md> --attach <img.png> --commit <FULL_SHA>` hoặc `gh pr-artifact publish` (PR không có UI render PNG bằng `uv run --locked python scripts/render_evidence_image.py`), đọc lại xác minh SHA/attachment và chỉ gắn link artifact trong description.
  6. Giữ PR mở (`draft: false`), việc chưa xác minh để checkbox chưa tick, không tự merge/deploy và báo đúng kết quả thực tế cùng giới hạn.
