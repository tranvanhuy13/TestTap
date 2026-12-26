# Bằng chứng FE quản trị và sửa trạng thái menu

Ngày 26/12/2026. Workspace nền `cdcffb3`, thay đổi chưa commit. Ảnh chụp FE React chạy thật bằng agent-browser 0.45.0 với API/tài khoản tổng hợp tại `127.0.0.1:5192`, không phải phiên admin production. Banner QA trong ảnh thể hiện giới hạn này. Fixture không được import vào frontend sản phẩm.

## Ảnh

| File | Viewport / trạng thái |
| --- | --- |
| [login-history-desktop.png](login-history-desktop.png) | 1440×1050, khách vào Lịch sử → đăng nhập, Lịch sử xanh/gạch dưới |
| [login-progress-desktop.png](login-progress-desktop.png) | 1440×1050, khách vào Tiến bộ → đăng nhập, Tiến bộ xanh/gạch dưới |
| [members-desktop.png](members-desktop.png) | 1440×1050, admin QA, danh sách thành viên và thanh điều hướng admin |
| [profile-desktop.png](profile-desktop.png) | 1440×1050, hồ sơ, thống kê và các bài gần đây |
| [results-desktop.png](results-desktop.png) | 1440×1050, danh sách kết quả và trạng thái bài |
| [review-desktop.png](review-desktop.png) | 1440×1050, lọc câu sai và mở phần đối chiếu |
| [review-mobile.png](review-mobile.png) | 390×1000, đối chiếu câu trả lời, dialog cuộn dọc |
| [results-mobile.png](results-mobile.png) | 390×1000, tổng quan và bộ lọc responsive |
| [attempt-in-progress.png](attempt-in-progress.png) | 1440×1050, không hiển thị điểm/đáp án khi chưa kết thúc |
| [status-write-error.png](status-write-error.png) | 1440×1050, lỗi ghi tổng hợp, dialog không báo thành công |

Ảnh được xem lại trực quan trong lượt thực hiện. Bản thiết kế HTML trước đó tại `docs/design/admin-members` vẫn là tài liệu thiết kế riêng, không thay thế ảnh FE này.

## Kiểm tra

- Browser xác nhận màu Tiến bộ `rgb(11, 107, 80)`, pseudo-element gạch dưới 3px và `aria-current=page` sau redirect `/login?next=%2Fprogress`. Lịch sử được kiểm tra qua ảnh và unit test cùng helper.
- Browser QA script 12 kiểm tra: tìm tên tiếng Việt; phân trang server; đổi bộ lọc về trang đầu; cập nhật trạng thái rồi tải lại hồ sơ; nhật ký; chặn tài khoản thường; 404 chưa khả dụng; lỗi 503; quyền 403; dữ liệu rỗng; hủy tìm kiếm cũ khi đổi query; hết phiên loại bỏ dữ liệu quản trị và giữ đích đăng nhập. Tất cả đã qua trên fixture server.
- Kiểm tra thủ công: lý do trống làm nút xác nhận bị khóa; lỗi ghi hiển thị và API QA vẫn giữ trạng thái cũ; gửi lại thành công sau khi bỏ lỗi QA; bài đang làm không hiển thị kết quả; Escape đóng dialog; lọc câu sai đúng năm câu và có thể mở giải thích.
- Mobile 390 px: trang không tràn ngang, menu admin có vùng cuộn riêng, mục Quản trị và Kết quả cùng giữ trạng thái chọn; dialog và câu trả lời xếp dọc. Chưa kiểm toán accessibility đầy đủ.

Kết quả kiểm tra cuối:

| Lệnh / kiểm tra | Kết quả |
| --- | --- |
| `npm run build` | Qua TypeScript và Vite production build; admin thành chunk riêng |
| `npm test` | 18/18 qua (demo API, nhịp học sẵn có, navigation, CSV và admin API adapter) |
| `npm run test:coverage` | 13/13 qua; coverage chỉ áp dụng các module được lệnh nạp, không phải coverage toàn bộ giao diện |
| `node --test tests/proxy.test.mjs` | 4/4 qua; public proxy vẫn chặn admin |
| Python unittest `test_navigation.py` | 2/2 qua, không cần DB; kiểm tra allowlist redirect mới và đường dẫn ngoài/lạ |
| `git diff --check` theo phạm vi mã sửa | Qua |
| Browser script QA local | 12/12 qua; bổ sung kiểm tra 1280 px không tràn ngang |

Không có CI remote cho thay đổi chưa push; không có test Google thật, API admin thật, MySQL cho chức năng mới hoặc triển khai production. QA loopback được giữ chạy ở cổng 5192 để chủ dự án có thể xem FE, có banner dữ liệu tổng hợp. Không thêm dependency.
