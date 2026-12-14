---
name: testtap-review
description: Review thay đổi TestTap liên quan đến làm bài, chấm điểm, lịch sử và xuất bản đề; chỉ ra lỗi có bằng chứng và cách xác minh.
---

# Review TestTap

Đọc thay đổi và đường gọi liên quan; ưu tiên lỗi ảnh hưởng kết quả hoặc dữ liệu người học.

- Kiểm tra luồng khách không bị yêu cầu đăng nhập.
- Kiểm tra response trước nộp không lộ đáp án hoặc lời giải, server tự tính điểm.
- Kiểm tra truy cập lượt làm, nộp lặp, hết hạn, phiên bản đề và giao dịch ghi kết quả.
- Kiểm tra lịch sử/thống kê thuộc đúng tài khoản, đề lỗi không được xuất bản.

Chạy kiểm tra phù hợp nếu môi trường có hỗ trợ. Mỗi phát hiện cần vị trí file, điều kiện tái hiện, tác động và hướng sửa. Không tuyên bố đã kiểm thử khi chỉ đọc mã. Review không tự cho phép merge, commit hoặc push.
