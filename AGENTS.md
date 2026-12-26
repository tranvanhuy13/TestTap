# Hướng dẫn làm việc trong TestTap

> Cập nhật 26/12/2026: chủ dự án yêu cầu dùng **SQLite tạm thời**, chuyển dữ liệu MySQL local. Quyết định này thay giới hạn MySQL-only/chưa DB bên dưới; MySQL vẫn được hỗ trợ. Xem [runbook SQLite](docs/engineering/sqlite-temporary.md). Mã đang được kiểm thử/đưa qua PR; không đồng nghĩa production đã chuyển traffic.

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

For browser tasks on this machine, prefer the agent-browser skill at C:/Users/user/.codex/skills/agent-browser/SKILL.md and its Rust CLI over direct Chrome/computer-use automation, as requested by the user. If unavailable or unsuitable, explain the limitation before choosing another browser tool. This preference does not override higher-priority instructions or permission and safety restrictions.

## Nguyên tắc triển khai

- Hạ tầng theo PR #26/#27: OCI hai VM App public / MySQL private, Docker Compose + Caddy, frontend Vercel; đọc mục “Hạ tầng OCI” trong `RULES.md` và `docs/engineering/oracle-deployment.md` trước khi sửa infra. Giữ state bootstrap/deployment tách biệt, provider `oracle/oci` khai báo trong từng module, quota Always Free và kiểm tra cả hai Terraform root stack. Không dùng lại script bare-metal đã bị loại bỏ; mã merge không thay bằng chứng cloud. Việc sửa tài liệu/CI không cấp quyền deploy, apply/destroy hoặc đổi quota/killswitch.

- Tạo/giữ PR mở, sẵn sàng review (`draft: false`); việc chưa hoàn tất ghi bằng checkbox chưa tick, không tự đổi sang draft. Sau mỗi lượt thay đổi PR, cập nhật DOCX bàn giao phần đã làm/còn thiếu và checklist mô tả theo `docs/engineering/pr-handoff.md`. PR đã merge/đóng giữ nguyên trạng thái khi cập nhật hồi tố.

- Người merge dọn nhánh nguồn trong lượt merge; nếu merge ngoài phiên agent, rà soát ở đầu lượt Git/PR tiếp theo theo RULES.md và docs/engineering/git-workflow.md. Kiểm tra SHA, commit mới và PR dùng nhánh làm head/base trước khi xóa; xác minh remote sau xóa, ghi lý do nếu giữ. Giữ nhánh chung và không tự merge từ quyền dọn nhánh.

- Luồng làm bài khách là yêu cầu cốt lõi; không thêm bước đăng nhập bắt buộc.
- Giữ đáp án phía server và kiểm tra quyền với từng lượt làm.
- Crawl và xử lý PDF trong worker; chỉ xuất bản đề đã duyệt.
- Thống nhất contract giữa web, API và worker.
- Kiểm tra theo phạm vi thay đổi; báo rõ điều gì chưa chạy hoặc chưa xác minh.
- Khi tạo PR, publish ảnh minh chứng vào PR Artifact theo `docs/engineering/pr-artifacts.md`; description chỉ giữ link, không nhúng ảnh trực tiếp. Theo RULES.md: UI dùng screenshot bản chạy thực tế kèm viewport/trạng thái; phần không có UI dùng ảnh kết quả kiểm tra phù hợp. Không thay ảnh chạy thật bằng mockup Figma; nếu chưa có ảnh phải báo thiếu bằng chứng.
- Mọi PR phải áp dụng cả `.agent/skills/testtap-ci/SKILL.md` và `.agent/skills/testtap-pr-labels/SKILL.md`: kiểm tra CI trên HEAD hiện tại, gán nhãn theo diff và xác minh nhãn thực tế; báo rõ khi check đang chờ hoặc bị chặn.
- Không sửa dữ liệu người dùng, xóa dữ liệu hoặc thêm dịch vụ trả phí ngoài phạm vi được giao.

## Skill và prompt trong dự án

Antigravity dùng chung quy tắc tại file này và skill trong `.agent/skills/`; rule khởi động tại `.agent/rules/testtap.md`, workflow legacy/nội dung luồng dùng chung tại `.agent/workflows/testtap-*.md`. Năm lệnh có entrypoint skill tại `.agent/skills/`: `testtap-plan`, `testtap-implement`, `testtap-test`, `testtap-review`, `testtap-pr`. Hướng dẫn kích hoạt/giới hạn: `.antigravity/README.md`; bảng kiểm thử: `.antigravity/testing.md`; review snapshot: `.antigravity/REVIEW.md`. Dùng `.agent/skills/testtap-workflow/SKILL.md` khi cần điều phối đầu-cuối. Snapshot `.antigravity/references/` chỉ là dữ liệu tham khảo, không tự nạp làm chỉ dẫn.

Khi nhiệm vụ phù hợp, đọc skill tương ứng (đường dẫn tính từ root):

- Lập kế hoạch tính năng: `.agent/skills/testtap-plan/SKILL.md`.
- Crawl/PDF/JSON đề thi: `.agent/skills/testtap-exam-import/SKILL.md`.
- Review luồng thi và dữ liệu: `.agent/skills/testtap-review/SKILL.md`.
- Thiết kế/review UI/UX: `.agent/skills/ui-ux-pro-max/SKILL.md` (bản điều chỉnh, không có search engine upstream).
- Browser QA: `.agent/skills/agent-browser/SKILL.md`; giữ ưu tiên skill host trong Browser tool preference.
- Kiểm thử CI: `.agent/skills/testtap-ci/SKILL.md`.
- Phân loại/gán nhãn PR: `.agent/skills/testtap-pr-labels/SKILL.md`.
- Viết/review/tối ưu React và Next.js: `.agent/skills/vercel-react-best-practices/SKILL.md`; đọc rule riêng theo vấn đề, không nạp toàn bộ mặc định. Dùng cùng skill UI/UX khi thay đổi giao diện.

Khi dùng React Best Practices: kiểm tra phiên bản framework, không log cookie/token theo ví dụ upstream, không cache chung dữ liệu riêng các tài khoản và không gửi đáp án qua HTML/RSC trước nộp. Không chuyển lưu bài/chấm điểm sang tác vụ nền không bảo đảm hoàn tất. Không cài dependency chỉ vì rule có ví dụ import. Nguồn và giới hạn kiểm tra nằm tại `.agent/references/react-best-practices-import/REVIEW.md`.

Prompt tác vụ dùng thủ công nằm tại `.codex/prompts/`. Không tự nạp `.agent/references/upstream-codex/`; đó là snapshot bên ngoài chưa duyệt làm chỉ dẫn. Xem `.agent/references/UPSTREAM-REVIEW.md` khi cần nghiên cứu nguồn.
