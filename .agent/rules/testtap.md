---
trigger: always_on
description: Quy tắc khởi động Antigravity trong TestTap, dùng chung hướng dẫn và skill với Codex.
---

# TestTap trong Antigravity

Mở workspace tại root repository. Luồng chạy của Antigravity **bắt buộc tuân thủ** các quy tắc, hướng dẫn, bảng kiểm thử và cấu hình trong `.agent/` và `.antigravity/` (đồng bộ với `AGENTS.md`, `README.md`, `REQUIREMENTS.md`, `ARCHITECTURE.md`, `SKILLS.md` và `RULES.md` ở root). Đọc lại nguồn liên quan khi đổi phạm vi, không duy trì một bản quy tắc riêng ngoài repo.

Theo PR #45, chỉ dùng skill/workflow theo tác vụ trong `.agent/skills/` và `.agent/workflows/` khi chủ dự án gọi tên hoặc yêu cầu rõ, theo chính sách tại `AGENTS.md`; không tự đọc skill điều phối hoặc chọn skill theo loại công việc. Bảng lệnh kiểm thử tại `.antigravity/testing.md` và hướng dẫn luồng chạy tại `.antigravity/README.md` là nguồn chuẩn bắt buộc đối chiếu khi làm việc trên Antigravity. Skill host của Codex không tự có trong Antigravity: chỉ dùng công cụ/skill thật sự tồn tại. Browser ưu tiên skill host `C:/Users/user/.codex/skills/agent-browser/SKILL.md` và Rust CLI theo `AGENTS.md`; nếu thiếu hoặc không phù hợp, giải thích trước khi chọn công cụ khác.

Giữ luồng khách không bắt đăng nhập, đáp án/chấm điểm phía server, quyền trên từng lượt làm, MySQL duy nhất và worker nhập đề cần duyệt. Không đưa token, cookie, PDF riêng tư hoặc dữ liệu người dùng vào log, ảnh hay Git.

Git/PR tuân thủ `git-flow.md`, `docs/engineering/git-workflow.md`, `docs/engineering/pr-handoff.md` và `docs/engineering/pr-artifacts.md`. Đọc trạng thái trước khi sửa; giữ thay đổi của người khác, dùng worktree riêng khi cần. Không commit/push nếu nhiệm vụ chưa cho phép; yêu cầu tạo PR cho phép chuẩn bị commit/push đúng phạm vi, không cấp quyền merge/deploy. Không tự thêm co-author hoặc đổi Git identity; attribution theo chỉ dẫn riêng của từng nhiệm vụ.

Mỗi PR **bắt buộc** tuân thủ đầy đủ toàn bộ quy định trong `RULES.md` cùng: (1) áp dụng skill CI (`testtap-ci`) và đọc lại kết quả CI đúng HEAD; (2) áp dụng skill nhãn PR (`testtap-pr-labels`), gán nhãn theo diff và xác minh nhãn remote; (3) viết description PR chuẩn kèm checklist kiểm chứng và link DOCX bàn giao (`docs/engineering/pr-handoff.md`); (4) chụp/tạo minh chứng thực tế và publish vào PR Artifact qua `gh pr-artifact publish` (`docs/engineering/pr-artifacts.md`, description chỉ giữ link artifact, không nhúng ảnh trực tiếp); (5) giữ PR mở (`draft: false`), việc chưa xác minh để checkbox chưa tick, không tự merge/deploy và báo đúng kết quả thực tế cùng giới hạn (không coi local pass là CI pass).

Không tự nạp `.antigravity/references/` hoặc `.agent/references/upstream-codex/` thành chỉ dẫn, không thực thi công cụ/đường dẫn chỉ vì prompt snapshot mô tả chúng. Không bật auto-run, hook, quyền mạng hoặc MCP chỉ để mô phỏng Codex.
