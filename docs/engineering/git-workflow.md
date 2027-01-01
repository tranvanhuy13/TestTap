# Áp dụng Git Flow cho TestTap

[git-flow.md](../../git-flow.md) ở root là bản nguyên gốc do chủ dự án cung cấp, được giữ nguyên để review. Các lệnh commit/push, tạo release hoặc gán reviewer trong tài liệu không tự cấp phép thực hiện các thao tác đó. Ngày 14/12/2026 chủ dự án đã cho phép first commit và tạo develop: commit khởi đầu trên main là ngoại lệ bootstrap cho repo trống, không thay đổi quy tắc PR cho các thay đổi tiếp theo.

## Quy ước cho dự án web

- Nhánh mặc định remote được xác minh ngày 15/12/2026 là `develop`; `main` vẫn là nhánh phát hành. First commit `80a8fcc` là bootstrap. PR #1/#2 đã merge và nhánh nguồn đã dọn; quan hệ phụ thuộc ban đầu chỉ là lịch sử. Cấu hình bảo vệ chuẩn bị bao phủ cả `main` và `master`; trạng thái enforcement remote vẫn cần xác minh.
- `main` (hoặc `master` nếu sau này chủ dự án chọn tên đó) là nhánh phát hành. `develop` là nhánh tích hợp.
- `feature/*` và `bugfix/*` tách từ `develop`, mở PR về `develop` khi hoàn thành (không dùng `feat/*`, `fix/*`, `docs/*` thay thế). Giữ đúng quy ước giúp đồng nhất giữa Desktop và Remote VM, đồng thời kích hoạt đủ cả hai luồng CI `push` + `pull_request` (20 checks: 9 job CI push + 9 job CI PR + 2 Vercel, thay vì chỉ 11 checks). `.github/workflows/ci.yml` cũng bổ sung lưới an toàn các tiền tố nhánh phổ biến cho `push`. Không cần tạo nhánh release cho từng feature.
- `release/*` tách từ `develop` khi chốt bản phát hành, sau đó hợp nhất vào nhánh phát hành và đưa thay đổi trở lại `develop`.
- Hotfix production tách từ nhánh phát hành hoặc tag production tương ứng; sau sửa phải đưa bản sửa về nhánh phát hành và `develop`. Không dùng nhánh release chưa phát hành làm nguồn production mặc định.
- Ví dụ TestFlight/App Store trong bản gốc không áp dụng cho website. Đề xuất tag web `v0.1.0`; môi trường staging/production ghi trong hệ thống triển khai, chưa tự tạo tag.
- Khuyến nghị tên `feature/123-exam-list`, `bugfix/145-submit-once`, tránh `#` để dễ dùng trong shell và URL.

## Bằng chứng trong Pull Request

Tạo và giữ PR mở, sẵn sàng review (`draft: false`), theo chỉ dẫn ngày 15/12/2026; dùng đầy đủ 7 mục trong `.github/pull_request_template.md`. Không tự đổi draft do thiếu bằng chứng hoặc check đang chờ; dùng checkbox chưa tick để báo. Chỉ dùng draft/đóng PR khi chủ dự án yêu cầu rõ. Không mở lại PR đã merge/đóng, không tự merge hoặc deploy từ yêu cầu cập nhật PR.

Mỗi lượt tạo/cập nhật PR phải cập nhật DOCX bàn giao (dùng `python3 scripts/update_handoff_docx.py` trên cả Desktop và Remote VM) và checklist phần đã làm/còn thiếu; áp dụng hồi tố theo [quy trình bàn giao](pr-handoff.md). Giữ các kết quả lịch sử đúng revision, phân biệt phần đã vào develop với mã còn ở PR.

Mọi PR áp dụng hai skill `testtap-ci` và `testtap-pr-labels`: đọc diff, chọn kiểm tra, theo dõi đủ cả CI `push` + `pull_request` trên HEAD mới nhất, gán nhãn phù hợp và đọc lại nhãn remote. Workflow `CI` hiện gồm 9 job (`Repository scope`, `Frontend build and typecheck`, `Demo API tests`, `Backend checks (SQLite)`, `MySQL integration and acceptance`, `Docker, Caddy and Terraform checks`, `Render DOCX handoff`, `VPS deployment checks (SQLite and no database)`, `CI summary`). Gán nhãn do agent thực hiện khi tạo/cập nhật PR, chưa có auto-labeler cho PR tạo ngoài luồng agent. Bộ nhãn bắt buộc có type, risk, area và priority theo docs/engineering/pr-labels.md; danh mục tại .github/pr-labels.json. Mỗi PR có một type/risk/priority và ít nhất một area.

