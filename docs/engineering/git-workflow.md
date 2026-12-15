# Áp dụng Git Flow cho TestTap

[git-flow.md](../../git-flow.md) ở root là bản nguyên gốc do chủ dự án cung cấp, được giữ nguyên để review. Các lệnh commit/push, tạo release hoặc gán reviewer trong tài liệu không tự cấp phép thực hiện các thao tác đó. Ngày 14/12/2026 chủ dự án đã cho phép first commit và tạo develop: commit khởi đầu trên main là ngoại lệ bootstrap cho repo trống, không thay đổi quy tắc PR cho các thay đổi tiếp theo.

## Quy ước cho dự án web

- Nhánh mặc định là `main`; first commit `80a8fcc` và nhánh `develop` đã có. PR #1 từ `feature/desktop-frontend` về `develop` chứa CI/quy tắc/yêu cầu hệ thống; PR #2 chứa FE và tạm dựa trên nhánh PR #1. Cấu hình bảo vệ chuẩn bị bao phủ cả `main` và `master`; trạng thái enforcement remote vẫn cần xác minh.
- `main` (hoặc `master` nếu sau này chủ dự án chọn tên đó) là nhánh phát hành. `develop` là nhánh tích hợp.
- `feature/*` và `bugfix/*` tách từ `develop`, mở PR về `develop` khi hoàn thành. Không cần tạo nhánh release cho từng feature.
- `release/*` tách từ `develop` khi chốt bản phát hành, sau đó hợp nhất vào nhánh phát hành và đưa thay đổi trở lại `develop`.
- Hotfix production tách từ nhánh phát hành hoặc tag production tương ứng; sau sửa phải đưa bản sửa về nhánh phát hành và `develop`. Không dùng nhánh release chưa phát hành làm nguồn production mặc định.
- Ví dụ TestFlight/App Store trong bản gốc không áp dụng cho website. Đề xuất tag web `v0.1.0`; môi trường staging/production ghi trong hệ thống triển khai, chưa tự tạo tag.
- Khuyến nghị tên `feature/123-exam-list`, `bugfix/145-submit-once`, tránh `#` để dễ dùng trong shell và URL.

## Bằng chứng trong Pull Request

Tạo và giữ PR mở, sẵn sàng review (`draft: false`), theo chỉ dẫn ngày 15/12/2026. Không tự đổi draft do thiếu bằng chứng hoặc check đang chờ; dùng checkbox chưa tick để báo. Chỉ dùng draft/đóng PR khi chủ dự án yêu cầu rõ. Không mở lại PR đã merge/đóng, không tự merge hoặc deploy từ yêu cầu cập nhật PR.

Mỗi lượt tạo/cập nhật PR phải cập nhật DOCX bàn giao và checklist phần đã làm/còn thiếu; áp dụng hồi tố theo [quy trình bàn giao](pr-handoff.md). Giữ các kết quả lịch sử đúng revision, phân biệt phần đã vào develop với mã còn ở PR.

Mọi PR áp dụng hai skill `testtap-ci` và `testtap-pr-labels`: đọc diff, chọn kiểm tra, theo dõi CI trên HEAD mới nhất, gán nhãn phù hợp và đọc lại nhãn remote. Workflow `CI` có Repository scope, hai job độc lập Frontend build and typecheck / Demo API tests, và CI summary luôn chạy. Khi chưa có package frontend (PR #1), hai job ứng dụng được skipped rõ ràng; summary chỉ thành công nếu scope pass và trạng thái skip hợp lệ. Khi có FE (PR #2), cả build và test phải pass. Chưa có test backend/MySQL. Gán nhãn do agent thực hiện khi tạo/cập nhật PR, chưa có auto-labeler cho PR tạo ngoài luồng agent. Bộ nhãn bắt buộc có type, risk, area và priority theo docs/engineering/pr-labels.md; danh mục tại .github/pr-labels.json. Mỗi PR có một type/risk/priority và ít nhất một area.

Mỗi PR phải có mục “Ảnh minh chứng”, ảnh được đính kèm hoặc liên kết tới artifact người review truy cập được. Ghi ngắn gọn thao tác/trạng thái, viewport (với UI), revision và kiểm tra tương ứng. PR UI có screenshot từ ứng dụng chạy thật ở kích thước mục tiêu; bug giao diện có ảnh trước/sau khi khả thi. PR không có UI dùng ảnh kết quả test/build hoặc đầu ra liên quan, che dữ liệu nhạy cảm. Chưa có ảnh phải nêu rõ lý do và trạng thái thiếu bằng chứng; không coi PR đã đủ kiểm chứng. Chỉ cung cấp file ảnh local không tự làm ảnh hiển thị trên GitHub; xác minh attachment/link trong PR sau khi tạo.

## Dọn nhánh sau merge

Sau khi xác minh PR có trạng thái merged, xóa nhánh nguồn remote riêng của PR và đọc lại remote để xác minh. Không xóa nhánh mặc định, `main`, `master`, `develop` hoặc nhánh còn dùng chung. Không xóa nhánh chỉ vì PR đóng mà chưa merge.

Trước khi xóa, kiểm tra PR đang lấy nhánh đó làm base và chuyển sang nhánh đích thích hợp sau khi tích hợp đầy đủ. Với hai PR hiện tại: merge #1, chuyển base #2 về `develop`, rồi xóa nhánh nguồn #1. Release/hotfix cần hoàn tất merge về các nhánh theo Git Flow trước khi dọn.

Nhánh local chỉ dọn khi không còn thay đổi/commit cần giữ, không được worktree sử dụng và đã chuyển khỏi nhánh đó. Không dùng force-delete; nếu squash merge khiến Git không xác nhận đã merge, báo rõ và giữ nhánh local để xử lý riêng. Có thể prune remote-tracking ref sau khi xác minh remote đã xóa.

Đây là quy tắc thao tác sau merge; chưa bật cài đặt GitHub “Automatically delete head branches”. Không tự merge PR hoặc đổi bảo vệ nhánh để thực hiện việc dọn.

## Cấu hình bảo vệ nhánh phát hành

Payload ruleset ở [infra/github/release-branch-ruleset.json](../../infra/github/release-branch-ruleset.json) áp dụng cho `refs/heads/main` và `refs/heads/master`:

- Bắt buộc PR và ít nhất một approval; approval cũ bị hủy khi có commit mới.
- Hội thoại cần được xử lý trước merge.
- Chặn xóa nhánh và force-push, không khai báo bypass mặc định.
- Workflow CI đã được bổ sung, check tổng kết tên `CI summary`. Chưa cấu hình required check trong payload/remote; chỉ thêm sau khi xác minh kết quả chạy thực tế và được giao thay đổi bảo vệ nhánh.

Payload local là cấu hình chuẩn bị, không phải bằng chứng GitHub đã thực thi. Trạng thái áp dụng thực tế ghi trong [branch-protection-status.md](branch-protection-status.md).

Yêu cầu một approval nghĩa là cần reviewer khác tác giả PR. Bot review trong file gốc chưa được cấu hình; không coi bot review là đã hoạt động. Chưa tự cài bot hoặc thay đổi tài khoản cộng tác viên.
