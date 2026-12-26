# Đề gần đây, bài đang làm và đề phổ biến

Trạng thái thiết kế ban đầu ngày 25/12/2026: prototype độc lập. Cập nhật 26/12/2026: đã triển khai frontend và .fig v3 trên nhánh feature; backend/API mới, database và triển khai còn ngoài phạm vi. Xem docs/engineering/exam-discovery.md để biết trạng thái mới nhất. Xem `prototype.html` bằng trình duyệt; mọi tên đề, lượt làm và thời gian đều là dữ liệu tổng hợp.

## Bố cục và phạm vi

Mở rộng Thư viện đề theo bố cục mới: tiêu đề khám phá và thông báo làm bài không cần tài khoản → khối hai cột (đề phổ biến ở cột chính, góc học tập ở cột phụ) → danh sách tất cả đề kèm tìm kiếm. Đề phổ biến luôn hiện cho khách và tài khoản, không đặt dưới lời mời đăng nhập hoặc kiểm tra phiên. Bản mẫu mặc định mở chế độ khách. Không thêm mục điều hướng chính. Cột phụ của tài khoản chứa Đang làm dở rồi Đã xem gần đây; khách thấy lời mời đăng nhập gọn tại đúng cột này.

- Đang làm dở: tối đa 2 thẻ xem trước; “Xem tất cả” mở danh sách cá nhân có phân trang. Hiện tên đề, môn, số câu đã trả lời/tổng câu, thanh tiến độ, hạn nộp theo giờ Việt Nam và nút “Tiếp tục làm”. Sắp xếp hạn nộp gần nhất, cùng hạn dùng ID để ổn định. Tiếp tục dùng đúng attempt và phiên bản cũ, không tạo lượt mới. Đồng hồ vẫn chạy khi rời trang. API kiểm tra lại hạn và trạng thái; bài hết hạn/đã nộp chuyển sang kết quả theo quyền, không hiển thị như bài tiếp tục được.
- Đã xem gần đây: tối đa 3 thẻ, thứ tự lần xem cuối giảm dần, mỗi đề một thẻ. “Xem lại đề” mở chi tiết, không tự bắt đầu thi. Chỉ ghi khi trang chi tiết đề xuất bản tải thành công cho tài khoản; không ghi từ hover, prefetch hoặc render lặp. Giới hạn đề xuất 20 đề gần nhất/tài khoản, không tạo lịch sử cục bộ cho khách. Đây là dữ liệu cá nhân, không dùng làm số lượt thi.
- Được làm nhiều nhất: top 5 đề với hạng, tên, môn, số câu/thời lượng và số lượt. Ba tab **Theo ngày / Theo tuần / Tổng số lần làm** chỉ điều khiển mục này. Nhấp tên hoặc “Xem đề” mở chi tiết; khách vẫn có thể bắt đầu bài từ đó.

Desktop 1440/1280: cột chính linh hoạt cho top 5 phổ biến và cột phụ 340 px cho cá nhân; bài dở và gần đây dạng thẻ dọc gọn. Danh sách tất cả đề 3 cột phía dưới. Mobile 390: đề phổ biến trước, góc học tập sau, rồi tất cả đề; tab không cuộn ngang, nút cao tối thiểu 44 px. Dùng màu xanh #0b6b50, token, font hệ thống và bo góc 8 px theo UI hiện có. Hạng là chữ số; tiến độ có số câu, không chỉ dựa vào màu.

## Quy tắc thống kê đề xuất

“Lượt làm” = attempt được server tạo thành công, gồm khách và tài khoản; mỗi attempt tính đúng một lần, không tăng khi tải lại, lưu đáp án hoặc nộp lại. Chọn số lượt bắt đầu để khớp ý “đang được làm nhiều nhất”; không phải số người duy nhất hay số bài đã hoàn thành. Nếu muốn đếm bài đã nộp, cần đổi cả nhãn và công thức trước triển khai.

Hôm nay: từ 00:00 hôm nay đến thời điểm thống kê. Tuần này: thứ Hai 00:00 đến thời điểm thống kê. Múi giờ Asia/Ho_Chi_Minh; lưu UTC, truy vấn khoảng nửa mở [đầu kỳ, đầu kỳ tiếp theo). Tổng: toàn bộ dữ liệu còn được lưu, không hứa số liệu trọn đời nếu chưa có bộ đếm bền vững trước khi retention xóa lượt khách. Nhóm theo exam ID qua các phiên bản, chỉ hiện đề hiện đang xuất bản. Xếp count giảm dần, hòa dùng exam ID tăng dần. Không hiện đề 0 lượt; không hiển thị danh tính người làm. Hiển thị khoảng kỳ và thời điểm cập nhật. Cache công khai tối đa 5 phút; dữ liệu cá nhân không dùng cache chung.

