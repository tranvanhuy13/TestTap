# Hướng dẫn Claude Code trong TestTap

Thư mục `.claude/` cấu hình phiên làm việc của **Claude Code** sao cho dùng chung nguồn quy tắc với **Codex** (`AGENTS.md`, `.codex/`) và **Antigravity** (`.agent/`, `.antigravity/`), tránh xung đột và đồng bộ 100% yêu cầu thực thi.

## Cấu trúc

- `../CLAUDE.md`: điểm vào chính của Claude Code, nạp trực tiếp `AGENTS.md` và `RULES.md` bằng `@`-import để tránh trùng lặp nguồn quy tắc.
- `rules/testtap.md`: quy tắc thực thi đồng bộ 1-1 với `.agent/rules/testtap.md` (nghiệp vụ, kiểm thử, Git Flow, 6 bước PR bắt buộc, chống xung đột 3 agent).
- `rules/karpathy-guidelines.md`: 4 nguyên tắc hành vi từ `multica-ai/andrej-karpathy-skills` (đồng bộ với `.agent/rules/karpathy-guidelines.md` và `AGENTS.md`).
- `skills/karpathy-guidelines/SKILL.md`: bản skill `karpathy-guidelines` để Claude Code tự nhận diện; nguồn canonical nằm tại `../.agent/skills/karpathy-guidelines/SKILL.md`.
- `skills/<ten>/SKILL.md` cho 12 skill còn lại (`agent-browser`, `testtap-*`, `ui-ux-pro-max`, `vercel-react-best-practices`): bản discovery ngắn, giữ nguyên `name`/`description` và trỏ về `../.agent/skills/<ten>/SKILL.md`. Không sao chép nội dung; khi thêm/đổi skill trong `.agent/skills/`, cập nhật bản discovery tương ứng. `backend/tests/test_agent_skill_parity.py` kiểm tra danh sách, `name`/`description` và link canonical.
- `prompts/{plan,implement,review}.md`: prompt tác vụ đồng bộ với `.codex/prompts/` và `.antigravity/prompts/` (chỉ dùng khi tham chiếu rõ, không tự nạp).

## Quy ước chống xung đột giữa 3 agent

1. **Một nguồn quy tắc chung:** Quy tắc nghiệp vụ, hạ tầng, Git/PR luôn sửa ở `AGENTS.md` và `RULES.md` trước; bảng kiểm thử dùng chung là `.antigravity/testing.md`; kho skill dùng chung là `.agent/skills/`.
2. **Không tạo symlink Windows:** Không dùng symlink giữa `.claude/` và `.agent/` để tránh lỗi trên máy Windows chưa bật Developer Mode.
3. **Không ép cấu hình máy:** Chưa tạo `.claude/settings.json` ép model, MCP hoặc hook (tương tự `.codex/` chưa tạo `config.toml`), để không xung đột môi trường cục bộ của từng thành viên. File cục bộ `.claude/settings.local.json` và `CLAUDE.local.md` đã được đưa vào `.gitignore`.
4. **Không tự thêm `Co-Authored-By`:** Tuân thủ quy tắc Git của TestTap — không tự chèn co-author vào commit hoặc PR trừ khi chủ dự án yêu cầu rõ.
5. **Tôn trọng phiên đang chạy khác:** Kiểm tra `git status -sb` trước khi sửa; giữ nguyên thay đổi chưa commit hoặc worktree của Codex/Antigravity.
6. **Không phân phối `.claude-plugin/`:** TestTap là dự án ứng dụng sử dụng `karpathy-guidelines`, không phải gói marketplace plugin, nên không đặt `.claude-plugin/` ở root để tránh nhiễu cấu trúc repo.
