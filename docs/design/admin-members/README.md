# Thiết kế quản trị thành viên và kết quả — TestTap

Bản thiết kế tương tác để duyệt, theo lựa chọn của chủ dự án ngày 26/12/2026. Mở trực tiếp [prototype.html](prototype.html) bằng trình duyệt; giữ ba file HTML/CSS/JS cùng thư mục. Không cần cài thêm dependency hoặc đăng nhập.

Đây là prototype độc lập trong `docs/design`, không phải route frontend hoặc tính năng đã tích hợp. Không gọi API, không lưu database/localStorage, không thay đổi quyền admin hoặc dữ liệu thật. Toàn bộ tên và email `example.com` là dữ liệu tổng hợp. Tải lại trang sẽ khôi phục dữ liệu và xóa nhật ký mẫu. Không nằm trong đầu vào build Vite của frontend.

## Các màn và luồng duyệt

| Màn | Nội dung và thao tác |
| --- | --- |
| Thành viên | 24 tài khoản; tìm tên/email/mã; lọc hoạt động/đã khóa; sắp xếp; 8 dòng/trang; xuất CSV mẫu theo bộ lọc |
| Hồ sơ thành viên | Trạng thái, số bài kết thúc, điểm trung bình/cao nhất, biểu đồ điểm có nhãn, lịch sử liên kết tới bài làm |
| Kết quả bài làm | 66 lượt của thành viên; 60 lượt kết thúc và 6 đang làm; tìm theo thành viên/đề/mã; lọc trạng thái và phân trang |
| Chi tiết bài làm | Điểm, thời gian, số câu đúng/sai/bỏ trống, mã lượt/mã người dùng/phiên bản đề; ba câu tổng hợp minh họa đối chiếu lựa chọn và lời giải |
| Khóa / mở khóa | Hộp xác nhận, lý do tối thiểu 10 ký tự sau trim; thay đổi trạng thái trong tab và sinh nhật ký mẫu |
| Nhật ký quản trị | Người thực hiện, hành động, thành viên, thời gian UTC+7, lý do; trạng thái rỗng trước thao tác đầu tiên |

Các câu đối chiếu là ba ví dụ trình bày UI, được ghi rõ không phải nội dung bộ 40 câu. Bài chưa kết thúc không hiển thị điểm, câu đối chiếu hoặc lời giải. Prototype không có chức năng sửa điểm/xóa bài hoặc tự cấp quyền admin.

Luồng duyệt: **Thành viên → Xem hồ sơ → Xem bài → Hồ sơ**; **Hồ sơ → Khóa tài khoản → Nhập lý do → Xác nhận → Nhật ký quản trị**. Có thể dùng Escape đóng dialog. Phần “Kiểm tra trạng thái giao diện” dưới danh sách cho phép xem tải/rỗng/lỗi/thiếu quyền/hết phiên; nút khôi phục chỉ mô phỏng, chưa đăng nhập thật.

## Quyết định giao diện

Giữ bộ màu TestTap: brand `#0b6b50`, canvas `#f6f8f6`, chữ `#202923`, muted `#66706b`, đường viền `#e2e7e3`, đỏ `#a33030`; không tải thêm font, thư viện hay tài nguyên ngoài. Sidebar riêng giúp phân biệt công việc quản trị với trải nghiệm làm bài. Bảng ưu tiên desktop 1440/1280 px; mobile 390 px dùng card và phân trang gọn. Dialog giữ người dùng trong ngữ cảnh danh sách.

KPI phản ánh toàn bộ dữ liệu mẫu; số kết quả ngay dưới bộ lọc phản ánh tập đang lọc. Điểm trung bình chỉ tính lượt kết thúc, gồm bài hết giờ; bài đang làm không tính bằng 0. Người chưa có bài hiển thị `—`. Điểm bài mẫu được tính đúng theo số câu đúng / 40 × 10; hồ sơ và danh sách lấy cùng bản ghi mẫu. Đây là giả định thiết kế, contract chính thức cần thống nhất trước tích hợp.

## Đề xuất bổ sung theo thứ tự ưu tiên

| Ưu tiên | Tính năng | Lợi ích / phạm vi |
| --- | --- | --- |
| Đợt đầu | Nhật ký quản trị bắt buộc | Đối chiếu ai khóa/mở khóa, khi nào, vì sao; prototype có luồng mẫu. Backend cần nhật ký bền vững, không cho sửa bằng UI |
| Đợt đầu | Xuất báo cáo theo bộ lọc | Hỗ trợ tổng hợp học tập; prototype có CSV mẫu. Bản thật kiểm tra quyền riêng, ghi nhật ký xuất và giới hạn trường dữ liệu |
| Đợt đầu | Lọc theo khoảng ngày, đề và khoảng điểm | Tìm nhanh lượt cần hỗ trợ; chưa dựng các control này trong bản hiện tại. Cần thống nhất UTC+7, định nghĩa thời điểm bắt đầu/nộp và loại trừ bài đang làm khỏi lọc điểm |
| Đợt sau | Phân quyền xem báo cáo / quản lý tài khoản / nhập đề | Hạn chế mỗi người chỉ làm tác vụ được giao. Hiện hệ thống dùng allowlist Google cho admin, chưa có mô hình quyền chi tiết; không biến dropdown thành cơ chế cấp quyền |
| Đợt sau | Thống kê chất lượng đề | Tỷ lệ đúng từng câu, tỷ lệ bỏ trống, thời gian trung vị để tìm câu cần xem lại; cần ngưỡng số lượt tối thiểu và đối chiếu thủ công, không kết luận gian lận tự động |
| Đợt sau | Nhóm/lớp học và báo cáo theo nhóm | Hữu ích nếu TestTap phục vụ giáo viên; chỉ làm sau khi chốt mô hình nhóm, quyền người phụ trách và chính sách chia sẻ dữ liệu |
| Khi có nhu cầu hỗ trợ | Hàng đợi yêu cầu hỗ trợ | Liên kết yêu cầu với mã lượt làm; ghi nhận quá trình xử lý, không cần sửa trực tiếp điểm hoặc đăng nhập thay thành viên |

