# Skill set tối thiểu

Tài liệu này mô tả năng lực và checklist làm việc cho dự án. Có 13 skill trong `.agent/skills/`, được giữ để dùng theo yêu cầu rõ của chủ dự án, không tự kích hoạt theo loại công việc (ngoại lệ CI/nhãn PR, 4 nguyên tắc Karpathy ở mức rule và ưu tiên browser tại AGENTS.md): `karpathy-guidelines`, `testtap-plan`, `testtap-exam-import`, `testtap-review`, `ui-ux-pro-max`, `agent-browser`, `testtap-ci`, `testtap-pr-labels`, `vercel-react-best-practices`, `testtap-workflow`, `testtap-implement`, `testtap-test`, `testtap-pr`. UI/UX, browser và Karpathy Guidelines là bản điều chỉnh có ghi nguồn và LICENSE, không phải bản cài đầy đủ công cụ upstream. React Best Practices giữ nguyên bộ tài liệu upstream gồm 70 rule, khai báo MIT trong SKILL.md. Chưa cài plugin hoặc skill toàn máy. Prompt tác vụ được đồng bộ ở `.codex/prompts/`, `.antigravity/prompts/` và `.claude/prompts/`; prompt hệ thống upstream chỉ lưu tham khảo, xem [.agent/README.md](.agent/README.md).

| Nhóm | Công việc | Điều kiện hoàn thành |
| --- | --- | --- |
| Phân tích sản phẩm | Chuyển yêu cầu thành luồng khách và tài khoản | Có tiêu chí nghiệm thu và phạm vi rõ |
| Web | Danh sách đề, màn hình thi, kết quả, lịch sử | Ưu tiên PC 1440/1280 px, responsive màn hình nhỏ; xử lý tải/lỗi/hết giờ |
| API và dữ liệu | Contract, DB, phiên, chấm điểm, thống kê | Kiểm tra quyền; nộp lặp an toàn; không lộ đáp án |
| Crawl dữ liệu | Thu thập nguồn được phép, tải PDF, chống trùng | Có nguồn gốc, timeout, retry giới hạn và giới hạn tốc độ |
| PDF và chuẩn hóa | Text extraction, OCR khi cần, JSON | Giữ mã đề, công thức, hình ảnh; báo lỗi thay vì đoán |
| Kiểm định đề | So sánh PDF, câu hỏi và đáp án | Validate tự động và có người duyệt xuất bản |
| Kiểm thử | Unit, integration, e2e theo thay đổi | Chứng minh các luồng và lỗi quan trọng hoạt động đúng |

## Khi được yêu cầu dùng React Best Practices

Khi dùng React Best Practices: kiểm tra phiên bản framework, không log cookie/token theo ví dụ upstream, không cache chung dữ liệu riêng các tài khoản và không gửi đáp án qua HTML/RSC trước nộp. Không chuyển lưu bài/chấm điểm sang tác vụ nền không bảo đảm hoàn tất. Không cài dependency chỉ vì rule có ví dụ import. Nguồn và giới hạn kiểm tra nằm tại `.agent/references/react-best-practices-import/REVIEW.md`.

## Cách áp dụng

Skill [testtap-workflow](.agent/skills/testtap-workflow/SKILL.md) điều phối đầu-cuối dùng chung cho **Claude Code**, **Codex** và **Antigravity** (chỉ kích hoạt khi được yêu cầu rõ). Ba entrypoint `testtap-implement`, `testtap-test`, `testtap-pr` dùng lại nội dung workflow để hỗ trợ slash command trên App/CLI/IDE. Các skill chuyên môn trong bảng giữ nguồn hiện có; luồng chạy của cả 3 agent đồng bộ theo `AGENTS.md`, `RULES.md`, `.antigravity/testing.md` và cấu hình từng môi trường ([.antigravity/README.md](.antigravity/README.md), [.codex/README.md](.codex/README.md), [.claude/README.md](.claude/README.md)).

Sau mỗi lượt tạo/cập nhật PR, cập nhật DOCX bàn giao và checklist mô tả theo `docs/engineering/pr-handoff.md`; giữ PR mở/non-draft và ghi rõ việc chưa xong.

1. Đọc `AGENTS.md`, `RULES.md` và yêu cầu liên quan trước khi sửa.
2. Xác định đầu vào, đầu ra và tiêu chí hoàn thành.
3. Thay đổi tối thiểu đủ đáp ứng yêu cầu; cập nhật contract khi định dạng đổi.
4. Chạy kiểm tra phù hợp và ghi rõ kết quả, giới hạn còn lại.
5. First commit đã hoàn tất. Các thay đổi tiếp theo tuân thủ Git Flow và phạm vi được giao; mặc định PR mở, sẵn sàng review, có ảnh minh chứng theo RULES.md. Không tự merge hoặc triển khai.
