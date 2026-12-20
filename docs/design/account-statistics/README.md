# Thiết kế thống kê tài khoản — TestTap

## Trạng thái bàn giao

**Chưa cập nhật trực tiếp Figma.** Đã tạo session và đọc được danh sách trang trong [file TestTap hiện có](https://www.figma.com/design/NbBO6ExwHbxnwh3md32KMW?node-id=17-159): `Page 1` và `PC v2 — Desktop first`. Bước đọc thư viện bị Figma trả lỗi hết lượt MCP của gói Starter; dừng thao tác Figma tại đây. Không coi bộ SVG này là canvas đã cập nhật hoặc đã kiểm chứng thư viện Figma.

Bộ SVG local là phương án bàn giao trong khi bị chặn. Có 9 màn, 587 lớp chữ SVG và các nhóm/vector riêng; không nhúng ảnh raster của giao diện. Chưa kiểm chứng cách Figma xử lý text khi nhập SVG hoặc liên kết component/token sau nhập. PNG trong `previews/` chỉ là ảnh **thiết kế**, không phải bằng chứng ứng dụng chạy thật. Bằng chứng ứng dụng ở `docs/engineering/evidence/account-statistics/` giữ nguyên.

## Đồng bộ với hệ thống

- Font thiết kế: Inter, fallback Segoe UI. Màu và radius lấy từ `frontend/src/styles.css`: brand `#0b6b50`, brand-dark `#07503d`, tint `#edf7f1`, canvas `#f6f8f6`, text `#202923`, muted `#66706b`, line `#e2e7e3`, red `#a33030`; bo góc 8 px, nút 6 px.
- Giữ logo BookOpen, tên TestTap, ba mục Thư viện đề/Lịch sử/Tiến bộ, nút tài khoản và footer hiện có. Icon dùng lại Lucide đang được frontend sử dụng; không thêm thư viện hoặc font vào ứng dụng.
- PC: khoảng cách lề 48 px, KPI bốn cột, điểm qua từng bài bên trái/phân bố câu trả lời bên phải; kết quả theo môn và giải thích phía dưới. Ưu tiên 1440/1280 px.
- Mobile 390 px: lề 20 px, KPI hai cột; biểu đồ và phân bố xếp dọc. Lịch sử dùng card để tránh bảng tràn ngang; bố cục card đã áp dụng vào frontend trong lượt tiếp tục #17; bảng desktop được ẩn bằng breakpoint.
- Bộ lọc theo môn và 7 ngày/30 ngày/toàn bộ, UTC+7, không thêm chức năng ngoài phạm vi MVP. Lịch sử minh họa đúng 20 lượt/trang, tổng 24 lượt. Các màn dùng dữ liệu tổng hợp, không phải dữ liệu tài khoản thật.
- Chỉ số có tên/đơn vị, nhãn đúng/sai/bỏ trống và số phần trăm; điểm 0 không được dùng thay trạng thái rỗng. Chưa tuyên bố đạt kiểm toán accessibility đầy đủ.

## Danh sách màn

| File SVG | Kích thước | Nội dung |
| --- | --- | --- |
| progress-1440-populated.svg | 1440×1480 | Tiến bộ PC, biểu đồ và phân bố hai cột |
| progress-1280-populated.svg | 1280×1480 | Tiến bộ PC hẹp |
| progress-390-populated.svg | 390×2160 | Tiến bộ mobile |
| history-1440.svg | 1440×2580 | Lịch sử bảng, tìm kiếm, 20 lượt và phân trang |
| history-390.svg | 390×4400 | Lịch sử mobile dạng card, 20 lượt và phân trang |
| progress-1440-loading.svg | 1440×1000 | Đang tải, placeholder không trình bày như số liệu |
| progress-1440-empty.svg | 1440×1000 | Không có kết quả, giữ bộ lọc và nút chọn đề |
| progress-1440-error.svg | 1440×1000 | Lỗi tải, nút thử lại |
| session-expired-390.svg | 390×1000 | Hết phiên, đăng nhập Google hoặc tiếp tục làm khách |

## Xem và tái tạo

Mở từng SVG bằng trình duyệt hoặc xem PNG tương ứng trong `previews/`; không cần cài công cụ để xem các ảnh đã có. Để tái tạo, dùng Python 3.12 và Node theo `frontend/package.json`. Từ root, cài dependency theo lockfile và browser trước khi render:

```powershell
cd frontend
npm ci
npx --no-install agent-browser install
cd ..
python scripts/build_account_design.py
python scripts/check_account_design.py
python scripts/check_account_design.py --render
```

Trên Linux cần thư viện hệ thống cho browser, thay lệnh cài browser bằng `npx --no-install agent-browser install --with-deps` từ `frontend/`, như CI; bước này có thể cần quyền quản trị. Hai lệnh tạo/kiểm tra SVG không có `--render` chỉ cần Python, không cần browser.

Lệnh render dùng agent-browser từ dependency frontend, chỉ mở server loopback và đóng session do nó tạo. Đã kiểm tra 9 SVG parse được, không có image/script nhúng, toàn bộ text nằm trong canvas; đã xem preview các nhóm PC/mobile/trạng thái. Font render phụ thuộc font cài trên máy; chưa có báo cáo font matching từ Figma vì công cụ bị chặn.

## Khi Figma có quyền truy cập lại

1. Trong file TestTap, đọc lại frame PC v2 và component/style/variable đang dùng; chọn đúng trang đích trước khi ghi.
2. Tạo nhóm màn “Tài khoản — Thống kê MVP” cạnh màn tài khoản hiện có; có thể dùng SVG làm nguồn import, không nhập PNG làm UI.
3. Kiểm tra text sau import và dựng lại lớp text/component nếu importer outline chữ; tái sử dụng header, button, input, card và token của file. SVG chưa có auto-layout Figma hoặc liên kết library.
4. Kiểm tra crop, overlap, typography, responsive; trả link node mới và preview Figma. Chỉ khi đó mới đánh dấu cập nhật Figma hoàn tất.

PR #17 chứa thiết kế nguồn, preview và bàn giao. Lượt tiếp tục đã áp dụng cấu trúc bố cục vào frontend: KPI riêng, biểu đồ/phân bố hai cột, lịch sử mobile card và placeholder khi tải. Ảnh ứng dụng mới nằm ở `docs/engineering/evidence/account-statistics-applied/`; ảnh trong thư mục previews vẫn là thiết kế, không thay bằng chứng sản phẩm. Không tuyên bố pixel-perfect với canvas Figma vì chưa ghi/đọc lại được canvas.
