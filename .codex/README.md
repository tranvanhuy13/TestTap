# Hướng dẫn Codex trong dự án

Chỉ dẫn chính nằm tại `../AGENTS.md` (cùng `../RULES.md` và bảng kiểm thử `../.antigravity/testing.md`), đồng bộ yêu cầu thực thi 1-1 với Antigravity (`../.agent/`, `../.antigravity/`) và Claude Code (`../CLAUDE.md`, `../.claude/`). Thư mục này giữ các prompt tác vụ do dự án viết, không chứa system prompt thay thế hay cấu hình nâng quyền.

## Dùng prompt

- `prompts/plan.md`: yêu cầu lập kế hoạch (đồng bộ với `.antigravity/prompts/` và `.claude/prompts/`).
- `prompts/implement.md`: triển khai phần đã được giao theo `.antigravity/testing.md` và 4 nguyên tắc Karpathy.
- `prompts/review.md`: kiểm tra thay đổi trước khi duyệt (chỉ review, không sửa/commit).

Tham chiếu file trong yêu cầu để dùng; không giả định các file này được Codex tự động nạp. Chưa tạo `config.toml` vì chưa cần chọn model, MCP hoặc ghi đè cấu hình máy. Giữ nguyên cấu hình riêng của agent khác (`../.claude/`, `../.antigravity/`, `../.agent/rules/`) và mọi thay đổi chưa commit của phiên khác.

Skill của dự án nằm tại `../.agent/skills/` (13 skill, gồm `karpathy-guidelines`), được định tuyến từ `AGENTS.md` theo chính sách PR #45. Snapshot upstream nằm tại `../.agent/references/upstream-codex/` và không được tự nạp làm chỉ dẫn.
