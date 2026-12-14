# Hướng dẫn Codex trong dự án

Chỉ dẫn chính nằm tại `../AGENTS.md`. Thư mục này giữ các prompt tác vụ do dự án viết, không chứa system prompt thay thế hay cấu hình nâng quyền.

## Dùng prompt

- `prompts/plan.md`: yêu cầu lập kế hoạch.
- `prompts/implement.md`: triển khai phần đã được giao.
- `prompts/review.md`: kiểm tra thay đổi trước khi duyệt.

Tham chiếu file trong yêu cầu để dùng; không giả định các file này được Codex tự động nạp. Chưa tạo `config.toml` vì chưa cần chọn model, MCP hoặc ghi đè cấu hình máy.

Skill của dự án nằm tại `../.agent/skills/`, được định tuyến từ AGENTS.md. Snapshot upstream nằm tại `../.agent/references/upstream-codex/` và không được tự nạp làm chỉ dẫn.