Chưa đề xuất xóa hàng loạt, sửa điểm thủ công, đọc mật khẩu, mạo danh tài khoản hoặc gửi nhắc học tự động. Chức năng khách tiếp tục được làm bài mà không cần đăng nhập; lượt khách không bị tự ghép vào hồ sơ thành viên.

## Điều kiện tích hợp sau khi duyệt

- API admin kiểm tra quyền từng request và từng lượt làm; tài khoản thông thường chỉ xem dữ liệu của mình như hiện tại. Không dùng việc ẩn nút làm kiểm soát quyền.
- Thiết kế endpoint danh sách/phân trang/tìm kiếm, tổng hợp số liệu, kết quả chỉ đọc, trạng thái tài khoản và nhật ký; cần review contract web/API/worker trước khi triển khai.
- Mô hình hiện tại chưa có trạng thái khóa tài khoản hoặc API quản lý người dùng được xác minh cho chức năng này. Cần migration và chính sách: khóa chặn đăng nhập, xử lý phiên đang mở, bài đang làm và mở khóa. Không tự thay allowlist admin qua màn này.
- Kết quả thật lấy từ bản chấm server và đúng phiên bản đề bất biến; không chấm lại trên frontend. Không truyền đáp án trước khi kết thúc.
- Quy định xuất dữ liệu, quyền xem email, lưu nhật ký và thời hạn lưu cần thống nhất. Các báo cáo xuất phải chống CSV formula injection ở dữ liệu nhập thật và không xuất secret/cookie/token.

## Kiểm chứng và bằng chứng

Đã dùng agent-browser 0.45.0 với phiên riêng, mở trực tiếp file local. Loopback HTTP trong phiên công cụ không phản hồi; không dùng nó làm bằng chứng kết nối API. Không có thay đổi production, commit hoặc PR trong lượt thiết kế.

Kết quả kiểm tra local: cú pháp JavaScript; tìm tên tiếng Việt và tìm không thấy; lọc trạng thái trả về trang 1; phân trang; bảng desktop và card mobile; KPI ẩn đúng khi vào nhật ký; đủ năm trạng thái tải/rỗng/lỗi/thiếu quyền/hết phiên; không tràn ngang trang ở 1440 và 390 px; hồ sơ mobile mở vừa chiều ngang; không thể gửi xác nhận khi thiếu lý do; thao tác khóa mẫu và nhật ký; bài đang làm không hiển thị kết quả; Escape đóng dialog. Không có lỗi JavaScript ứng dụng trong `agent-browser errors`. Chưa kiểm toán accessibility đầy đủ, chưa nghiệm thu auth/API/DB hoặc tải báo cáo thật.

Ảnh dưới đây được chụp từ prototype đang chạy, không phải ảnh sản phẩm đã tích hợp. Viewport desktop 1440×1100 và mobile 390×1000; nội dung dài có thể cần cuộn. Nguồn ảnh là các file prototype cùng thư mục tại lượt thiết kế này, chưa commit.

- [Thành viên desktop](members-desktop.png), [thành viên mobile](members-mobile.png).
- [Hồ sơ desktop](profile-desktop.png), [kết quả desktop](results-desktop.png), [kết quả mobile](results-mobile.png).
- [Chi tiết kết quả desktop](result-detail-desktop.png), [chi tiết mobile](result-detail-mobile.png), [nhật ký sau thao tác mẫu](activity-desktop.png).

Bổ sung kiểm tra bản cuối: desktop 1280 px không tràn ngang; khối đối chiếu ba câu hiển thị trên mobile; nội dung CSV sinh đúng thành viên đang lọc (kiểm tra Blob, chưa tải/mở file bằng Excel). Đã kiểm tra trực quan các ảnh bàn giao. Revision nền workspace `cdcffb3`; các file thiết kế mới chưa commit và tách khỏi những thay đổi có sẵn của workspace.

Chưa đưa vào Figma, tạo PR, publish PR Artifact hoặc cập nhật DOCX cho PR. Những bước bàn giao PR sẽ áp dụng quy trình riêng khi được giao tích hợp/tạo PR.
