# Quyết định đã chốt và điều kiện nghiệm thu

> Cập nhật 26/12/2026: chủ dự án yêu cầu dùng **SQLite tạm thời**, chuyển dữ liệu MySQL local. Quyết định này thay giới hạn MySQL-only/chưa DB bên dưới; MySQL vẫn được hỗ trợ. Xem [runbook SQLite](docs/engineering/sqlite-temporary.md). Mã đang được kiểm thử/đưa qua PR; không đồng nghĩa production đã chuyển traffic.

Cập nhật ngày 15/12/2026 theo chỉ dẫn chủ dự án: database chỉ dùng MySQL; các lựa chọn còn lại giao agent chốt trong phạm vi MVP. Đây là quyết định sản phẩm/kỹ thuật, không cấp quyền tự merge, triển khai dịch vụ trả phí hoặc xóa dữ liệu.

## 1. Công nghệ và database

- Chỉ dùng **MySQL 8.0** cho database ứng dụng, phát triển và QA tích hợp trên dịch vụ MySQL80 8.0.46 bằng database/tài khoản thử nghiệm riêng có quyền giới hạn. Không thêm PostgreSQL, SQLite fallback, Redis hay database dịch vụ khác.
- Giữ React + TypeScript + Vite, FastAPI + SQLAlchemy/PyMySQL, worker Python; Python 3.12 và uv.lock chung. Unit test SQLite đang có là công cụ cô lập kiểm tra, không phải database runtime hoặc lựa chọn thay MySQL.
- Một repository tách frontend/backend/worker; đáp án và chấm điểm nằm phía server, quyền kiểm tra theo từng lượt/tài khoản.

## 2. Nội dung và dạng bài MVP

- Ưu tiên Tiếng Anh THPT, trắc nghiệm một đáp án đúng; giữ chính sách điểm bằng nhau trên thang 10 hiện có, không tuyên bố mô phỏng đầy đủ mọi dạng đề THPT.
- Ra mắt bằng nội dung tự biên soạn có người duyệt; ưu tiên nghiên cứu đề chính thức từ Bộ GDĐT/Cục Quản lý chất lượng khi mở rộng. Chỉ đưa vào pipeline/xuất bản khi quyền sử dụng và cặp đề–đáp án đã được xác minh, không coi lựa chọn nguồn là phê duyệt quyền.
- Chưa đưa đúng–sai, trả lời ngắn, OCR hoặc luyện tập theo phần vào MVP; mở rộng sau khi có nhu cầu và contract phù hợp.

## 3. Tài khoản, dữ liệu và vận hành

- Google OIDC là cách đăng ký/đăng nhập duy nhất của MVP; không thêm mật khẩu. Phiên tài khoản TestTap hết hạn tuyệt đối sau 7 ngày, thu hồi khi logout.
- Khách chỉ chọn đề, làm bài và xem kết quả thử; Lịch sử/Tiến bộ/chức năng tài khoản yêu cầu đăng nhập, rồi quay lại chức năng đã chọn. Không tự nhập lịch sử cục bộ hoặc ghép lượt khách cũ.
- Cho tiếp tục lượt trong hạn khi còn cookie/quyền; deadline và phiên bản đề không đổi khi reload/đăng nhập. Cookie mất không cam kết khôi phục lượt khách.
- Chốt chính sách đích: giữ lượt khách 7 ngày sau khi kết thúc; chưa có tác vụ xóa theo TTL, không thực thi xóa dữ liệu trong thay đổi tài liệu này. Lịch sử tài khoản giữ phục vụ học tập, chưa thêm tác vụ tự xóa.
- Phát triển/nghiệm thu trước trên máy local với MySQL80, API và worker riêng; không bổ sung dịch vụ trả phí, hàng đợi hoặc object storage khi chưa cần. Production chưa được phép triển khai; lựa chọn hạ tầng cụ thể chỉ thực hiện khi có phạm vi/ngân sách được duyệt.

## Trạng thái và việc còn thiếu

- [x] #1–#5 đã merge: nền tảng, frontend khách, backend/MySQL, worker PDF text và uv.
- [x] #8 đã merge: quy tắc PR mở/non-draft, checklist và DOCX bàn giao sau mỗi lượt cập nhật.
- [x] #6/#7 có mã BE/FE auth đã nối với nhau; CI nguồn xanh và test MySQL80 đã qua.
- [x] Backend #6 và frontend #7 đã tích hợp vào develop qua #12 tại f5ba6fd. #7 từng merge vào nhánh backend; không ghi nhận bước chuyển base đã không diễn ra.
- [ ] Cấp Google OAuth client và xác minh Google thật/UI tài khoản sau đăng nhập.
- [ ] Triển khai/kiểm tra tác vụ TTL lượt khách theo chính sách 7 ngày; chưa xóa dữ liệu.
- [ ] Duyệt quyền/nội dung bộ đề xuất bản đầu tiên; hoàn thiện rate limit, backup, log và giám sát worker trước vận hành.
- [x] #5 có screenshot CI thật đúng 84fe7e9 trong docs/engineering/evidence/pr-task-audit/pr5-ci-84fe7e9.png.

Chi tiết tiến độ và revision nguồn nằm trong [DOCX bàn giao](docs/design/TestTap-Thiet-ke-he-thong.docx). Thao tác Git theo RULES.md; không tự merge/deploy.
