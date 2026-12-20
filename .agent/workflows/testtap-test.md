---
description: Chọn và chạy kiểm thử TestTap theo phạm vi, gắn kết quả với revision thật.
---

# Kiểm thử

1. Đọc `AGENTS.md`, diff hiện tại và `.agent/skills/testtap-ci/SKILL.md`.
2. Đọc `.antigravity/testing.md`, xác minh lệnh trong manifest/workflow hiện tại. Chạy kiểm tra phù hợp với thay đổi và thành phần tiêu thụ contract; ghi điều kiện DB/fixture/browser.
3. Với UI/luồng khách, làm Browser QA theo ưu tiên AGENTS.md và chụp bản chạy thật nếu cần bằng chứng. Không dùng dữ liệu người dùng hoặc crawl website thật cho test mặc định.
4. Báo lệnh, revision, môi trường, pass/fail/skipped/blocked và giới hạn. Không sửa mã từ yêu cầu chỉ kiểm thử; không tick CI từ local pass.
