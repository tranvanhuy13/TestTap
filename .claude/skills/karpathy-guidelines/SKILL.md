---
name: karpathy-guidelines
description: Nguyên tắc hành vi giúp giảm lỗi lập trình phổ biến của LLM (suy nghĩ trước khi code, ưu tiên đơn giản, sửa tối thiểu đúng phạm vi, thực thi theo tiêu chí kiểm chứng); dùng chung cho Claude Code, Codex và Antigravity trong TestTap.
license: MIT
---

# Karpathy Guidelines (TestTap)

Bản đồng bộ cho Claude Code discovery; nguồn canonical nằm tại `.agent/skills/karpathy-guidelines/SKILL.md`. Chuyển thể từ [multica-ai/andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills) (commit `2c606141936f1eeef17fa3043a72095b4765b9c2`, MIT License), áp dụng đồng nhất cho **Claude Code**, **Codex** và **Antigravity** trong TestTap. Không ghi đè các quy tắc nghiệp vụ, bảo mật, Git Flow hay quyền thao tác trong `AGENTS.md` và `RULES.md`.

**Đánh đổi (Tradeoff):** Bộ nguyên tắc này ưu tiên **cẩn trọng hơn tốc độ**. Với sửa nhỏ rõ ràng (ví dụ sửa typo hoặc một dòng hiển nhiên), áp dụng linh hoạt để tránh kéo dài trao đổi không cần thiết.

## 1. Suy nghĩ trước khi code (Think Before Coding)

**Không tự giả định. Không giấu sự mơ hồ. Nêu rõ đánh đổi.**

Trước khi triển khai:
- Nêu rõ các giả định; nếu chưa chắc chắn về yêu cầu hoặc tác động dữ liệu/quyền, dừng lại hỏi thay vì đoán.
- Nếu có nhiều cách hiểu, trình bày ngắn gọn các phương án và đánh đổi thay vì tự chọn âm thầm.
- Nếu có cách tiếp cận đơn giản hơn, đề xuất rõ ràng.
- Khi gặp điểm mơ hồ hoặc xung đột tài liệu/mã nguồn, chỉ ra cụ thể phần chưa rõ trước khi sửa.

## 2. Ưu tiên đơn giản (Simplicity First)

**Viết lượng mã tối thiểu đủ giải quyết đúng vấn đề. Không thêm thứ suy đoán.**

- Không thêm tính năng, cấu hình hoặc độ linh hoạt ngoài phạm vi được yêu cầu.
- Không tạo tầng trừu tượng cho đoạn mã chỉ dùng một lần.
- Không thêm nhánh xử lý cho kịch bản không thể xảy ra, nhưng giữ đầy đủ kiểm tra quyền, nộp lặp, hết hạn và không lộ đáp án theo `RULES.md`.
- Nếu giải pháp 200 dòng có thể viết gọn còn 50 dòng rõ ràng hơn, hãy đơn giản hóa.

## 3. Sửa gọn đúng chỗ (Surgical Changes)

**Chỉ chạm vào phần thật sự cần thiết. Chỉ dọn phần thừa do chính thay đổi của mình tạo ra.**

Khi chỉnh sửa mã có sẵn:
- Không tự ý "cải thiện", đổi format hoặc refactor phần mã/comment lân cận không liên quan.
- Tuân thủ phong cách sẵn có của file/module đang sửa.
- Giữ nguyên thay đổi chưa commit của phiên/agent khác trong workspace; nếu thấy dead code có sẵn ngoài phạm vi, chỉ nêu ra chứ không tự xóa.
- Dọn import, biến, hàm trở thành thừa do chính thay đổi hiện tại tạo ra.

**Tiêu chí kiểm tra:** Mỗi dòng diff phải truy vết trực tiếp về yêu cầu hiện tại.

## 4. Thực thi theo mục tiêu kiểm chứng được (Goal-Driven Execution)

**Xác định tiêu chí hoàn thành rõ ràng trước khi sửa. Lặp cho tới khi xác minh được bằng chứng.**

- Chuyển yêu cầu thành mục tiêu có thể kiểm chứng:
  - "Sửa lỗi X" → tái hiện bằng test lỗi trước, rồi sửa cho test pass.
  - "Thêm validate" → viết test cho đầu vào hợp lệ và không hợp lệ, rồi làm cho pass.
  - "Refactor X" → đảm bảo test liên quan pass trước và sau thay đổi.
- Với tác vụ nhiều bước, nêu ngắn gọn từng bước kèm kiểm tra tương ứng theo `.antigravity/testing.md`.
- Không coi đọc mã tĩnh hoặc local pass là đã nghiệm thu CI/production; luôn báo rõ phần chưa xác minh.