## Contract dự kiến, cần chốt khi triển khai

| API đề xuất | Dữ liệu cần trả |
| --- | --- |
| POST /api/me/recent-exams/{exam_id} | Upsert last_viewed_at theo server cho đúng user; xác minh đề xuất bản |
| GET /api/me/recent-exams?cursor=… | exam summary, last_viewed_at, next_cursor |
| GET /api/me/attempts?status=in_progress&cursor=… | attempt_id, exam/version summary, answered_count, question_count, ends_at, server_now, next_cursor |
| GET /api/exams/popular?period=day\|week\|all | items: exam summary + attempt_count; period_start/end, timezone, generated_at |

Đây là contract mới đề xuất, phải đối chiếu route hiện hành trước khi thêm. Attempt đã có answers, endsAt, serverNow, submitted ở frontend; hiện Library chỉ có danh sách/lọc/chi tiết/bắt đầu. Chưa có UI các mục này. Tái sử dụng service quyền sở hữu và xử lý hết hạn hiện hành. Không gửi đáp án đúng/lời giải trong summary hay dữ liệu bài chưa nộp.

MySQL: thêm recent_exam_views với unique(user_id, exam_id) và index(user_id, last_viewed_at, exam_id). Đánh giá index attempt theo user/status/ends_at và started_at/exam_id bằng EXPLAIN trên dữ liệu QA. Nếu retention bật, dùng bộ đếm ngày bền vững với cập nhật giao dịch/idempotent hoặc nêu rõ phạm vi dữ liệu còn giữ; không tự thêm worker/DB production cho tính năng này.

## Trạng thái và tương tác

- Tải: skeleton riêng mỗi mục; lỗi một mục không chặn cả thư viện. Lỗi có “Thử lại”, giữ nguyên tab đang chọn.
- Rỗng: “Chưa có bài đang làm”, “Các đề bạn xem sẽ xuất hiện ở đây”, “Chưa có lượt làm trong kỳ này”; không bịa số và không coi lỗi API là dữ liệu 0.
- Phiên hết hạn: xóa dữ liệu cá nhân khỏi màn hình, mời đăng nhập rồi quay lại; không chuyển lượt khách sang tài khoản tự động.
- Đề ngừng xuất bản: bỏ khỏi danh sách khám phá; lượt cũ tiếp tục theo chính sách phiên bản/quyền hiện hành, cần nghiệm thu trường hợp này.
- Tab dùng bàn phím trái/phải, Home/End, aria-selected và tabpanel. Focus rõ, thông báo tải/lỗi qua live region, bố cục không tràn với tiêu đề dài và zoom 200%.

## Thứ tự thực hiện và nghiệm thu

1. Chốt cách đếm lượt và kỳ lịch ở trên; duyệt bố cục prototype. Không đổi yêu cầu khách phải đăng nhập.
2. Mở rộng contract + migration MySQL + quyền; kiểm tra chống truy cập chéo tài khoản, timestamp server và upsert không trùng.
3. Truy vấn bài dở/gần đây/phổ biến; test đầu ngày, đầu tuần, đổi năm, hòa hạng, nhiều phiên bản, retention và request nộp/tạo lặp.
4. Tích hợp React bằng component/token hiện hành; abort request cũ khi đổi tab, không để response tab trước ghi đè tab mới; không cache cá nhân giữa hai tài khoản.
5. Chạy typecheck/build, backend integration trên MySQL QA; browser QA 1440/1280/390, bàn phím, tải/rỗng/lỗi/401, tiếp tục bài sát hạn và bài đã nộp ở tab khác. Chụp ảnh revision thật khi tạo PR; áp dụng CI/labels/artifact/DOCX theo quy định dự án.

Prototype hỗ trợ đổi ba kỳ, tài khoản/khách và trạng thái có dữ liệu/rỗng/lỗi/đang tải; nút hành động chỉ thông báo ý định điều hướng, không tạo attempt. Không phải bằng chứng tính năng đã chạy với backend. Chưa tạo PR, chưa cập nhật DOCX bàn giao PR.

## Điều chỉnh UI theo yêu cầu mới

