# Nguồn đề THPT và nội dung Tiếng Anh cho TestTap

Ngày kiểm tra công khai: 14/12/2026. Đây là danh sách ứng viên, không phải danh sách đề đã được duyệt xuất bản. Chưa crawl hàng loạt, chưa xin phép thay chủ dự án, chưa gửi tài liệu cho dịch vụ AI.

## Nguồn THPT ưu tiên trong worker

Đã thay domain minh họa trong `worker/source.example.json` bằng [trang công bố đáp án 2025 của Cục Quản lý chất lượng — Bộ GDĐT](https://vqa.moet.gov.vn/vi/news/tin-tuc-su-kien/cong-bo-dap-an-cac-mon-thi-cua-ky-thi-tot-nghiep-thpt-2025-208.html). Trang dẫn thư mục Drive theo chương trình 2006 và 2018; không coi thư mục là URL PDF. Crawler hiện không có adapter Drive và không tự theo redirect.

Các cấu hình discovery bổ sung trong `worker/sources/`:

- [Báo Chính phủ: đáp án tốt nghiệp THPT 2025](https://baochinhphu.vn/dap-an-tat-ca-mon-thi-tot-nghiep-thpt-2025-102250706155659245.htm): nguồn báo chí chính thức, đối chiếu thông tin Bộ công bố.
- [Tài liệu khảo sát Hà Nội trên THPT Nguyễn Quốc Trinh](https://thptnguyenquoctrinh.hanoi.edu.vn/thi-va-tuyen-sinh/de-thi-va-dap-an-ky-thi-khao-sat-chat-luong-khoi-11-12-nam-hoc-2024-2025-cua-so/ct/21706/24134): trang ghi nguồn Sở GDĐT Hà Nội, có tệp PDF/XLSX đáp án nhiều môn; chưa xác minh cặp PDF đề–đáp án.
- [Mục chuyên môn THPT Sóc Sơn](https://thptsocson.hanoi.edu.vn/hoat-dong-chuyen-mon/cmb/980/1): website trường, có thông báo khảo sát/đáp án khối 12; danh mục lẫn khối khác và dữ liệu học sinh, cần chọn bài phù hợp trước khi tải.
- [TOANMATH: đề thi thử Toán Long An 2025](https://toanmath.com/2025/05/de-thi-thu-tot-nghiep-thpt-nam-2025-mon-toan-so-gddt-long-an.html): nguồn tổng hợp phụ, không gắn nhãn cơ quan giáo dục chính thức. Trang bài viết có liên kết PDF; danh mục trả trang xác minh truy cập, không vượt chống bot. Đề Toán định dạng mới ngoài phạm vi parser A–D hiện tại.

Ưu tiên nguồn đơn vị phát hành và tài liệu có đáp án chính thức. Các liên kết đã được đọc bằng công cụ web, không phải bằng chứng crawler tải thành công hay quyền xuất bản đã được duyệt. Chưa có số liệu lưu lượng độc lập để khẳng định thứ hạng mức độ phổ biến. Không thêm CDN vào allowlist chỉ vì xuất hiện trong trang. Tất cả cấu hình mặc định tắt tải, chờ ghi bằng chứng quyền theo từng phạm vi; không tạo cặp đề–đáp án hoặc mã đề giả.

Các nguồn ngôn ngữ bên dưới là khảo sát học liệu bổ sung trước đó, không phải nguồn chính cho đề THPT trong worker.

## Kết quả và ưu tiên

| Nguồn | Nội dung tìm được | Tái sử dụng và điều kiện cần kiểm tra | Hướng xử lý |
| --- | --- | --- | --- |
| VOA Learning English | Quiz grammar có câu hỏi, lựa chọn, đáp án và giải thích trong text; không phải đề THPT | Trang Request Our Content cho phép tái bản học liệu Learning English phục vụ giáo dục và thương mại, có credit; loại nội dung AP/Reuters/AFP. Trang cũng có hướng dẫn yêu cầu dùng một lần; cần làm rõ nếu phạm vi triển khai cụ thể chưa rõ | Ưu tiên pilot text gốc VOA; rà từng bài và không lấy ảnh/media bên thứ ba; chưa tự đánh dấu mọi nội dung trên domain là được phép |
| Tatoeba | Câu tiếng Anh và bản dịch; không phải đề, chưa có distractor hoặc lời giải | Text mặc định CC BY 2.0 FR, một phần có CC0; giữ ID, tác giả và license từng câu. Audio có điều kiện riêng | Nguyên liệu tự biên soạn mini-test; ưu tiên export thay vì quét website, chỉ text đã kiểm tra |
| Đề tham khảo Bộ GDĐT trên Báo Chính phủ | Đề Tiếng Anh và bảng đáp án; chưa thấy lời giải chi tiết tại trang kiểm tra. Nội dung hiển thị dưới dạng ảnh, không phải PDF text tại URL này | Footer cho biết ghi nguồn khi phát hành lại thông tin. Chưa làm rõ phạm vi này đối với việc chuyển toàn bộ đề, đoạn đọc bên thứ ba và đáp án thành ngân hàng câu hỏi | Nguồn đối chiếu cấu trúc/đáp án; ghi permission_pending cho mục đích số hóa và xuất bản đến khi có căn cứ đủ rõ, không coi là bị cấm mặc định |
| Wikibooks English Grammar | Bài học, bài kiểm tra nền tảng và một phần đáp án; không phải đề THPT | Phần lớn text CC BY-SA 4.0/GFDL; kiểm tra license từng trang và nghĩa vụ attribution/chia sẻ chuyển thể. Media kiểm tra riêng | Nguồn phụ, ưu tiên thấp hơn; không nhập nguyên ngân hàng vì chưa có lời giải và độ phù hợp chuyên môn |
| British Council LearnEnglish | Bài tập ngữ pháp, tương tác và giải thích | Điều khoản mục 10 yêu cầu chấp thuận trước bằng văn bản cho đăng lại website khác, sửa nội dung hoặc dùng ngoài phạm vi cho phép | Chỉ dẫn link/tham khảo hoặc xin phép; không nhập chỉ vì trang ghi free resources |

## Liên kết bằng chứng

### VOA

- Bài cụ thể: [Test Yourself with This Everyday Grammar Quiz](https://learningenglish.voanews.com/a/test-yourself-with-this-everyday-grammar-quiz/5427968.html). Có 8 câu và giải thích trong bài; Alice Bryant là tác giả, George Grow biên tập.
- Điều khoản: [Request Our Content](https://learningenglish.voanews.com/p/6861.html).
- Giới hạn: phù hợp thử luồng grammar ngắn, không tự gắn nhãn đề THPT hoặc suy ra đủ 10 bài được duyệt từ một bài tìm được.

### Tatoeba

- [Downloads](https://tatoeba.org/en/downloads), [Terms of use, mục 6.2](https://tatoeba.org/en/terms_of_use).
- Phải kiểm tra chất lượng ngôn ngữ, ngữ cảnh và license từng câu; không coi câu cộng đồng là đáp án chuyên môn đã kiểm duyệt.

### Nguồn chuẩn THPT

- [Đề và đáp án Tiếng Anh tham khảo từ 2025](https://xaydungchinhsach.chinhphu.vn/de-tham-khao-thi-tot-nghiep-thpt-mon-tieng-anh-tu-nam-2025-119241018160057549.htm).
- [Cục Quản lý chất lượng công bố cấu trúc định dạng](https://vqa.moet.gov.vn/vi/news/thong-bao/cau-truc-dinh-dang-de-thi-tot-nghiep-thpt-tu-nam-2025-74.html).
- Bộ định dạng có tối đa ba dạng thức, không có nghĩa mọi môn dùng đủ ba dạng; kiểm tra riêng môn/năm. Schema hỗ trợ mở rộng không đồng nghĩa đề Tiếng Anh cần true/false và short answer.

### Wikibooks

- [Basic Parts of Speech Test](https://en.wikibooks.org/wiki/English_Grammar/Basic_Parts_of_Speech/Basic_Parts_of_Speech_Test), [Appendix A](https://en.wikibooks.org/wiki/English_Grammar/Appendix_A).
- [Copyrights](https://en.wikibooks.org/wiki/Copyright).

### British Council

- [Defining relative clauses](https://learnenglish.britishcouncil.org/free-resources/grammar/b1-b2/relative-clauses-defining-relative-clauses).
- [Terms of use](https://www.britishcouncil.org/terms).

## Kế hoạch nội dung đề xuất

1. Dùng fixture tự tạo để phát triển contract, không phụ thuộc nguồn ngoài.
2. Chọn một bài VOA text gốc để thử chuyển cấu trúc; rà quyền theo phạm vi trước khi nhập. Nguồn HTML đi thẳng vào text staging, không cần chuyển giả sang PDF chỉ để đi qua parser.
3. Thử 2–3 mini-test tự biên soạn, lời giải tiếng Việt được người phụ trách chuyên môn duyệt. Với đề THPT nguyên bản, tìm đối tác giáo viên/trường có quyền đối với cả đoạn đọc và câu hỏi, hoặc làm rõ phạm vi dùng đề công bố chính thức.
4. Chỉ mở rộng tới 10 bài sau khi đo được thời gian chuẩn hóa, sửa đáp án và duyệt lời giải. Mục tiêu sản phẩm 10–15 phút là thời lượng cần thử nghiệm, chưa được gán cứng cho mọi nội dung nguồn.

## Hồ sơ tối thiểu cho từng tài liệu/câu được nhập

Ghi source URL, tác giả/chủ sở hữu, ngày kiểm tra, loại nội dung (đề chính thức/mini-test/nguyên liệu), license và link điều khoản, attribution hiển thị, bằng chứng cho phép, phạm vi thương mại/chuyển thể/phân phối và xử lý bằng AI ngoài hệ thống nếu liên quan. Kiểm tra riêng đoạn đọc, hình và media bên thứ ba. Không dùng trạng thái cho cả domain thay cho quyền từng item.

Các nguồn mở ngôn ngữ giúp có dữ liệu để thử trải nghiệm; không thay thế ngân hàng đề THPT sát chương trình. Chưa có bộ 10 đề THPT đã được xác minh quyền và duyệt lời giải ở thời điểm này.
