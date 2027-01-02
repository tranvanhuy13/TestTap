# Hướng dẫn làm việc trong TestTap

> Cập nhật 02/01/2027: chủ dự án yêu cầu thay toàn bộ phần SQLite ứng dụng sang **Neon PostgreSQL** và chuyển dữ liệu VPS qua Neon; MySQL 8.0 vẫn được hỗ trợ và `worker/crawl_store.py` giữ làm cache crawl CLI cục bộ. Xem [runbook Neon PostgreSQL](docs/engineering/neon-postgres.md). Mã đang được kiểm thử/đưa qua PR; không đồng nghĩa production đã chuyển traffic.

Trạng thái ngày 15/12/2026: PR #1–#12 đã merge vào develop tại f5ba6fd. #7 từng merge vào nhánh backend; frontend tài khoản đã tích hợp qua #12. Nguồn remote #6/#7/#11/#12 đã dọn và xác minh sau merge. Google thật và PDF thật có quyền vẫn chưa nghiệm thu. Database chỉ dùng MySQL; quyết định MVP tại REVIEW.md.

## Trạng thái và quyền thao tác

- Quyền triển khai hiện hành: backend tại VPS `161.248.147.14` (Ubuntu 24.04 x86_64, 4 vCPU/4 GB/30 GB), frontend giữ Vercel `testtap.io.vn`; proxy server-side `/api/*` gọi HTTPS `api.testtap.io.vn` bằng gateway token. Không đổi CNAME gốc Vercel. Chưa triển khai database/migration/worker; MySQL dự kiến Aiven sau, không tự tạo dịch vụ trả phí hoặc đổi/xóa OCI.
- Chủ dự án yêu cầu tự động hóa theo luồng mới ngày 25/12/2026: frontend Git integration từ `develop`; backend sau push CI xanh của HEAD develop được GitHub runner build/push GHCR, VPS chỉ pull digest, chạy candidate, kiểm tra rồi reload Caddy chuyển traffic; chỉ stop/remove container cũ sau probe/drain đạt. Không build API trên VPS. Workflow/config được review qua PR, không tự merge. Xem `deploy/vps/README.md` và `docs/engineering/vps-deployment.md`.

- Dự án có frontend React + TypeScript + Vite, backend FastAPI/SQLAlchemy/MySQL, worker PDF text và admin crawl. Auth đã tích hợp, có test MySQL80 8.0.46 nhưng chưa có OAuth client thật; chưa triển khai production.
- Được tạo, chỉnh sửa tài liệu và bộ khung trong workspace.
- Chủ dự án đã cho phép first commit trên main và tạo develop ngày 14/12/2026. Ngoại lệ bootstrap này chỉ áp dụng commit khởi đầu; các thay đổi tiếp theo theo Git Flow và chỉ dẫn của chủ dự án. Chưa cho phép triển khai.
- Đọc `README.md`, `REQUIREMENTS.md`, `ARCHITECTURE.md`, `SKILLS.md` và `RULES.md` trước khi triển khai.
- Dùng tiếng Việt cho tài liệu; dùng tiếng Anh cho tên file mã nguồn và định danh.
- Đọc `git-flow.md` cùng `docs/engineering/git-workflow.md` khi làm việc với Git. Bản gốc là tài liệu tham khảo; không tự chạy các bước commit/push trong đó. Không commit trực tiếp lên main/master; yêu cầu bảo vệ nhánh không cho phép first commit hoặc push.

## Browser tool preference

For browser tasks on a Windows desktop machine, prefer the agent-browser skill at C:/Users/user/.codex/skills/agent-browser/SKILL.md and its Rust CLI over direct Chrome/computer-use automation, as requested by the user. On a Linux Remote VM (when the desktop machine is off and the Windows host path is absent), note the platform limitation briefly and use `npx agent-browser`, Playwright Chromium, or the built-in `browser` subagent to capture real running screenshots. This preference does not override higher-priority instructions or permission and safety restrictions.

## Nguyên tắc triển khai

- Hạ tầng theo PR #26/#27: OCI hai VM App public / MySQL private, Docker Compose + Caddy, frontend Vercel; đọc mục “Hạ tầng OCI” trong `RULES.md` và `docs/engineering/oracle-deployment.md` trước khi sửa infra. Giữ state bootstrap/deployment tách biệt, provider `oracle/oci` khai báo trong từng module, quota Always Free và kiểm tra cả hai Terraform root stack. Không dùng lại script bare-metal đã bị loại bỏ; mã merge không thay bằng chứng cloud. Việc sửa tài liệu/CI không cấp quyền deploy, apply/destroy hoặc đổi quota/killswitch.

