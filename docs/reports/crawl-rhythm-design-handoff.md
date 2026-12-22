# Bàn giao giao diện crawl và lịch nhịp học

Ngày 22/12/2026. Nguồn mã kiểm thử: `ea8f3c34cc9d64cb699541f0a828316dda466305`, nhánh `codex/feature/crawl-rhythm-design`, base develop `ddeb6ca`. Đây là mã chờ PR review; chưa merge hoặc deploy. Tài liệu/DOCX cuối có thể ở commit tiếp theo chỉ đổi hồ sơ bàn giao.

## Đã làm

- Giữ nút Crawl dữ liệu chỉ cho admin trong web hiện có; trang quản trị giữ kiểm tra quyền server. Đồng bộ typography/màu, điều hướng, form discovery/nhập cặp PDF theo SVG local, responsive desktop/mobile.
- Form gọi API thật hiện có. Nhập cặp PDF giữ metadata contract gồm mã đề, số câu và căn cứ quyền. Kết quả discovery có nút điền vai trò đề/đáp án, không tự enqueue hoặc xuất bản.
- Hàng đợi sắp FIFO, tìm kiếm tên/ID, lọc trạng thái, mở chi tiết, báo lỗi; khóa thêm khi 20 job chờ/chạy. Tiến độ là trạng thái thật, không tạo phần trăm/ETA khi worker chưa cung cấp.
- Đối chiếu ảnh local: danh sách theo thứ tự, PNG/JPEG/WebP, tối đa 10 ảnh và 10 MB/ảnh; xoay, phóng to, lỗi file, thu hồi object URL. Không upload ảnh. OCR server, chỉnh/lưu text, TXT và chuyển kiểm duyệt đều khóa và nêu rõ chưa hỗ trợ.
- Nhịp học dùng API thật đã merge ở #33. Current từ hôm nay UTC+7 lùi một năm theo lịch, gồm hai mốc, 29/2 chặn về 28/2 năm trước. Đọc hai năm qua API cá nhân, hợp nhất theo ngày. Chọn năm chỉ 01/01–31/12 năm đó; tháng căn đúng thứ, đủ ngày kể cả rỗng/tương lai. Desktop đủ tháng, mobile cuộn ngang toàn lịch. Chỉ số tuần/streak giữ dữ liệu server.

## Kiểm chứng

- Frontend build/typecheck PASS; npm test 9/9 PASS, gồm UTC+7, hai mốc Current, năm nhuận 1900/2000/2024/2025/2026, số ngày mỗi tháng, không trùng ngày và logic hoạt động hiện có.
- Agent-browser CLI trên app build thật: crawl 14 nhóm, nhịp học 9 nhóm; các API fixture có nhãn rõ, không tạo phiên Google, không ghi database. Viewport 1440×1000, 1280×900, 390×844. Báo cáo JSON/screenshot tại `artifacts/admin-ui` và `artifacts/study-rhythm-ui` (không commit dữ liệu chạy).
- Kiểm tra nhịp học giữ 366 ô Current/rỗng, 366 ô 2024, 365 ô 2025/2026, 9 ô tương lai cuối năm 2026, màu hoạt động năm trước được ghép qua API, bàn phím và chạm mô phỏng.
- Kiểm tra crawl có role guest/user/admin, form và payload, hàng đợi đầy, FIFO, tìm kiếm/lọc, chọn PDF, loại URL nguy hiểm, ảnh local, API lỗi/thử lại, hết phiên ẩn nội dung.
- CI HEAD cuối, PR Artifact/attachment và render DOCX sẽ được chốt trên PR trong lượt bàn giao; local không có bundled LibreOffice, dùng job Render DOCX handoff hiện có. Không coi local PASS là CI PASS.

## Còn thiếu và bước tiếp theo

- [ ] Worker progress contract: số hoàn thành/tổng, pha xử lý, ETA; API job progress. UI hiện chỉ dùng trạng thái có thật.
- [ ] API/worker OCR: lưu ảnh riêng tư, xác thực từng job/ảnh, nhận dạng và vùng cảnh báo, chỉnh/lưu text, TXT, xác nhận mọi ảnh rồi chuyển duyệt. Giới hạn xem local chưa phải contract upload.
- [ ] Nghiệm thu Google thật, nguồn/PDF thật có quyền, OCR thật, cảm ứng thiết bị vật lý; không suy từ fixture.
- [ ] Hủy/retry job, phục hồi lock, daemon/multi-host và dashboard duyệt candidate chưa có; quy trình CLI hiện hành giữ nguyên.
- [ ] Người được giao review/merge; không tự merge/deploy.

## Rà soát Git và bảo toàn workspace

Đã tách worktree riêng dưới `tmp/crawl-rhythm` từ develop mới nhất; giữ nguyên thay đổi ngoài phạm vi ở workspace gốc. PR #33 đã merged; head `7a4a8cf` là ancestor develop, không có PR mở phụ thuộc, remote SHA khớp; đã xóa nguồn bằng lease và đọc lại remote xác nhận không còn. Giữ local vì không cần xóa worktree/nhánh đang dùng. Giữ remote `codex/oracle-offhost-backup` ở `723527e` vì có commit sau merge (ngoài phạm vi). Không sửa bảo vệ nhánh hoặc cấu hình triển khai.

Nhãn dự kiến theo diff: type: feat; risk: medium (thay UI quản trị/ghép dữ liệu lịch, không đổi quyền/schema); priority: p2; area: frontend, backend, docs, test. Phải đọc lại nhãn thực tế sau tạo PR.

## Bằng chứng đã publish trong lượt PR #34

[PR Artifact #1](https://github.com/tranvanhuy13/TestTap/pull/34/artifacts/1) gắn đúng `ea8f3c34cc9d64cb699541f0a828316dda466305`, đã đọc lại đủ 19 attachment. Trang và 19 ảnh trả GET HTTP 200 không cookie/token. Không dùng preview SVG làm bằng chứng chạy thật. Nhãn remote đã xác minh đúng type: feat, risk: medium, priority: p2 và area: frontend/backend/docs/test; PR OPEN, draft=false.

CI trên snapshot tài liệu `48e87c7`: frontend/scope/infra/render đã PASS; backend/MySQL đang chạy lúc chốt. Render DOCX ban đầu bằng LibreOffice CI 24.2 có đoạn cuối tràn sang trang 44; snapshot cuối rút gọn phần bàn giao mới, cần đọc lại render trên HEAD cuối. Trạng thái CI và render cuối ghi trong mô tả PR sau khi đọc thực tế, không coi trạng thái đang chạy là pass.
