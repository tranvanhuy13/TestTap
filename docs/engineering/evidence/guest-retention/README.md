# Bằng chứng retention — 15/12/2026

Mã kiểm tra 20459d4 trên nền develop f5ba6fd. Backend 39/39 tests đạt trên MySQL80 QA, không skipped, gồm 5 test retention và hai worker đồng thời. Test apply thực sự xóa fixture đủ hạn, giữ bài tài khoản/đang làm/mốc lỗi, kiểm tra dry-run mặc định và phân trang. Kết nối cleanup của test được khoanh vào version fixture riêng để không xóa dữ liệu sẵn có trong QA.

`handoff-page-18.png` là ảnh raster từ DOCX thật qua Microsoft Word, ghi kết quả kiểm tra và giới hạn; không phải screenshot terminal hoặc chứng minh đã vận hành cleanup trên dữ liệu người dùng. Bản DOCX 18 trang đã xem: 17 trang đầu giống từng byte PNG của snapshot PR #13 đã kiểm tra, trang TTL 18 được kiểm tra riêng. Không thấy mất nội dung/tràn/cắt hoặc trang trắng ngoài ý muốn.

Chưa cài lịch chạy, chưa backup/restore, chưa chạy apply trên database người dùng và chưa merge/deploy. Mã TTL độc lập với PR #13; DOCX dùng snapshot chung có cả bàn giao của #13, cần giữ đầy đủ khi hợp nhất tài liệu.
