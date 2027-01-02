# Chọn kiểm thử trong TestTap

Chạy từ root trừ khi ghi thư mục khác. Xác minh lại `frontend/package.json`, `pyproject.toml`, `uv.lock` và `.github/workflows/ci.yml` khi chúng thay đổi; bảng này không thay cấu hình CI. Dùng `.agent/skills/testtap-ci/SKILL.md` để điều tra lỗi và báo trạng thái.

| Thay đổi | Kiểm tra phù hợp |
| --- | --- |
| Tài liệu/rules/skill/workflow Antigravity | `git diff --check`; kiểm tra frontmatter, entrypoint, link, checksum snapshot và đối chiếu dependency runtime theo `.antigravity/REVIEW.md`; không thực thi script snapshot |
| Frontend | Trong `frontend/`: `npm ci`, `npm run build`, `npm test`; không mặc định có lint riêng |
| Backend/PostgreSQL & MySQL | `uv sync --locked`; đặt `TEST_DATABASE_URL` (PostgreSQL 17/Neon dev hoặc MySQL 8.0 QA riêng) và chạy `PYTHONPATH=backend:. uv run --locked python -m unittest discover -s backend/tests -v` theo `backend/README.md` |
| Worker/PDF | `uv run --locked python -m unittest discover -s worker/tests -v`; fixture tự tạo/có quyền, không crawl thật mặc định |
| Contract/DB | Backend + worker + build/test frontend liên quan; migration trên DB thử, không dùng dữ liệu thật |
| UI/luồng khách | Browser QA bản chạy thật: chọn đề → làm bài → nộp → kết quả, quyền/hết hạn/nộp lặp khi liên quan; lịch sử riêng tài khoản; viewport theo yêu cầu dự án (Desktop ưu tiên `agent-browser`, Remote Linux VM dùng `npx agent-browser` / Playwright Chromium / built-in `browser`) |
| Hạ tầng OCI | Đọc RULES.md và docs/engineering/oracle-deployment.md; kiểm tra Compose/Caddy/Terraform theo workflow hiện tại, cả hai root stack; validation không cấp quyền apply/deploy |
| DOCX bàn giao | Cập nhật bằng `python3 scripts/update_handoff_docx.py` (stdlib thuần, không cần `python-docx`); giữ định dạng, render và kiểm tra trang qua LibreOffice local hoặc CI job `Render DOCX handoff` |

Theo cập nhật 02/01/2027 (`docs/engineering/neon-postgres.md`), **Neon PostgreSQL** thay thế hoàn toàn SQLite ứng dụng và chạy kiểm thử thật trong CI (`Backend checks (PostgreSQL)` với `postgres:17-alpine`) song song với MySQL 8.0 (`MySQL integration and acceptance`). Không tự tạo/xóa DB production để làm test. Thiếu OAuth client hoặc PDF thật có quyền thì ghi chưa nghiệm thu phần đó.

Khi có lỗi: tái hiện với cùng lệnh/môi trường, đọc log, tìm nguyên nhân, sửa trong phạm vi đã được giao và chạy lại phần bị ảnh hưởng. Không xóa test, bỏ kiểm tra quyền hoặc sửa assertion chỉ để pass. Không chạy toàn bộ ứng dụng cho thay đổi tài liệu nếu không có lý do.

Mỗi kết quả ghi revision, lệnh, môi trường, trạng thái và phần chưa chạy. Với PR, đọc đủ check `push` + `pull_request` trên HEAD mới nhất; local pass, CI pass, artifact đã publish và nghiệm thu thật là các trạng thái riêng. Bằng chứng dùng báo cáo/ảnh đầu ra thực tế (hoặc render PNG bằng `uv run --locked python scripts/render_evidence_image.py` cho PR không có UI) và publish qua `python3 scripts/publish_pr_artifact.py` hoặc `gh pr-artifact publish` theo `docs/engineering/pr-artifacts.md`.
