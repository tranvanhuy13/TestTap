# Giao diện khám phá đề

Thiết kế frontend ban đầu ngày 26/12/2026, đã merge qua PR #41. Backend tương thích đã được bổ sung trên nhánh feature/exam-discovery-api; xem [thiết kế, migration và kiểm thử backend](exam-discovery-backend.md). Chưa áp migration hoặc triển khai phiên bản mới lên production. Các mô tả “backend chưa có” ở phần lịch sử bên dưới là trạng thái tại thời điểm bàn giao frontend.

## Hành vi đã có trong frontend

- Giữ nguyên `Header` trong `components/UI.tsx`, gồm vai trò admin hiện có; không tạo header riêng.
- Mục phổ biến nằm ngoài điều kiện tài khoản, có ba tab ngày/tuần/tổng. Tab hỗ trợ trái/phải/Home/End, `aria-selected`, focus và `tabpanel`. Đổi tab remount kết quả và hủy request cũ, không cho response cũ ghi đè kỳ mới.
- Cột tài khoản chỉ mount sau khi xác thực. Đổi tài khoản remount theo user ID, không dùng cache chung/localStorage. Các request cá nhân độc lập: lỗi gần đây không chặn bài dở hay thư viện. Phiên 401 đi qua cơ chế auth hiện hành.
- Bài dở hiển thị số câu, hạn nộp theo giờ Việt Nam; thời gian tiến từ `serverNow` bằng đồng hồ đơn điệu. Lượt hết hạn dùng nhãn “Xem bài”; mở đúng `/attempts/{id}` để backend hiện hành kiểm tra quyền, đóng/chấm khi cần. Không tạo lượt mới khi tiếp tục.
- Gần đây có ba dòng ban đầu, mở rộng tối đa 20 đề đã tải. Ghi xem khi chi tiết đề đã tải thành công và có tài khoản; POST là tác vụ tùy chọn, thất bại không chặn làm bài. Không ghi lịch sử cục bộ cho khách.
- Thư viện giữ tìm kiếm, môn, dạng bài, thời lượng, sắp xếp và bắt đầu bài khách. Preview SVG theo dạng bài, không có đáp án/lời giải hoặc ảnh đề giả. Ảnh trang trí có alt rỗng, kích thước cố định và tải lười.
- API 404/405/501 hiển thị “Mục này đang được chuẩn bị”; lỗi khác có nút thử lại. Rỗng khác với lỗi. Không suy số lượt từ thứ tự thư viện hoặc tạo thống kê minh họa trong sản phẩm.

## Contract frontend và backend tương thích

Các timestamp là ISO 8601 có múi giờ; API dùng camelCase như frontend hiện hành. Summary đề dùng `Exam` hiện có: id/title/category/description/questionCount/durationSeconds/source, có thể thêm subject/version. Không có đáp án/lời giải trước nộp.

| Route | Response/ghi dữ liệu |
| --- | --- |
| GET `/api/exams/popular?period=day\|week\|all` | `{period, timezone: "Asia/Ho_Chi_Minh", periodStart, periodEnd, generatedAt, items: [{exam, attemptCount}]}`. Tối đa 5 đề, count nguyên dương, không trùng exam ID. `all` cho phép mốc null. |
| GET `/api/me/recent-exams?limit=20` | `{items: [{exam, lastViewedAt}]}`, tối đa 20, mới nhất trước, không trùng đề. |
| POST `/api/me/recent-exams/{examId}` | Upsert thời gian server theo user/đề đã xuất bản; phản hồi `{saved: true}`. Cần xác thực, Origin/CSRF và quyền theo chính sách backend. |
| GET `/api/me/in-progress-attempts?limit=20` | `{serverNow, items: [{id, exam, answeredCount, questionCount, endsAt}]}`. Chỉ lượt của user, tối đa 20, hạn gần nhất trước, summary đúng phiên bản. Không dùng route lịch sử `/me/attempts` để tránh thay contract đã nộp hiện có. |

Backend hiện thực: đếm mỗi attempt tạo thành công đúng một lần, gồm khách và tài khoản. Ngày từ 00:00 UTC+7; tuần từ thứ Hai; khoảng nửa mở. Tổng theo dữ liệu còn lưu nếu chưa có counter bền vững trước retention. Gộp phiên bản theo exam ID, đề hiện xuất bản, hòa hạng dùng exam ID. Cần kiểm tra MySQL, nộp/tạo lặp, retention, quyền từng user và index trước khi nghiệm thu thống kê thật.

## Chạy và kiểm tra

Trong `frontend/`: `npm ci`, `npm run build`, `npm test`. Bốn test model mới kiểm tra kỳ/timezone, lỗi dữ liệu thay vì số 0, dữ liệu lặp, timestamp và tiến độ vượt tổng câu.

`node scripts/discovery-qa.mjs` chạy frontend tại `http://127.0.0.1:5188` với fixture loopback. Chỉ script QA import các câu tự biên soạn từ mock; không được import script/fixture vào `src`. Chọn trạng thái bằng `/__qa__/scenario?user=guest|account&status=data|empty|error|unavailable|loading` rồi tải lại trang. Script không đăng nhập Google thật, không ghi MySQL và không cung cấp endpoint QA cho bundle production.

Đã kiểm tra bằng agent-browser trên React/Vite: 1440/1280/390, chuyển tab bằng bàn phím, khách không gọi `/api/me/*`, tìm kiếm/xóa lọc, mở rộng gần đây, nhãn bài hết giờ, lỗi/rỗng/404 không chặn thư viện. Luồng khách dùng API mẫu. Kết quả này không thay bằng chứng FastAPI/MySQL/OAuth hoặc tiếp tục bài thật trên production.

## Thiết kế và bàn giao

File `.fig` mới nằm tại `docs/design/exam-discovery/fig-handoff/`. Bổ sung page mới vào nguồn v2, giữ nguyên toàn bộ node/tài nguyên gốc. Có 18 frame và 54 liên kết chuyển tab trong cùng page; font Inter. Preview native-vector local chỉ để xem thiết kế, không thay screenshot ứng dụng. Chưa xác minh import bản v3 trong Figma.

Đóng gói lại bằng `scripts/package_exam_discovery_fig.py`; dependency công cụ nằm ngoài app. DOCX và PR Artifact ghi revision thực sự được kiểm tra, tình trạng CI và phần backend/import chưa nghiệm thu. Giữ PR mở/non-draft, không tự merge/deploy.

Backend mới giữ số đếm sau TTL bằng bucket archive ghi cùng transaction xóa; đọc chi tiết trong tài liệu backend. Recent/ongoing dùng phiên thật, không cần đổi payload React. Đã có bài acceptance nối React với FastAPI/SQLite thật; Google thật và production vẫn cần nghiệm thu riêng.
