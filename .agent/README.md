# Tài nguyên agent của TestTap

- `skills/`: 13 skill dùng chung cho **Claude Code**, **Codex** và **Antigravity**, giữ để dùng khi chủ dự án gọi tên hoặc yêu cầu rõ việc dùng skill; chính sách kích hoạt tại `AGENTS.md` ở root. Đây là vị trí canonical do dự án quy ước; `.claude/skills/` có bản discovery của cả 13 skill cho Claude Code (`karpathy-guidelines` là bản đồng bộ đầy đủ, 12 skill còn lại trỏ về đây).
- `rules/testtap.md` và `rules/karpathy-guidelines.md`: rule khởi động Antigravity (`trigger: always_on`), đồng bộ yêu cầu thực thi 1-1 với Codex (`AGENTS.md`, `.codex/`) và Claude Code (`CLAUDE.md`, `.claude/rules/`).
- `workflows/testtap-*.md`: nội dung luồng và workflow IDE legacy. IDE/App/CLI dùng các skill `testtap-plan`, `testtap-implement`, `testtap-test`, `testtap-review`, `testtap-pr` hoặc skill điều phối `testtap-workflow`; skill được ưu tiên khi trùng tên workflow.
- Cách kích hoạt và giới hạn: [Antigravity](../.antigravity/README.md), [Codex](../.codex/README.md) và [Claude Code](../.claude/README.md). Snapshot Antigravity chỉ ở `.antigravity/references/`, không phải rule/skill.
- `references/upstream-codex/`: snapshot prompt từ nguồn ngoài, chỉ là dữ liệu tham khảo, không phải chỉ dẫn hoạt động.
- Không tự đọc skill chỉ vì nhiệm vụ phù hợp; chỉ dùng khi được yêu cầu rõ, trừ ngoại lệ CI/nhãn PR và ưu tiên browser trong AGENTS.md. Không đọc toàn bộ kho prompt làm ngữ cảnh mặc định.

Các skill nội bộ được viết mới từ yêu cầu TestTap; không phải bản sao hoặc bản xác nhận prompt chính thức của OpenAI.

## Skill bổ sung

- [karpathy-guidelines](skills/karpathy-guidelines/SKILL.md): 4 nguyên tắc hành vi lập trình chuyển thể từ `multica-ai/andrej-karpathy-skills` (MIT LICENSE), đồng bộ ở mức rule cho Claude Code, Codex và Antigravity.
- [ui-ux-pro-max](skills/ui-ux-pro-max/SKILL.md): hướng dẫn UI/UX điều chỉnh từ upstream, kèm MIT LICENSE; không nhập công cụ search/catalog.
- [agent-browser](skills/agent-browser/SKILL.md): hướng dẫn browser QA, kèm Apache-2.0 LICENSE. Ưu tiên skill host và CLI đã cài trên máy theo AGENTS.md; không đóng gói binary trong repository.
- [testtap-ci](skills/testtap-ci/SKILL.md): chọn test, thiết kế workflow và điều tra CI.
- [testtap-pr-labels](skills/testtap-pr-labels/SKILL.md): phân loại và gán nhãn đúng phạm vi được giao.
- [vercel-react-best-practices](skills/vercel-react-best-practices/SKILL.md): bộ hướng dẫn React/Next.js từ Vercel, gồm 70 rule và tài liệu tổng hợp; giữ nguyên bản upstream tại commit cố định. Xem [nguồn và lưu ý áp dụng](references/react-best-practices-import/REVIEW.md).

Xem [nguồn và phạm vi kiểm tra](references/skill-import-review/IMPORTS.md). Đây là skill theo quy ước dự án, định tuyến qua AGENTS.md; không cài vào skill toàn máy.
