# Bằng chứng vận hành API — 15/12/2026

Mã kiểm tra dabd180, nền develop f5ba6fd. 39/39 backend tests đạt trên MySQL80 QA, không skipped; gồm 5 ca operations: giới hạn và Retry-After/hồi phục, giữ đường lưu/nộp bài, nhóm OAuth/admin độc lập, bộ nhớ giới hạn và đồng thời, health/log không lộ dữ liệu nhạy cảm. Test logger gửi code/state/token tổng hợp, xác nhận không xuất hiện trong log/response; không dùng secret thật.

`handoff-page-19.png` raster từ DOCX thật bằng Microsoft Word, ghi kết quả test và giới hạn; không phải screenshot terminal hoặc bằng chứng vận hành nhiều máy. 18 trang đầu giống từng byte PNG của snapshot TTL đã kiểm tra; trang 19 được xem riêng. Tổng cộng 19 trang, không thấy mất nội dung/tràn/cắt hoặc trang trắng ngoài ý muốn.

Rate limit chỉ trong một process, chưa giới hạn dùng chung hay DDoS; health DB không đại diện worker. Chưa giám sát/khôi phục worker, backup/restore, proxy/APM hoặc production. Mã độc lập #13/#14, DOCX giữ snapshot chung; khi hợp nhất phải giữ đủ các phần bàn giao.
