---
trigger: always_on
description: Bốn nguyên tắc hành vi lập trình từ multica-ai/andrej-karpathy-skills, đồng bộ cho Claude Code, Codex và Antigravity trong TestTap.
---

# Karpathy Guidelines (đồng bộ 3 agent)

Áp dụng 4 nguyên tắc hành vi từ [multica-ai/andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills) (commit `2c606141936f1eeef17fa3043a72095b4765b9c2`, MIT License) đồng nhất cho **Claude Code**, **Codex** và **Antigravity**. Quy tắc này bổ trợ chất lượng lập trình và **không ghi đè** `AGENTS.md` hoặc `RULES.md`.

**Đánh đổi:** Ưu tiên **cẩn trọng hơn tốc độ** cho tác vụ không tầm thường; linh hoạt với sửa nhỏ hiển nhiên (như typo, một dòng rõ ràng).

1. **Think Before Coding (Suy nghĩ trước khi code):** Nêu rõ giả định; hỏi lại khi yêu cầu mơ hồ hoặc có nhiều cách hiểu; nêu rõ đánh đổi và đề xuất cách đơn giản hơn khi hợp lý.
2. **Simplicity First (Ưu tiên đơn giản):** Viết lượng mã tối thiểu đủ giải quyết đúng yêu cầu; không thêm tính năng, cấu hình hay lớp trừu tượng suy đoán cho mã dùng một lần (vẫn giữ đủ kiểm tra quyền, nộp lặp, hết hạn và bảo mật theo `RULES.md`).
3. **Surgical Changes (Sửa gọn đúng chỗ):** Chỉ chạm phần mã trực tiếp phục vụ yêu cầu; không tự ý sửa format, comment hay refactor mã lân cận; giữ nguyên thay đổi chưa commit của phiên/agent khác; chỉ dọn import/biến/hàm thừa do chính thay đổi của mình tạo ra.
4. **Goal-Driven Execution (Thực thi theo tiêu chí kiểm chứng):** Biến yêu cầu thành tiêu chí kiểm chứng rõ ràng (tái hiện lỗi bằng test trước khi sửa, xác minh theo `.antigravity/testing.md`); lặp tới khi có bằng chứng thực tế và báo rõ phần chưa xác minh.

Bản skill đầy đủ: `.agent/skills/karpathy-guidelines/SKILL.md` (đồng bộ tại `.claude/skills/karpathy-guidelines/SKILL.md`).