- Luôn tách nhánh từ `develop` theo tiền tố Git Flow `feature/<ten>`, `bugfix/<ten>`, `hotfix/<ten>`, `release/<ten>` (không dùng `feat/*`, `fix/*`) để bảo đảm chạy đủ cả CI `push` + `pull_request` (20 checks thay vì 11 checks).
- Tạo/giữ PR mở, sẵn sàng review (`draft: false`); dùng đầy đủ 7 mục của `.github/pull_request_template.md`; việc chưa hoàn tất ghi bằng checkbox chưa tick, không tự đổi sang draft. Sau mỗi lượt thay đổi PR, cập nhật DOCX bàn giao (`docs/design/TestTap-Thiet-ke-he-thong.docx`) bằng `python3 scripts/update_handoff_docx.py` (stdlib thuần, chạy được trên cả Desktop và Remote VM không cần `python-docx`) và checklist mô tả theo `docs/engineering/pr-handoff.md`. PR đã merge/đóng giữ nguyên trạng thái khi cập nhật hồi tố.

- Người merge dọn nhánh nguồn trong lượt merge; nếu merge ngoài phiên agent, rà soát ở đầu lượt Git/PR tiếp theo theo RULES.md và docs/engineering/git-workflow.md. Kiểm tra SHA, commit mới và PR dùng nhánh làm head/base trước khi xóa; xác minh remote sau xóa, ghi lý do nếu giữ. Giữ nhánh chung và không tự merge từ quyền dọn nhánh.

- Luồng làm bài khách là yêu cầu cốt lõi; không thêm bước đăng nhập bắt buộc.
- Giữ đáp án phía server và kiểm tra quyền với từng lượt làm.
- Crawl và xử lý PDF trong worker; chỉ xuất bản đề đã duyệt.
- Thống nhất contract giữa web, API và worker.
- Kiểm tra theo phạm vi thay đổi; báo rõ điều gì chưa chạy hoặc chưa xác minh.
- Khi tạo PR (trên cả Desktop và Remote VM), tự động tạo ảnh minh chứng và publish vào PR Artifact theo `docs/engineering/pr-artifacts.md` bằng `python3 scripts/publish_pr_artifact.py` (dùng `$GH_ARTIFACT_UPLOAD_TOKEN` / GitHub REST API, không cần cài sẵn extension `gh-pr-artifact`) hoặc `gh pr-artifact publish`; description chỉ giữ link artifact đã xác minh, không nhúng ảnh trực tiếp. Theo RULES.md: UI dùng screenshot bản chạy thực tế kèm viewport/trạng thái; phần không có UI dùng ảnh kết quả kiểm tra phù hợp (có thể render bằng `uv run --locked python scripts/render_evidence_image.py`). Không thay ảnh chạy thật bằng mockup Figma; nếu chưa có ảnh phải báo thiếu bằng chứng.
- Mọi PR phải áp dụng cả `.agent/skills/testtap-ci/SKILL.md` và `.agent/skills/testtap-pr-labels/SKILL.md`: chờ và xác minh đủ CI `push` + `pull_request` trên HEAD hiện tại, gán nhãn theo diff và xác minh nhãn thực tế; báo rõ khi check đang chờ hoặc bị chặn.
- Không sửa dữ liệu người dùng, xóa dữ liệu hoặc thêm dịch vụ trả phí ngoài phạm vi được giao.

## Nguyên tắc hành vi lập trình (Karpathy Guidelines)

Áp dụng đồng nhất cho **Claude Code**, **Codex** và **Antigravity** (chuyển thể từ `multica-ai/andrej-karpathy-skills` commit `2c606141936f1eeef17fa3043a72095b4765b9c2`, MIT; bản skill đầy đủ tại `.agent/skills/karpathy-guidelines/SKILL.md` và `.claude/skills/karpathy-guidelines/SKILL.md`). Quy tắc này ưu tiên **cẩn trọng hơn tốc độ** (linh hoạt với sửa nhỏ hiển nhiên) và không ghi đè quy tắc nghiệp vụ, bảo mật hay Git/PR trong `AGENTS.md` và `RULES.md`:

