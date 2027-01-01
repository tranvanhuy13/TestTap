---
description: Review TestTap theo tác động và bằng chứng, giữ phạm vi read-only khi chỉ được giao review.
---

# Review

1. Đọc `AGENTS.md`, `RULES.md` và `.agent/skills/testtap-review/SKILL.md`; xác định diff/base/revision và yêu cầu liên quan.
2. Kiểm tra đúng/sai, hồi quy, quyền và contract. Chỉ đọc thêm skill UI/React hoặc PDF khi chủ dự án yêu cầu rõ (theo PR #45); chọn kiểm thử bằng `.antigravity/testing.md`.
3. Nêu phát hiện theo tác động kèm file/vị trí, cách tái hiện hoặc bằng chứng. Nếu không tìm thấy lỗi, nêu phạm vi và phần chưa xác minh. Không sửa/commit hoặc tự resolve bình luận người khác từ yêu cầu chỉ review.
