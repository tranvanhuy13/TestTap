# TestTap

> Cập nhật 02/01/2027: chủ dự án yêu cầu thay toàn bộ phần SQLite ứng dụng sang **Neon PostgreSQL** và chuyển dữ liệu VPS qua Neon; MySQL 8.0 vẫn được hỗ trợ. Xem [runbook Neon PostgreSQL](docs/engineering/neon-postgres.md).

Website luyện thi THPT đa môn: vào trang, chọn đề, làm bài (toàn bộ hoặc luyện tập nhanh có tùy chọn xáo trộn) và xem kết quả kèm lời giải ngay, không bắt buộc đăng nhập. Tài khoản Google dùng để lưu lịch sử làm bài trên server, xem thống kê cá nhân, theo dõi nhịp học và gửi phản hồi đề thi.

## Trạng thái

- **Backend (`backend/app/`):** FastAPI + SQLAlchemy hỗ trợ **Neon PostgreSQL** (`psycopg`) và **MySQL 8.0** (`PyMySQL`), tổ chức theo mô hình nền tảng + miền nghiệp vụ (`core/`, `db/`, `exams/`, `learner/`, `admin/`), giữ hai entrypoint chuẩn `backend/app/main.py` và `backend/app/cli.py`. Đã có phiên khách, luyện tập nhanh, khám phá đề, Google OIDC, lịch sử/thống kê, nhịp học, phản hồi sau nộp bài, quản trị thành viên/audit, quản trị crawl/OCR và tài nguyên hình ảnh/LaTeX đa môn. Xem [hướng dẫn backend](backend/README.md) và [cấu hình OAuth](docs/engineering/google-auth.md).
- **Frontend (`frontend/`):** React + TypeScript + Vite (`frontend/src/pages/`, `frontend/src/features/`, `frontend/src/components/`, `frontend/src/lib/`), ưu tiên PC và có responsive; proxy server-side trên Vercel tại `frontend/api/proxy.mjs`. Hỗ trợ đa môn, hiển thị công thức toán KaTeX, hình minh họa câu hỏi, lưu lịch sử khách cục bộ và khu vực quản trị. API mẫu giữ RAM tại `frontend/mock/` chỉ chạy khi bật `TESTTAP_API_MODE=mock`, không thay backend sản phẩm.
- **Worker (`worker/`):** Pipeline crawl theo domain adapter (`adapters.py`, `site_adapters.py`, `sources/`), safe fetcher (`crawler.py`), staging SQLite (`crawl_store.py`), parser đa môn (`parser.py`, `xlsx_answers.py`), OCR (`ocr.py`) và tạo gói đề (`exam_builder.py`). Không tự xuất bản. Xem [hướng dẫn worker](worker/README.md).
- **Triển khai & hạ tầng (`deploy/`, `infra/`):** Đích backend hiện hành là VPS (`deploy/vps/`), frontend là Vercel (`frontend/`). Xem [hướng dẫn VPS](deploy/vps/README.md) và [trạng thái triển khai VPS](docs/engineering/vps-deployment.md). Cấu hình Terraform OCI tại `infra/oracle/` được giữ làm phương án lịch sử.
- **Kiểm thử & CI (`.github/workflows/ci.yml`):** Chạy dependency theo lockfile, frontend build/typecheck/test, API mẫu, kiểm tra VPS/Oracle/DOCX và hai job backend độc lập: `Backend checks (PostgreSQL)` (unit/integration test PostgreSQL 17, worker/OCR và policy) và `MySQL integration and acceptance` (MySQL 8.0.46, coverage và browser acceptance). `CI summary` yêu cầu toàn bộ các kiểm tra bắt buộc thành công.

Repository: https://github.com/tranvanhuy13/TestTap

## Cấu trúc tổng quan và thay đổi gần đây