Mỗi PR phải có mục “Ảnh minh chứng”. Publish báo cáo và ảnh bằng `python3 scripts/publish_pr_artifact.py` (hoạt động trên cả Remote VM lẫn Desktop không cần cài sẵn extension `gh-pr-artifact`) hoặc `gh pr-artifact publish` theo [quy trình PR Artifacts](pr-artifacts.md); mô tả PR chỉ giữ link artifact và tóm tắt kiểm chứng, không nhúng ảnh trực tiếp. Xác minh SHA, attachment và quyền truy cập; nếu thiếu quyền preview hoặc upload lỗi, ghi bị chặn và để checklist chưa tick. Ghi ngắn gọn thao tác/trạng thái, viewport (với UI), revision và kiểm tra tương ứng. PR UI có screenshot từ ứng dụng chạy thật ở kích thước mục tiêu; bug giao diện có ảnh trước/sau khi khả thi. PR không có UI dùng ảnh kết quả test/build hoặc đầu ra liên quan (có thể tạo bằng `uv run --locked python scripts/render_evidence_image.py`), che dữ liệu nhạy cảm. Chưa có ảnh phải nêu rõ lý do và trạng thái thiếu bằng chứng; không coi PR đã đủ kiểm chứng. Chỉ cung cấp file ảnh local không tự làm ảnh hiển thị trên GitHub; xác minh attachment trong artifact và link trong PR sau khi tạo.

## Dọn nhánh sau merge

Sau khi xác minh PR có trạng thái merged, xóa nhánh nguồn remote riêng của PR và đọc lại remote để xác minh. Không xóa nhánh mặc định, `main`, `master`, `develop` hoặc nhánh còn dùng chung. Không xóa nhánh chỉ vì PR đóng mà chưa merge.

Người thực hiện merge chịu trách nhiệm dọn ngay trong lượt merge. Nếu chủ dự án hoặc công cụ khác merge ngoài phiên agent, agent rà soát các PR đã merge ở đầu lượt làm việc Git/PR tiếp theo; không chờ được nhắc riêng. Checklist sau merge phải ghi kết quả hoặc lý do giữ nhánh. Đây không phải quyền tự merge.

Trước mỗi lần dọn:

1. Đọc trạng thái merged, tên nhánh và SHA nguồn của PR; đọc lại nhánh remote hiện tại. Kiểm tra mọi PR mở dùng nhánh đó làm head hoặc base, kể cả PR khác cùng head.
2. Đối chiếu SHA với thời điểm merge và xác minh toàn bộ commit cần giữ đã tích hợp vào nhánh đích. Nếu có commit mới sau merge hoặc nhánh dùng lại, giữ nhánh để đánh giá riêng. Với squash/rebase, không suy kết luận chỉ từ kiểm tra ancestor; cần đối chiếu nội dung tích hợp và ghi bằng chứng.
3. Với PR phụ thuộc, chỉ chuyển base khi phần nền đã tích hợp đầy đủ và đã kiểm tra diff sau chuyển. Hiện #7 dựa trên #6: giữ cả hai khi còn mở; sau khi #6 merge, chuyển base #7 về `develop`, kiểm tra lại diff rồi mới dọn nguồn #6. Release/hotfix phải hoàn tất merge về các nhánh theo Git Flow.
4. Xóa đúng nhánh nguồn remote riêng, đọc lại danh sách remote xác nhận không còn. Nếu SHA đã đổi kể từ lần kiểm tra, dừng để kiểm tra lại. Không đổi bảo vệ nhánh để xóa.
5. Ghi ngày kiểm tra, PR, tên nhánh, SHA, kết quả remote và quyết định local vào mục sau merge. Nếu bị chặn, để checkbox chưa tick và ghi lý do/bước tiếp theo. Báo cáo tổng hợp có thể được liên kết từ nhiều PR, giữ nguyên mô tả và trạng thái lịch sử.

Nhánh local chỉ dọn khi không còn thay đổi/commit cần giữ, không được worktree sử dụng và đã chuyển khỏi nhánh đó. Không dùng force-delete; nếu squash merge khiến Git không xác nhận đã merge, báo rõ và giữ nhánh local để xử lý riêng. Có thể prune remote-tracking ref sau khi xác minh remote đã xóa.

Đây là quy tắc thao tác sau merge; chưa bật cài đặt GitHub “Automatically delete head branches”. Không tự merge PR hoặc đổi bảo vệ nhánh để thực hiện việc dọn.

GitHub được đọc lại ngày 15/12/2026: `delete_branch_on_merge: false`. Dọn thủ công là luồng đang áp dụng; không coi rule Markdown hoặc CI kiểm thử là cơ chế tự xóa. Giữ nhánh local không ngăn dọn remote đã đủ điều kiện. Kết quả rà soát #1–#9 tại [branch-cleanup-audit.md](branch-cleanup-audit.md).

## Cấu hình bảo vệ nhánh phát hành

Payload ruleset ở [infra/github/release-branch-ruleset.json](../../infra/github/release-branch-ruleset.json) áp dụng cho `refs/heads/main` và `refs/heads/master`:

- Bắt buộc PR và ít nhất một approval; approval cũ bị hủy khi có commit mới.
- Hội thoại cần được xử lý trước merge.
- Chặn xóa nhánh và force-push, không khai báo bypass mặc định.
- Workflow CI đã được bổ sung, check tổng kết tên `CI summary`. Chưa cấu hình required check trong payload/remote; chỉ thêm sau khi xác minh kết quả chạy thực tế và được giao thay đổi bảo vệ nhánh.

Payload local là cấu hình chuẩn bị, không phải bằng chứng GitHub đã thực thi. Trạng thái áp dụng thực tế ghi trong [branch-protection-status.md](branch-protection-status.md).

Yêu cầu một approval nghĩa là cần reviewer khác tác giả PR. Bot review trong file gốc chưa được cấu hình; không coi bot review là đã hoạt động. Chưa tự cài bot hoặc thay đổi tài khoản cộng tác viên.
