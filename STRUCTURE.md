# Cấu trúc thư mục

Tài liệu mô tả cấu trúc thực tế của repository TestTap trên nhánh `develop` sau các PR #1–#83 và đợt tái cấu trúc thư mục backend `backend/app/` theo mô hình miền + nền tảng (`core/`, `db/`, `exams/`, `learner/`, `admin/`).

```text
TestTap/
├── README.md                     # Tổng quan dự án, trạng thái và luồng chính
├── STRUCTURE.md                  # Cấu trúc thư mục hiện hành và lịch sử thay đổi cấu trúc
├── REQUIREMENTS.md               # Yêu cầu và phạm vi MVP
├── ARCHITECTURE.md               # Kiến trúc hệ thống và hạ tầng triển khai
├── SKILLS.md                     # Danh mục skill và quy trình sử dụng
├── RULES.md                      # Quy tắc sản phẩm, hạ tầng và bàn giao PR
├── AGENTS.md                     # Hướng dẫn dùng chung cho coding agent
├── CLAUDE.md                     # Điểm vào cấu hình Claude Code (tham chiếu AGENTS/RULES)
├── ROADMAP.md                    # Kế hoạch triển khai
├── REVIEW.md                     # Quyết định đã chốt và điều kiện nghiệm thu
├── git-flow.md                   # Tài liệu Git Flow gốc do chủ dự án cung cấp
├── Dockerfile                    # Image Python 3.12 non-root cho API/worker
├── pyproject.toml                # Khai báo dependency Python dùng chung (backend + worker)
├── uv.lock                       # Lockfile Python chuẩn cho local và CI
├── .coveragerc                   # Cấu hình đo độ phủ mã Python (`backend/app`, `worker`)
├── .dockerignore
├── .gitattributes
├── .gitignore
├── .python-version
├── .github/                      # Workflow CI/CD, mẫu PR và danh mục nhãn
│   ├── workflows/                # `ci.yml` (push + pull_request) và `deploy.yml`
│   ├── pull_request_template.md
│   └── pr-labels.json
├── .agent/                       # Quy tắc, skill, workflow dùng chung cho 3 agent
│   ├── README.md
│   ├── rules/                    # `testtap.md`, `karpathy-guidelines.md`
│   ├── skills/                   # Kho skill dùng chung (plan, implement, review, CI, labels, UI/UX, karpathy...)
│   ├── workflows/                # Quy trình đầu-cuối khi được yêu cầu rõ
│   └── references/               # Upstream snapshot và ghi chú rà soát
├── .antigravity/                 # Cấu hình riêng Antigravity (README, testing, prompts, REVIEW, references)
│   └── prompts/                  # `plan.md`, `implement.md`, `review.md`
├── .claude/                      # Cấu hình riêng Claude Code (README, rules, prompts, skills/karpathy-guidelines)
├── .codex/                       # Cấu hình riêng Codex (`README.md`, `prompts/`)
├── frontend/                     # React + TypeScript + Vite, ưu tiên PC, có responsive
│   ├── api/                      # Vercel server-side proxy (`proxy.mjs`) gọi HTTPS backend bằng gateway token
│   ├── public/                   # Tài nguyên tĩnh và hình ảnh cục bộ (`images/`)
│   ├── src/
│   │   ├── components/           # Component dùng chung (UI, AccountMenu, ExamText, MathContent, QuickPracticePanel, FeedbackPromptCard...)
│   │   ├── features/             # Mô-đun tính năng: `admin/`, `exam-discovery/`, `study-rhythm/`
│   │   ├── lib/                  # API client, auth, examWorkspace, feedback, guestHistory, library, mathContent, practice, subjects...
│   │   ├── pages/                # Các trang chính (`Library`, `Exam`, `Results`, `History`, `Crawl`)
│   │   ├── App.tsx
│   │   ├── main.tsx
│   │   ├── styles.css
│   │   └── types.ts
│   ├── mock/                     # API mẫu chỉ chạy cục bộ khi bật `TESTTAP_API_MODE=mock`
│   ├── scripts/                  # Script khởi động dev/preview và QA giao diện admin
│   ├── tests/                    # Kiểm thử unit/contract frontend và policy proxy (15 file)
│   ├── package.json
│   ├── package-lock.json
│   ├── tsconfig.json
│   ├── vercel.json
│   └── vite.config.ts
├── backend/                      # API Python (FastAPI + SQLAlchemy, hỗ trợ Neon PostgreSQL và MySQL 8.0)
│   ├── README.md                 # Hướng dẫn chạy local, contract API, CLI và kiểm thử backend
│   ├── .env.example              # Biến môi trường mẫu (không chứa secret thật)
│   ├── app/                      # Mã nguồn ứng dụng tổ chức theo nền tảng + miền nghiệp vụ
│   │   ├── __init__.py
│   │   ├── main.py               # Entrypoint FastAPI (`backend.app.main:app`), middleware, health, exam/attempt/account routes
│   │   ├── cli.py                # Entrypoint CLI (`python -m backend.app.cli`: init-db, migrate, worker, hash, publish, publish-dir, withdraw-*, expire, cleanup-guests)
│   │   ├── core/                 # Nền tảng dùng chung: `assets.py`, `auth.py`, `navigation.py`, `operations.py`, `subjects.py`
│   │   ├── db/                   # Cơ sở dữ liệu & bảo trì: `database.py`, `migrations.py`, `retention.py`, `postgres_transfer.py`
│   │   ├── exams/                # Miền đề thi & làm bài: `catalog.py`, `discovery.py`, `importer.py`, `quick_practice.py`, `service.py`
│   │   ├── learner/              # Miền người học: `feedback.py`, `statistics.py`, `study_rhythm.py`
│   │   └── admin/                # Miền quản trị: `crawl.py`, `management.py`, `ocr.py`, `analyze_tasks.py`, `templates/admin_crawl.html`
│   └── tests/                    # Kiểm thử backend trên PostgreSQL 17 và MySQL 8.0 QA
├── worker/                       # Pipeline crawl, tải PDF/XLSX, OCR và chuẩn hóa đề sang JSON staging
│   ├── README.md
│   ├── __main__.py               # CLI worker
│   ├── adapters.py               # Domain adapters và bộ lọc nguồn
│   ├── admin_jobs.py             # Hàng đợi tác vụ crawl dùng chung với admin API
│   ├── crawl_store.py            # Kho staging SQLite chống trùng checksum
│   ├── crawler.py                # Safe fetcher (robots.txt, allowlist, timeout, retry, rate limit)
│   ├── exam_builder.py           # Tạo gói đề chuẩn hóa từ kết quả trích xuất/OCR
│   ├── ocr.py                    # Trích xuất OCR trang ảnh/PDF
│   ├── parser.py                 # Parser trắc nghiệm đa môn & nhận diện lỗi font toán
│   ├── site_adapters.py          # Adapter theo trang nguồn
│   ├── site_draft.py             # Sinh bản nháp staging từ URL đơn lẻ
│   ├── site_import.py            # Điều phối nhập đề theo URL nguồn
│   ├── xlsx_answers.py           # Đọc bảng đáp án định dạng XLSX nhiều mã đề
│   ├── sources/                  # Hồ sơ cấu hình các nguồn đề đa môn (15 file JSON)
│   └── tests/                    # Kiểm thử worker, adapter, parser đa môn và OCR (5 file)
├── contracts/
│   ├── schemas/                  # JSON Schema (`exam-import.schema.json`)
│   ├── examples/                 # Gói JSON mẫu phục vụ kiểm tra schema (`english-import.sample.json`)
│   └── exams/                    # Danh sách gỡ đề (`withdrawn.json`) và thư mục nạp đề đã duyệt khi triển khai
├── data/
│   ├── raw/                      # PDF/ảnh gốc, không đưa vào Git (chỉ giữ `.gitkeep`)
│   ├── extracted/                # Text/OCR trung gian, không đưa vào Git
│   └── normalized/               # JSON chờ duyệt, không đưa vào Git
├── deploy/                       # Cấu hình runtime Docker Compose, Caddy và tự động hóa VPS
│   ├── compose.app.yml           # Compose cho API, expiry-worker, Caddy và migrate
│   ├── compose.db.yml            # Compose riêng cho MySQL 8.0
│   ├── Caddyfile
│   ├── .env.app.example
│   ├── .env.db.example
│   └── vps/                      # Triển khai blue-green, bootstrap edge, Neon PostgreSQL migrate, smoke gateway và tests
├── infra/                        # Hạ tầng khai báo (GitHub & OCI Terraform lịch sử)
│   ├── github/                   # Tài liệu/cấu hình bảo vệ nhánh GitHub
│   └── oracle/                   # Terraform tách bootstrap/prod, module OCI, killswitch và tests
├── scripts/                      # Công cụ nghiệm thu E2E/browser, chạy OAuth local, cập nhật DOCX và publish PR Artifact
├── docs/
│   ├── product/                  # Luồng màn hình, tiêu chí nghiệm thu
│   ├── engineering/              # Thiết kế kỹ thuật, runbook triển khai, Neon PostgreSQL, bảo mật, bàn giao PR và `evidence/`
│   ├── design/                   # Tài liệu thiết kế `TestTap-Thiet-ke-he-thong.docx`, đặc tả UI (`account-statistics/`, `admin-crawl/`, `admin-members/`, `exam-discovery/`, `exam-feedback/`, `quick-practice.md`)
│   ├── data/                     # Danh mục nguồn, quy trình nhập đề và admin crawl
│   └── reports/                  # Báo cáo chất lượng và kiểm tra định kỳ
└── tests/                        # Khung thư mục gốc (`.gitkeep`); bộ test thực thi hiện đặt trong `backend/tests/`, `frontend/tests/`, `worker/tests/`, `deploy/vps/tests/` và `infra/oracle/tests/`
```

