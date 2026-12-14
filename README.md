# TestTap

Website luyện thi THPT: vào trang, chọn đề, làm bài và xem kết quả ngay, không bắt buộc đăng nhập. Tài khoản dùng để lưu bài đã làm và xem thống kê cá nhân.

## Trạng thái

Đây là bộ khung và tài liệu thiết kế; chủ dự án đã cho phép first commit và tạo nhánh develop ngày 14/12/2026. Chưa có ứng dụng chạy được hoặc dịch vụ triển khai.

Repository dự kiến: https://github.com/tranvanhuy13/TestTap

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
