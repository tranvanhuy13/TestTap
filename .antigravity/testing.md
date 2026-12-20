# Chọn kiểm thử trong TestTap

Chạy từ root trừ khi ghi thư mục khác. Xác minh lại `frontend/package.json`, `pyproject.toml`, `uv.lock` và `.github/workflows/ci.yml` khi chúng thay đổi; bảng này không thay cấu hình CI. Dùng `.agent/skills/testtap-ci/SKILL.md` để điều tra lỗi và báo trạng thái.

| Thay đổi | Kiểm tra phù hợp |
| --- | --- |
| Tài liệu/rules/skill/workflow Antigravity | `git diff --check`; kiểm tra frontmatter, entrypoint, link, checksum snapshot và đối chiếu dependency runtime theo `.antigravity/REVIEW.md`; không thực thi script snapshot |
| Frontend | Trong `frontend/`: `npm ci`, `npm run build`, `npm test`; không mặc định có lint riêng |
| Backend/MySQL | `uv sync --locked`; đặt `TEST_DATABASE_URL` tới MySQL QA cô lập, rồi `uv run --locked python -m unittest discover -s backend/tests -v` theo backend/README.md |
| Worker/PDF | `uv run --locked python -m unittest discover -s worker/tests -v`; fixture tự tạo/có quyền, không crawl thật mặc định |
| Contract/DB | Backend + worker + build/test frontend liên quan; migration trên DB thử, không dùng dữ liệu thật |
| UI/luồng khách | Browser QA bản chạy thật: chọn đề → làm bài → nộp → kết quả, quyền/hết hạn/nộp lặp khi liên quan; lịch sử riêng tài khoản; viewport theo yêu cầu dự án |
| Hạ tầng OCI | Đọc RULES.md và docs/engineering/oracle-deployment.md; kiểm tra Compose/Caddy/Terraform theo workflow hiện tại, cả hai root stack; validation không cấp quyền apply/deploy |
| DOCX bàn giao | Giữ định dạng, render và kiểm tra các trang; CI job Render DOCX handoff tạo nguồn render, cần xem trang trước khi khẳng định kiểm tra trực quan |

Backend cần biến môi trường test đúng hướng dẫn và không dùng SQLite thay MySQL. Không tự tạo/xóa DB thật để làm test. Thiếu OAuth client hoặc PDF thật có quyền thì ghi chưa nghiệm thu phần đó.

Khi có lỗi: tái hiện với cùng lệnh/môi trường, đọc log, tìm nguyên nhân, sửa trong phạm vi đã được giao và chạy lại phần bị ảnh hưởng. Không xóa test, bỏ kiểm tra quyền hoặc sửa assertion chỉ để pass. Không chạy toàn bộ ứng dụng cho thay đổi tài liệu nếu không có lý do.

Mỗi kết quả ghi revision, lệnh, môi trường, trạng thái và phần chưa chạy. Với PR, đọc check trên HEAD mới nhất; local pass, CI pass, artifact đã publish và nghiệm thu thật là các trạng thái riêng. Bằng chứng dùng báo cáo/ảnh đầu ra thực tế theo docs/engineering/pr-artifacts.md.
