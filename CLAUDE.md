# CLAUDE.md

Cấu hình khởi động cho **Claude Code** trong TestTap, dùng chung nguồn sự thật và đồng bộ hoàn toàn yêu cầu thực thi với **Codex** (`AGENTS.md`, `.codex/`) và **Antigravity** (`.agent/`, `.antigravity/`).

## Nguồn quy tắc bắt buộc (Single Source of Truth)

@AGENTS.md
@RULES.md

## Đồng bộ đa-agent và chống xung đột (Claude Code / Codex / Antigravity)

- Mở workspace tại root repository. Luồng chạy của Claude Code tuân thủ cùng bộ yêu cầu thực thi tại `AGENTS.md`, `RULES.md` và bảng kiểm thử tại `.antigravity/testing.md`.
- **Không xung đột phiên làm việc:**
  - Luôn kiểm tra `git status -sb` và nhánh hiện tại trước khi sửa; giữ nguyên mọi thay đổi chưa commit hoặc worktree đang mở của phiên/agent khác.
  - Không chỉnh sửa, xóa hay ghi đè cấu hình riêng của agent khác (`.codex/`, `.antigravity/`, `.agent/rules/`) trừ khi chủ dự án yêu cầu rõ đồng bộ đa-agent.
  - Giữ cấu hình riêng từng máy (`.claude/settings.local.json`, `CLAUDE.local.md`) ngoài Git (đã khai báo trong `.gitignore`).
  - Không tự thêm `Co-Authored-By` hoặc đổi Git identity trong commit/PR khi nhiệm vụ chưa yêu cầu rõ.
  - Không tự tạo hook, MCP hoặc nâng quyền/auto-run mới ngoài phạm vi được giao.
- **Chính sách skill (PR #45):** Không tự nạp skill trong `.agent/skills/` hoặc `.claude/skills/` theo loại công việc; chỉ đọc/áp dụng khi chủ dự án gọi tên hoặc yêu cầu rõ. Ngoại lệ bắt buộc: luôn dùng `.agent/skills/testtap-ci/SKILL.md` và `.agent/skills/testtap-pr-labels/SKILL.md` cho mọi PR, và tuân thủ mục Browser tool preference trong `AGENTS.md`.
- **Nguồn skill dùng chung:** Kho skill chuẩn của dự án nằm tại `.agent/skills/` (13 skill, gồm `karpathy-guidelines`). `.claude/skills/` có đủ 13 bản discovery để Claude Code tự nhận diện: `karpathy-guidelines/` là bản đồng bộ đầy đủ, 12 skill còn lại là file `SKILL.md` ngắn cùng `name`/`description`, trỏ về file canonical trong `.agent/skills/` (không sao chép nội dung để tránh lệch). Sửa hướng dẫn ở `.agent/skills/`; test `backend/tests/test_agent_skill_parity.py` kiểm tra hai thư mục luôn khớp.
- **Nguyên tắc hành vi (Karpathy Guidelines):** Đã nạp tự động qua `.claude/rules/karpathy-guidelines.md` (đồng bộ với `.agent/rules/karpathy-guidelines.md` và `AGENTS.md`). Không ghi đè bất kỳ quy tắc nghiệp vụ, bảo mật hoặc Git/PR nào trong `AGENTS.md` và `RULES.md`.
- **Không tự nạp snapshot tham khảo:** Không nạp `.agent/references/upstream-codex/` hoặc `.antigravity/references/` thành chỉ dẫn hoạt động.

Xem chi tiết cấu trúc tại [.claude/README.md](.claude/README.md).