- **Think Before Coding:** Nêu rõ giả định, trình bày các cách hiểu/đánh đổi khi yêu cầu mơ hồ và hỏi lại thay vì tự đoán.
- **Simplicity First:** Viết mã tối giản vừa đủ đúng yêu cầu, không thêm tính năng, cấu hình hay trừu tượng thừa cho mã dùng một lần (vẫn giữ đủ kiểm tra quyền, nộp lặp, hết hạn và bảo mật theo `RULES.md`).
- **Surgical Changes:** Chỉ sửa phần mã trực tiếp phục vụ yêu cầu; không refactor/format lây lan sang phần lân cận; giữ nguyên thay đổi chưa commit của phiên/agent khác; chỉ dọn import/biến/hàm thừa do chính thay đổi của mình tạo ra.
- **Goal-Driven Execution:** Định nghĩa tiêu chí kiểm chứng cụ thể (tái hiện lỗi bằng test trước khi sửa, chọn kiểm tra theo `.antigravity/testing.md`), lặp đến khi có bằng chứng thực tế và ghi rõ phần chưa xác minh.

## Đồng bộ và chống xung đột 3 agent (Claude Code, Codex, Antigravity)

- **Một nguồn sự thật chung:** `AGENTS.md` và `RULES.md` là nguồn quy tắc chính; `.antigravity/testing.md` là bảng chọn kiểm thử chung; `.agent/skills/` là kho skill chuẩn dùng chung cho cả 3 agent.
- **Điểm vào riêng từng agent (không ghi đè lẫn nhau):**
  - **Codex:** đọc `AGENTS.md` và prompt tác vụ trong `.codex/prompts/`.
  - **Antigravity:** đọc `.agent/rules/testtap.md`, `.agent/rules/karpathy-guidelines.md`, `.antigravity/README.md`, `.antigravity/testing.md` và `.antigravity/prompts/`.
  - **Claude Code:** đọc `CLAUDE.md` (`@AGENTS.md`, `@RULES.md`), `.claude/rules/testtap.md`, `.claude/rules/karpathy-guidelines.md`, `.claude/skills/` (bản discovery của 13 skill, trỏ về `.agent/skills/`) và `.claude/prompts/`.
- **Chống xung đột phiên làm việc:** Luôn kiểm tra `git status -sb` trước khi sửa; giữ nguyên thay đổi chưa commit và worktree của phiên/agent khác. Không tự ý sửa/xóa thư mục cấu hình của agent khác (`.claude/`, `.codex/`, `.antigravity/`, `.agent/rules/`) trừ khi có yêu cầu đồng bộ đa-agent. Giữ cấu hình cục bộ (`.claude/settings.local.json`, `CLAUDE.local.md`) ngoài Git. Không tự thêm `Co-Authored-By`, đổi Git identity, hoặc tạo symlink/hook/MCP/auto-run khi chưa được yêu cầu.

## Skill và prompt trong dự án

Luồng chạy của **Antigravity**, **Codex** và **Claude Code** **bắt buộc tuân thủ** cùng nguồn quy tắc (`AGENTS.md`, `RULES.md`, `.antigravity/testing.md`, `.agent/skills/`) và cấu hình riêng của từng môi trường (`.antigravity/` + `.agent/rules/` cho Antigravity; `.codex/` cho Codex; `CLAUDE.md` + `.claude/` cho Claude Code).

Theo PR #45, tạm thời chỉ đọc và áp dụng skill theo tác vụ khi chủ dự án gọi tên skill hoặc yêu cầu rõ việc dùng skill/workflow. Yêu cầu thực hiện công việc như lập kế hoạch, sửa React, review hay kiểm thử không tự kích hoạt skill. Không tự nạp danh mục, nội dung skill hoặc chuỗi workflow để chọn skill; giữ nguyên các file trong `.agent/skills/` (và `.claude/skills/`) để dùng khi được yêu cầu. Quy tắc này áp dụng chung cho Claude Code, Codex và Antigravity, kể cả các hướng dẫn tự gọi skill trong tài liệu khác.

Ngoại lệ: hai skill CI/nhãn vẫn bắt buộc khi tạo/cập nhật PR như quy định ở trên; 4 nguyên tắc Karpathy (ở mức rule) và Browser tool preference vẫn áp dụng mặc định. Khi người dùng yêu cầu một skill/workflow, chỉ đọc thêm các tham chiếu cần thiết cho yêu cầu đó.

Prompt tác vụ trong `.codex/prompts/`, `.antigravity/prompts/`, `.claude/prompts/` và workflow trong `.agent/workflows/` chỉ dùng khi được yêu cầu rõ. Không tự nạp `.agent/references/upstream-codex/` hoặc `.antigravity/references/` thành chỉ dẫn.