Cấu trúc thư mục chi tiết và bảng tổng hợp đầy đủ các thay đổi cấu trúc kể từ lần cập nhật `README.md` trước đó (`eceb72b`, PR #50) đến hiện tại nằm tại [STRUCTURE.md](STRUCTURE.md):

- `backend/app/` đã được tách khỏi cấu trúc phẳng thành 5 gói con: `core/`, `db/`, `exams/`, `learner/`, `admin/` (kèm `admin/templates/admin_crawl.html`), giữ nguyên `main.py` và `cli.py` ở gốc `backend/app/`.
- `frontend/` bổ sung khu vực tính năng `frontend/src/features/admin/`, proxy Vercel `frontend/api/proxy.mjs`, ảnh cục bộ `frontend/public/images/` và mở rộng bộ kiểm thử tại `frontend/tests/`.
- `worker/` bổ sung domain adapter đa môn (`adapters.py`, `crawl_store.py`, `exam_builder.py`, `xlsx_answers.py`), 15 hồ sơ nguồn tại `worker/sources/` và bộ test tại `worker/tests/`.
- `contracts/exams/`, `deploy/vps/postgres_migrate.py`, các script bàn giao PR (`scripts/update_handoff_docx.py`, `scripts/publish_pr_artifact.py`, `scripts/render_evidence_image.py`) và cấu hình đồng bộ 3 agent (`CLAUDE.md`, `.claude/`, `.antigravity/prompts/`, `.agent/rules/karpathy-guidelines.md`) đã được bổ sung vào repository.

## Tài liệu cần duyệt

- [Cấu trúc thư mục và thay đổi cấu trúc](STRUCTURE.md)
- [Yêu cầu và phạm vi MVP](REQUIREMENTS.md)
- [Kiến trúc hệ thống](ARCHITECTURE.md)
- [Skill set và quy trình sử dụng](SKILLS.md)
- [Quy tắc dự án](RULES.md)
- [Git Flow gốc](git-flow.md) và [quy ước áp dụng cho TestTap](docs/engineering/git-workflow.md)
- [Hướng dẫn cho coding agent](AGENTS.md) và [cấu hình Claude Code](CLAUDE.md)
- [Kế hoạch triển khai](ROADMAP.md)
- [Quyết định đã chốt và điều kiện nghiệm thu](REVIEW.md)
- [Hướng dẫn backend](backend/README.md) và [runbook Neon PostgreSQL](docs/engineering/neon-postgres.md)
- [Hướng dẫn worker](worker/README.md)
- [Hướng dẫn triển khai VPS](deploy/vps/README.md) và [trạng thái VPS](docs/engineering/vps-deployment.md)
- [Skill nội bộ và nguồn prompt](.agent/README.md), [Antigravity](.antigravity/README.md) và [Codex](.codex/README.md)
- [Khảo sát nguồn đề và học liệu](docs/data/source-research.md)
- [Pipeline nhập đề và lời giải](docs/data/import-pipeline.md)

## Dependency Python

Backend và worker dùng chung `pyproject.toml` và `uv.lock` ở root, Python 3.12. Cài [uv](https://docs.astral.sh/uv/getting-started/installation/), chạy `uv sync --locked` rồi dùng `uv run --locked` để chạy lệnh Python. Thêm dependency bằng `uv add <package>` và cập nhật cả manifest/lockfile; CI dùng cùng lockfile.

## Luồng chính

Công cụ admin nhập đề có tại `/admin/crawl` trên FastAPI: chọn nguồn trong danh mục, tạo tác vụ discovery/nhập PDF hoặc XLSX, phân tích URL/OCR và xem trước trước khi xuất bản. Chỉ tài khoản Google trong allowlist `ADMIN_GOOGLE_EMAILS` phía server được sử dụng; admin có mục **Quản trị** trên giao diện. Worker chạy riêng, không tự xuất bản. Xem [hướng dẫn admin crawl](docs/data/admin-crawl.md) để cấu hình quyền và chạy hàng đợi.

1. Khách chọn đề đã được duyệt và xuất bản (toàn bộ đề hoặc luyện tập nhanh).
2. Bắt đầu lượt làm bài, chọn đáp án và nộp bài.
3. Server chấm điểm trong giao dịch và trả kết quả kèm lời giải.
4. Người đã đăng nhập được lưu lượt làm trên server, xem thống kê, theo dõi nhịp học và gửi đánh giá đề thi.

Pipeline dữ liệu: nguồn được phép sử dụng → PDF/XLSX/ảnh gốc → trích xuất text/OCR → JSON câu hỏi → đối chiếu đáp án → duyệt → xuất bản.
