# Cấu trúc thư mục

Phạm vi review: PR #1 chứa CI, quy tắc và yêu cầu hệ thống; mã frontend và ảnh chạy thật nằm riêng trong PR #2. Các mô tả FE đã hoạt động bên dưới nói về nhánh PR #2, chưa phải develop.

```text
TestTap/
├── README.md
├── REQUIREMENTS.md
├── STRUCTURE.md
├── ARCHITECTURE.md
├── SKILLS.md
├── RULES.md
├── git-flow.md              # Tài liệu Git Flow gốc do chủ dự án cung cấp
├── AGENTS.md
├── ROADMAP.md
├── REVIEW.md
├── .gitignore
├── .agent/                  # Skill nội bộ và snapshot prompt tham khảo
│   ├── skills/              # 8 skill: plan, import, review, UI/UX, browser, CI, PR labels, React
│   └── references/          # Upstream snapshot, manifest và ghi chú kiểm tra
├── .codex/                  # Hướng dẫn và prompt tác vụ dùng thủ công
│   └── prompts/             # plan.md, implement.md, review.md
├── frontend/                # React + TypeScript + Vite, ưu tiên PC
│   ├── src/                 # Component, trang, API client và CSS
│   ├── mock/                # API mẫu chỉ chạy cục bộ, không bundle vào FE
│   ├── scripts/             # Khởi động dev/preview với API mẫu
│   └── package.json
├── backend/                 # Backend Python, chưa khởi tạo dịch vụ
├── worker/                  # Crawl/PDF Python, chưa triển khai
├── contracts/
│   ├── schemas/             # JSON Schema cho đề, câu hỏi, lượt làm
│   └── examples/            # Dữ liệu mẫu tự tạo hoặc được phép sử dụng
├── data/
│   ├── raw/                 # PDF gốc, không đưa vào Git
│   ├── extracted/           # Text/OCR trung gian, không đưa vào Git
│   └── normalized/          # JSON chờ duyệt, không đưa vào Git
├── docs/
│   ├── product/             # Luồng màn hình, tiêu chí nghiệm thu
│   ├── engineering/         # Thiết kế API, DB, xác thực
│   └── data/                # Danh mục nguồn, quy trình duyệt đề
├── tests/
│   ├── unit/                # Chấm điểm, kiểm tra dữ liệu, parser
│   ├── integration/         # API, DB, worker
│   └── e2e/                 # Làm bài khách, lịch sử người dùng
├── scripts/                # Lệnh hỗ trợ phát triển và nhập dữ liệu
└── infra/                  # Docker, cấu hình triển khai sau khi duyệt
```

Các thư mục trống có `.gitkeep` để giữ cấu trúc khi commit. Frontend đã có mã React/TypeScript và lockfile. Backend Python, worker và triển khai production chưa thực hiện. `frontend/mock/` là bộ mô phỏng API cho development, không thay backend Python.

Web phụ trách trải nghiệm; API phụ trách dữ liệu, quyền truy cập và chấm điểm; worker phụ trách tác vụ dữ liệu dài. `contracts/` giữ định dạng trao đổi thống nhất giữa các thành phần.
