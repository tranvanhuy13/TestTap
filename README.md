# TestTap

Website luyện thi THPT: vào trang, chọn đề, làm bài và xem kết quả ngay, không bắt buộc đăng nhập. Tài khoản dùng để lưu bài đã làm và xem thống kê cá nhân.

## Trạng thái

Đã có frontend React + TypeScript theo thiết kế Figma PC v2: thư viện đề, làm bài, kết quả/lời giải, lịch sử và tiến bộ cục bộ. Backend Python và worker chưa khởi tạo dịch vụ; chưa triển khai production.

Repository dự kiến: https://github.com/tranvanhuy13/TestTap

Database đã chọn: **MySQL**. Backend Python và tích hợp MySQL chưa triển khai; API mẫu frontend hiện giữ dữ liệu phiên ở RAM.

CI GitHub Actions tại `.github/workflows/ci.yml` chạy cài dependency theo lockfile, build/typecheck và test API mẫu. Mọi PR áp dụng skill CI và gán nhãn theo RULES.md; nhãn do agent xác minh trên GitHub, chưa có auto-labeler.

## Chạy frontend

Yêu cầu Node.js 22.12+ (đã kiểm tra trên 22.19) và npm. Từ `frontend/`:

```powershell
npm ci
npm run dev
```

Mở http://127.0.0.1:5173. `npm run dev` khởi động Vite và API mẫu chỉ bind loopback. Đáp án nằm trong `frontend/mock/`, không được import vào bundle trình duyệt. Dữ liệu phiên API ở RAM, mất khi khởi động lại; bản kết quả bạn chủ động lưu ở trình duyệt vẫn xem lại được.

```powershell
npm run build
npm test
npm run preview
```

Preview ở http://127.0.0.1:4173 cũng dùng API mẫu. Bản build tĩnh cần backend `/api` khi triển khai thật; không đưa mock server lên production. Chưa có Google OAuth; nút lưu cho phép lưu demo trên thiết bị, không giả tài khoản đăng nhập.

Tham chiếu: [Figma PC v2](https://www.figma.com/design/NbBO6ExwHbxnwh3md32KMW?node-id=17-159), [ghi chú tích hợp FE](docs/engineering/frontend.md).

## Tài liệu cần duyệt

- [Cấu trúc thư mục](STRUCTURE.md)
- [Yêu cầu và phạm vi MVP](REQUIREMENTS.md)
- [Kiến trúc đề xuất](ARCHITECTURE.md)
- [Skill set và quy trình sử dụng](SKILLS.md)
- [Quy tắc dự án](RULES.md)
- [Git Flow gốc](git-flow.md) và [quy ước áp dụng cho TestTap](docs/engineering/git-workflow.md)
- [Hướng dẫn cho coding agent](AGENTS.md)
- [Kế hoạch triển khai](ROADMAP.md)
- [Các quyết định chờ duyệt](REVIEW.md)
- [Skill nội bộ và nguồn prompt](.agent/README.md)
- [Prompt tác vụ cho Codex](.codex/README.md)
- [Khảo sát nguồn đề và học liệu](docs/data/source-research.md)
- [Pipeline nhập đề và lời giải](docs/data/import-pipeline.md)

## Luồng chính

1. Khách chọn đề đã được duyệt và xuất bản.
2. Bắt đầu lượt làm bài, chọn đáp án và nộp bài.
3. Server chấm điểm và trả kết quả.
4. Người đã đăng nhập được lưu lượt làm và xem thống kê.

Pipeline dữ liệu: nguồn được phép sử dụng → PDF gốc → trích xuất text/OCR → JSON câu hỏi → đối chiếu đáp án → duyệt → xuất bản.
