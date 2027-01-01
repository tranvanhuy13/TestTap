---
description: Tạo hoặc cập nhật PR TestTap với CI, nhãn, DOCX và PR Artifact đúng revision.
---

# Bàn giao PR

1. Xác minh nhiệm vụ đã cho phép tạo/cập nhật PR. Đọc `AGENTS.md`, `.agent/skills/testtap-workflow/SKILL.md`, `git-flow.md` và `docs/engineering/git-workflow.md`.
2. Áp dụng `.agent/skills/testtap-ci/SKILL.md` và `.agent/skills/testtap-pr-labels/SKILL.md`; đọc diff, kiểm tra base và rà nhánh đã merge theo quy trình. Không trộn thay đổi khác.
3. Chạy kiểm tra phù hợp, tự review, cập nhật DOCX bằng `python3 scripts/update_handoff_docx.py` theo `docs/engineering/pr-handoff.md`. Tách/push nhánh theo chuẩn Git Flow (`feature/*`, `bugfix/*`, `hotfix/*`, `release/*`) để kích hoạt đủ CI `push` + `pull_request`; không tự thêm co-author khi nhiệm vụ chưa yêu cầu.
4. Tạo/giữ PR mở `draft: false` theo đầy đủ 7 mục của `.github/pull_request_template.md`. Tạo ảnh minh chứng (hoặc render PNG bằng `uv run --locked python scripts/render_evidence_image.py` cho PR không có UI) và publish qua `python3 scripts/publish_pr_artifact.py` (hoặc `gh pr-artifact publish`) theo `docs/engineering/pr-artifacts.md`; đọc lại artifact, SHA, attachment và quyền reviewer. Description chỉ dùng link artifact và tóm tắt; lỗi preview/upload để checkbox chưa tick.
5. Gán đúng bộ `type`/`risk`/`priority`/`area` từ nhãn có thật; đọc lại nhãn và đủ cả CI `push` + `pull_request` trên HEAD hiện tại. Báo URL, revision, kết quả và việc còn thiếu. Không tự merge hoặc deploy.
