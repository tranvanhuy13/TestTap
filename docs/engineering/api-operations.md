# Bảo vệ và kiểm tra sẵn sàng API local

## Rate limit

Mặc định mỗi peer socket trong 60 giây: POST /api/attempts tối đa 20, GET /api/auth/google/start tối đa 10, nhóm /api/admin/crawl tối đa 60. Đếm cả request thất bại để giới hạn thử khóa/cấu hình không hợp lệ. Vượt ngưỡng trả 429 JSON tiếng Việt, Retry-After và Cache-Control no-store. Không chặn đọc/lưu/nộp lượt đã có, nên người làm bài vẫn có thể lưu/nộp sau khi nhóm tạo lượt bị giới hạn.

Đây là limiter **trong một process**, dùng monotonic clock và lock bảo vệ thread; lưu tối đa 10.000 key hash peer+nhóm, không lưu cookie/token/raw IP. Khi đầy, loại key hết hạn; nếu vẫn đầy thì chặn tạm thay vì cho bộ nhớ tăng vô hạn. Peer khác và nhóm khác có bộ đếm riêng. Không đọc X-Forwarded-For trực tiếp; ASGI server/proxy phải cấu hình danh sách proxy đáng tin cậy rõ ràng. Không tin header proxy tùy ý từ client.

Phạm vi hiện tại là API local một tiến trình. Restart xóa bộ đếm; nhiều worker/máy không có giới hạn tổng hợp. Trước vận hành nhiều process cần rate limit dùng chung tại ingress hoặc thiết kế MySQL riêng, đo tải/NAT và điều chỉnh ngưỡng. Không coi gói này là chống DDoS hoặc đã nghiệm thu production.

## Health và log

- GET /api/health/live trả status alive, không kết nối DB.
- GET /api/health/ready chạy SELECT 1 qua factory MySQL. Thành công trả ready; lỗi trả 503/status unavailable, không trả URL/credentials/exception message.
- Không có trạng thái heartbeat/worker/backup trong hai endpoint này. Worker chấm và admin crawl vẫn cần giám sát, lịch và cơ chế phục hồi riêng.

Chạy Uvicorn với --no-access-log và log-level info. Logger `uvicorn.error.testtap` kế thừa cấu hình Uvicorn; log hoàn tất chỉ có event/method/route template/status, không có query, path ID thực, cookie, header hoặc body. Rate limit/readiness có sự kiện cảnh báo không chứa peer/secret. Nếu dùng ASGI server khác phải cấu hình logger tương ứng. Proxy/APM cũng cần bỏ query callback; gói này không cấu hình hộ hệ thống ngoài.

Nghiệm thu trên MySQL QA: hồi quy auth/khách/admin, 429/Retry-After và hồi phục sau cửa sổ; lưu/nộp không bị gate; nhóm OAuth/admin độc lập; bộ nhớ giới hạn và khôi phục; ready thành công/DB lỗi; log không chứa code/state/token/credentials. Không dùng các kiểm thử này thay cho OAuth thật, test tải hoặc backup/restore.