Dùng skill ui-ux-pro-max của dự án. Phần phổ biến công khai có cùng dữ liệu và đầy đủ ba tab cho cả khách/tài khoản; chỉ góc học tập phụ thuộc đăng nhập. Giao diện dùng nền xám xanh nhạt, panel trắng, nhấn xanh ở hạng đầu/tab chọn/nút chính. Giảm chiều cao các mục cá nhân bằng cột phụ, giúp phần khám phá đề xuất hiện sớm hơn. Prototype có tìm kiếm tên đề thực sự trên dữ liệu mẫu; nút xem đề vẫn là mô phỏng điều hướng.

Kiểm tra bản thiết kế điều chỉnh: agent-browser mở mặc định khách; chuyển tab tuần hiển thị hạng đầu 842 lượt mẫu. Đã xem ảnh desktop khách 1440 px, tài khoản 1280 px và mobile khách 390 px. Mobile scrollWidth = innerWidth = 390, không tràn ngang. Phím ArrowRight từ tab tuần chuyển sang tổng và giữ focus tại tab tổng. Chưa kiểm thử backend, đăng nhập thật hoặc accessibility đầy đủ.

## Preview và thu gọn cột cá nhân

Theo yêu cầu duyệt mới: giữ danh sách phổ biến gọn; mỗi thẻ “Tất cả đề” có ảnh minh họa ngang theo Đọc hiểu / Ngữ pháp / Từ vựng. SVG tự tạo trong assets, không tải nguồn bên ngoài, không giả ảnh chụp đề thật và không chứa câu hỏi/đáp án. Ảnh có kích thước và tỷ lệ cố định, alt rỗng vì là minh họa trang trí, tên dạng bài vẫn thể hiện bằng chữ. Khi có thumbnail đề thật đã được duyệt có thể thay thế, cần bảo đảm không chứa đáp án hoặc lời giải.

“Đã xem gần đây” chuyển thành 3 dòng bấm được: biểu tượng dạng bài, tên đề tối đa 2 dòng và thời gian xem; bỏ metadata lặp và nút riêng mỗi thẻ. Toàn dòng hỗ trợ bàn phím, tên truy cập chứa đầy đủ tên đề. Thu gọn khoảng cách bài dở; header mô phỏng tài khoản đúng trạng thái người dùng. Preview hiện chỉ trong prototype độc lập.

Kiểm tra lượt bổ sung preview: desktop 1440 px, mobile 390 px; 5 ảnh tải đầy đủ, mobile không tràn ngang (390/390). Tìm Education trả đúng 1 thẻ. Cột cá nhân desktop cao 819 px so với 733 px khối phổ biến; ảnh screenshot đã cập nhật. Chưa kết nối API hoặc kiểm thử luồng thi thật.

## Đồng bộ thanh điều hướng gốc

Header lấy cấu trúc từ frontend/src/components/UI.tsx và các khai báo style tương ứng trong frontend/src/styles.css: logo sách mở, chấm xanh, ba menu Thư viện đề / Lịch sử / Tiến bộ, vạch xanh menu đang chọn, badge Bản thử nghiệm và nút tài khoản. Giữ breakpoint 1280/1050/760 px, mobile menu ở hàng thứ hai. Không thêm menu admin cho người dùng thông thường. Tùy chọn bản mẫu chuyển xuống cuối trang trong khối có thể mở, không còn nằm sát header. Menu Lịch sử/Tiến bộ trong prototype chỉ mô phỏng điều hướng, chưa nối router/auth thật.

Đã kiểm tra header bản mẫu bằng browser: desktop 1440 px cao 86 px, đủ 3 menu và underline 3 px; mobile 390 px menu hàng thứ hai (order 3), badge ẩn đúng breakpoint, scrollWidth 390 px. Đã cập nhật ảnh khách/tài khoản/mobile. Đây là kiểm tra prototype, chưa tích hợp ứng dụng.

## Chuyển sang triển khai giao diện ngày 26/12/2026

Đã đưa bố cục vào React, giữ Header gốc; contract frontend và giới hạn backend tại docs/engineering/exam-discovery.md. Đã bổ sung .fig v3. Trạng thái prototype độc lập ở đầu tài liệu mô tả giai đoạn thiết kế trước đó; hiện frontend đã có mã, nhưng API mới và import .fig chưa nghiệm thu. Không dùng ảnh prototype làm bằng chứng PR; ảnh React/Vite được publish bằng PR Artifact.
