# TestTap

> Cập nhật 26/12/2026: chủ dự án yêu cầu dùng **SQLite tạm thời**, chuyển dữ liệu MySQL local. Quyết định này thay giới hạn MySQL-only/chưa DB bên dưới; MySQL vẫn được hỗ trợ. Xem [runbook SQLite](docs/engineering/sqlite-temporary.md). Mã đang được kiểm thử/đưa qua PR; không đồng nghĩa production đã chuyển traffic.

Website luyện thi THPT: vào trang, chọn đề, làm bài và xem kết quả ngay, không bắt buộc đăng nhập. Tài khoản dùng để lưu bài đã làm và xem thống kê cá nhân.

## Trạng thái

Backend FastAPI có phiên khách, lưu đáp án, chấm điểm, đóng lượt hết hạn và công cụ nhập JSON đã duyệt. Google OIDC, phiên tài khoản, lịch sử/thống kê đã có mã và test trên MySQL80 8.0.46; chưa có OAuth client để xác minh đăng nhập Google thật. Xem [hướng dẫn backend](backend/README.md) và [cấu hình OAuth](docs/engineering/google-auth.md). Worker crawl/PDF → JSON staging đã có bản đầu, kiểm tra bằng PDF tự tạo; xem [hướng dẫn worker](worker/README.md). MySQL là database duy nhất khi chạy ứng dụng.

PR #1–#12 đã merge vào develop ngày 15/12/2026; #12 tích hợp frontend tài khoản. Thư viện, làm bài và kết quả dùng FastAPI/MySQL; lịch sử và tiến bộ dùng tài khoản server. Khách vẫn làm bài không cần đăng nhập. Chưa triển khai production.

Repository: https://github.com/tranvanhuy13/TestTap

Database ứng dụng: **MySQL 8.0**. QA tích hợp dùng MySQL80 8.0.46 với database riêng. API mẫu giữ RAM chỉ chạy khi bật TESTTAP_API_MODE=mock, không thay backend sản phẩm.

CI GitHub Actions tại `.github/workflows/ci.yml` chạy dependency theo lockfile, frontend build/typecheck, API mẫu và hai job độc lập: `Backend checks (SQLite)` chạy unit test SQLite, worker/OCR và policy; `MySQL integration and acceptance` chạy MySQL 8.0.46, coverage và browser acceptance. MySQL khởi động lỗi không chặn job backend SQLite. `CI summary` vẫn yêu cầu cả hai job cùng các kiểm tra hiện có thành công. Mọi PR áp dụng skill CI và gán nhãn theo RULES.md; nhãn do agent xác minh trên GitHub, chưa có auto-labeler.

## Tài liệu cần duyệt

- [Cấu trúc thư mục](STRUCTURE.md)
- [Yêu cầu và phạm vi MVP](REQUIREMENTS.md)
- [Kiến trúc đề xuất](ARCHITECTURE.md)
- [Skill set và quy trình sử dụng](SKILLS.md)
- [Quy tắc dự án](RULES.md)
- [Git Flow gốc](git-flow.md) và [quy ước áp dụng cho TestTap](docs/engineering/git-workflow.md)
- [Hướng dẫn cho coding agent](AGENTS.md)
- [Kế hoạch triển khai](ROADMAP.md)
- [Quyết định đã chốt và điều kiện nghiệm thu](REVIEW.md)
- [Skill nội bộ và nguồn prompt](.agent/README.md)
- [Prompt tác vụ cho Codex](.codex/README.md)
- [Khảo sát nguồn đề và học liệu](docs/data/source-research.md)
- [Pipeline nhập đề và lời giải](docs/data/import-pipeline.md)

## Dependency Python

Backend và worker dùng chung `pyproject.toml` và `uv.lock` ở root, Python 3.12. Cài [uv](https://docs.astral.sh/uv/getting-started/installation/), chạy `uv sync --locked` rồi dùng `uv run --locked` để chạy lệnh Python. Thêm dependency bằng `uv add <package>` và cập nhật cả manifest/lockfile; CI dùng cùng lockfile.

## Luồng chính

Công cụ admin nhập đề có tại `/admin/crawl` trên FastAPI: chọn nguồn trong danh mục, tạo tác vụ discovery/nhập cặp PDF và xem kết quả kiểm duyệt. Chỉ tài khoản Google trong allowlist `ADMIN_GOOGLE_EMAILS` phía server được sử dụng; admin có nút **Crawl dữ liệu** trên giao diện. Worker chạy riêng, không tự xuất bản. Xem [hướng dẫn admin crawl](docs/data/admin-crawl.md) để cấu hình quyền và chạy hàng đợi.

1. Khách chọn đề đã được duyệt và xuất bản.
2. Bắt đầu lượt làm bài, chọn đáp án và nộp bài.
3. Server chấm điểm và trả kết quả.
4. Người đã đăng nhập được lưu lượt làm và xem thống kê.

Pipeline dữ liệu: nguồn được phép sử dụng → PDF gốc → trích xuất text/OCR → JSON câu hỏi → đối chiếu đáp án → duyệt → xuất bản.
