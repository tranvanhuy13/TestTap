# Nghiệm thu nền tảng — 15/12/2026

Mã kiểm tra d32dd30, nền develop f5ba6fd; working tree sạch khi E2E hoàn tất. Bản bàn giao sau chỉ thêm DOCX/ảnh/báo cáo. FastAPI, MySQL80 QA và Vite production preview chạy thật; không bật API mock hay giả Google.

Ảnh đã xem lại: library-1440 (1440×1000), library-1280 (1280×900), guest-results-1440 (1440×1000), login-390 (390×844). Fixture tự biên soạn, không phải đề chính thức/PDF thật đã nghiệm thu. Các ID QA của lần chạy được dọn đúng phạm vi.

34/34 backend tests MySQL và 8/8 worker fixture đạt; E2E có assertion cho bắt đầu khách/không lộ đáp án, save/reload, chấm/nộp lặp, chuyển login, mobile và hết giờ. Python statement+branch coverage tổng hợp 83%; file CLI chưa được test đủ và report giữ nguyên thiếu sót đó. Node mock server có 91,57% line và 87,93% branch; không phải coverage React.

Lighthouse desktop ba lần: performance 100/100/99, accessibility 100/100/100, best-practices 100/100/100, SEO 100/100/100. Trước sửa: performance 99/99/98, accessibility 95, best-practices 96, SEO 91. Đã sửa tương phản chữ phụ, favicon 404 và robots trả SPA. Không có screenshot trước sửa trong lượt này; baseline ghi từ báo cáo thực. Đây chỉ là phép đo thư viện local, không chứng nhận toàn bộ accessibility/production.

quality-summary.json chứa số đo từ công cụ, không chứa secret. DOCX được render qua Microsoft Word local; ảnh trang bàn giao và kết quả kiểm tra bố cục ghi sau khi xem đủ mọi trang. Google chặn agent-browser sign-in nên chưa tạo OAuth client hoặc kiểm tra Google thật. PDF thật có quyền, TTL/vận hành, reviewer độc lập, enforcement GitHub và OCR/dạng đề mở rộng vẫn thiếu.

DOCX cuối: Microsoft Word render 17 trang; đã xem từng trang, sửa trang trắng ở bản render đầu. Trang bìa và trang bàn giao 17 được đính kèm.
