# Khám phá đề — bản thiết kế .fig v3

File bàn giao: **TestTap — Khám phá đề — v3.fig**. Mở bằng chức năng Import của Figma. Đây là ZIP `.fig` với canvas Kiwi/Zstandard chỉnh sửa được, không phải ảnh/SVG đổi đuôi. Bản v2 và mọi node/tài nguyên gốc được giữ nguyên trong bản v3.

Page mới **04 · Khám phá đề — Công khai & cá nhân** gồm 18 frame: khách/học viên, 1440/1280/390 px, mỗi vai trò/kích thước có ba kỳ ngày/tuần/tổng. Tab có 54 liên kết Navigate trong cùng page. Có preview dạng bài ở danh sách tất cả đề, danh sách gần đây dạng dòng gọn và header hệ thống. Số liệu, thời hạn và đề đều minh họa; thiết kế không thực thi thi/lưu đáp án.

`fig-audit.json` ghi ID, kích thước frame và kiểm tra cấu trúc. Đã xác minh encode/decode ổn định, ID duy nhất, parent tồn tại, nội dung toàn bộ 11.164 node gốc không đổi, font Inter trên lớp chữ mới và liên kết tab cùng page. Giữ 1.243 blob cùng ảnh/metadata phụ thuộc. **Chưa xác minh import/prototype của bản v3 trong Figma**; không coi kiểm tra binary là bằng chứng tương thích hoàn toàn.

Các SVG/PNG `guest-1440`, `account-1440`, `guest-390` được render cục bộ từ canvas để kiểm tra bố cục. Đây không phải screenshot từ Figma hoặc ứng dụng. Screenshot React được publish riêng bằng PR Artifact.

Tái tạo từ root, với Python có `zstandard`, Node và thư mục công cụ có `kiwi-schema@0.5.0`, `fzstd@0.1.1`:

```powershell
python scripts/package_exam_discovery_fig.py --source "docs/design/admin-crawl/fig-handoff/TestTap — Đồng bộ giao diện và nhịp học — v2.fig" --output docs/design/exam-discovery/fig-handoff --tools <THU_MUC_CONG_CU_FIG>
```

Không thêm dependency công cụ vào frontend production. Package giữ header version/schema/codec và mọi entry tài nguyên gốc; chỉ thay payload canvas, tên file metadata. Thumbnail nguồn được giữ nguyên như trang hướng dẫn lịch sử.