## Các thay đổi cấu trúc thư mục kể từ lần cập nhật `README.md` gần nhất (`eceb72b` → hiện tại)

Lần cập nhật gần nhất của `README.md` trước đợt này nằm ở commit `eceb72b` (PR #50 — tách CI backend SQLite và MySQL). Từ `eceb72b` qua các PR #49 → #83 và đợt tái cấu trúc backend hiện tại, cấu trúc thư mục đã có các thay đổi chính sau:

1. **Tái cấu trúc và mở rộng `backend/`:**
   - Từ `eceb72b` tới PR #83, bổ sung thêm các mô-đun chức năng (`admin_management.py`, `analyze_tasks.py`, `assets.py`, `feedback.py`, `quick_practice.py`, `subjects.py`) cùng 10 bộ kiểm thử mới trong `backend/tests/` (tổng 21 file test).
   - Tái cấu trúc toàn bộ 25 file phẳng trong `backend/app/` thành 5 gói con theo nền tảng + miền nghiệp vụ, giữ nguyên hai entrypoint gốc `backend/app/main.py` và `backend/app/cli.py` để tương thích với `Dockerfile`, `deploy/compose.app.yml` và `deploy/vps/*`:
     - `backend/app/core/`: `assets.py`, `auth.py`, `navigation.py`, `operations.py`, `subjects.py`.
     - `backend/app/db/`: `database.py`, `migrations.py`, `retention.py`, `sqlite_transfer.py`.
     - `backend/app/exams/`: `catalog.py`, `discovery.py` (từ `exam_discovery.py`), `importer.py`, `quick_practice.py`, `service.py`.
     - `backend/app/learner/`: `feedback.py`, `statistics.py`, `study_rhythm.py`.
     - `backend/app/admin/`: `crawl.py` (từ `admin.py`), `management.py` (từ `admin_management.py`), `ocr.py`, `analyze_tasks.py` và thư mục `templates/admin_crawl.html`.
2. **Mở rộng `frontend/` theo tính năng:**
   - Bổ sung `frontend/src/features/admin/`, hoàn thiện các mô-đun `exam-discovery/` và `study-rhythm/`; bổ sung component mới (`AccountMenu.tsx`, `FeedbackPromptCard.tsx`, `MathContent.tsx`, `QuickPracticePanel.tsx`), thư viện hỗ trợ (`examWorkspace.ts`, `feedback.ts`, `guestHistory.ts`, `library.ts`, `mathContent.ts`, `practice.ts`, `subjects.ts`), tài nguyên ảnh cục bộ `frontend/public/images/` và 12 file kiểm thử mới trong `frontend/tests/`.
   - Ghi nhận rõ `frontend/api/proxy.mjs` (Vercel server-side proxy) và `frontend/scripts/admin-ui-qa.mjs` đã có trong cấu trúc thực tế.
3. **Mở rộng `worker/` cho crawl đa môn và staging SQLite:**
   - Bổ sung `worker/adapters.py`, `worker/crawl_store.py`, `worker/exam_builder.py`, `worker/xlsx_answers.py`, mở rộng `worker/sources/` thêm 9 hồ sơ nguồn đa môn (tổng 15 file) và bổ sung `worker/tests/test_domain_adapters.py`, `worker/tests/test_multi_subject_crawl.py`.
4. **Bổ sung `contracts/exams/`:**
   - Thêm thư mục `contracts/exams/` (chứa `withdrawn.json` và dùng cho cơ chế rút/nạp đề tự động khi triển khai SQLite).
5. **Bổ sung công cụ vận hành `deploy/vps/` và `scripts/`:**
   - Bổ sung `deploy/vps/offline_migrate.py` cùng `deploy/vps/tests/test_offline_migrate.py` cho quy trình nâng schema SQLite offline trên VPS.
   - Bổ sung các script nghiệm thu và bàn giao PR trong `scripts/`: `admin_management_acceptance.py`, `feedback_acceptance.py`, `quick_practice_acceptance.py`, `publish_pr_artifact.py`, `render_evidence_image.py`, `update_handoff_docx.py`.
6. **Bổ sung tài liệu thiết kế, kỹ thuật và bằng chứng trong `docs/`:**
   - Thêm `docs/design/admin-members/`, `docs/design/exam-feedback/`, `docs/design/quick-practice.md`.
   - Thêm `docs/engineering/admin-management-api.md`, `docs/engineering/admin-members-frontend.md`, `docs/engineering/quick-practice.md`, cùng bằng chứng tại `docs/engineering/evidence/`.
7. **Đồng bộ cấu hình đa-agent (`.agent/`, `.antigravity/`, `.claude/`, `CLAUDE.md`):**
   - Bổ sung `CLAUDE.md`, `.claude/` (`README.md`, `rules/`, `prompts/`, `skills/karpathy-guidelines/`), `.agent/rules/karpathy-guidelines.md`, `.agent/skills/karpathy-guidelines/`, `.antigravity/prompts/` (`plan.md`, `implement.md`, `review.md`) để thống nhất quy tắc giữa Claude Code, Codex và Antigravity.

## Phân tách trách nhiệm

- `frontend/` phụ trách trải nghiệm người dùng và giao diện luyện thi/quản trị; `frontend/api/proxy.mjs` giữ gateway token ở tầng server Vercel; `frontend/mock/` chỉ dùng cục bộ khi bật `TESTTAP_API_MODE=mock`.
- `backend/app/` phụ trách dữ liệu, xác thực phiên, phân quyền, chấm điểm và lưu lịch sử; các gói con tách rõ nền tảng (`core/`, `db/`) và miền nghiệp vụ (`exams/`, `learner/`, `admin/`).
- `worker/` phụ trách crawl, tải tài liệu, OCR và chuẩn hóa đề ngoài luồng request thi.
- `contracts/` giữ JSON Schema và manifest dùng chung giữa web, API, worker và triển khai.
- `deploy/` và `infra/` tách rõ cấu hình triển khai VPS hiện hành khỏi cấu hình OCI Terraform lịch sử.
