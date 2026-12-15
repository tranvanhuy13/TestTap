# Rà soát dọn nhánh ngày 15/12/2026

## Cập nhật khi chuẩn bị PR admin crawl

Đọc lại GitHub API và fetch trong lượt tạo PR: #6 đã merge vào `develop` tại `219539b`; #7 đã merge sau đó vào **nhánh backend**, không phải develop. #10 đã merge và nhánh `codex/branch-cleanup-rules` không còn trên remote.

- [x] Đã kiểm tra các PR: không còn PR mở dùng hai nhánh auth làm head/base.
- [x] SHA remote hiện tại của backend là `7d9ce8b`, khác HEAD lúc merge #6 (`95ee8b4`), do merge #7 phát sinh sau đó. Frontend vẫn tại `09cb1d6`.
- [x] `git log origin/develop..origin/codex/google-auth-backend` còn `7d9ce8b` và `09cb1d6`; `git log origin/develop..origin/codex/google-auth-frontend` còn `09cb1d6`. Diff backend so với develop còn 16 file frontend/bằng chứng, 187 dòng thêm và 70 dòng xóa. Không xóa hai nhánh vì còn mã chưa tích hợp.
- [ ] Cần PR tích hợp frontend auth về develop theo yêu cầu riêng; không tự merge hoặc sửa trạng thái PR #7 đã merge. Sau tích hợp mới rà soát dọn hai nhánh auth.
- [x] Giữ `main`, `develop` và local hiện có. Không thực hiện xóa nhánh trong lượt này; #1–#5/#8–#10 không còn nhánh nguồn remote theo danh sách GitHub API.

Phần báo cáo bên dưới là snapshot trước các lần merge auth, giữ làm lịch sử.

Nguồn: GitHub API danh sách PR/branch và `git fetch origin --prune`, nền `develop` tại `d797ac0490eb9a141072e022a5db56a466f5c9ff` (merge PR #9). Đây là kiểm tra Git, không phải kiểm thử lại mã của các PR lịch sử.

## Kết quả remote

| PR | Nhánh nguồn | SHA nguồn kiểm tra | Kết quả |
| --- | --- | --- | --- |
| #1 | `feature/desktop-frontend` | `9fc69e9` | Đã không còn trước lượt rà soát |
| #2 | `codex/figma-frontend` | `100a725` | Đã không còn trước lượt rà soát |
| #3 | `codex/backend-exam-flow` | `90f76c1` | Đã xóa và xác minh trong lượt này |
| #4 | `codex/exam-import-worker` | `8adf3b0` | Đã xóa và xác minh trong lượt này |
| #5 | `codex/uv-lock` | `84fe7e9` | Đã xóa và xác minh trong lượt này |
| #6 | `codex/google-auth-backend` | `95ee8b4` | Giữ: PR mở, là base của #7 |
| #7 | `codex/google-auth-frontend` | `09cb1d6` | Giữ: PR mở, dựa trên #6 |
| #8 | `codex/pr-handoff-rules` | `733b91e` | Đã không còn trước lượt rà soát; local có commit bổ sung `8f4095c`, giữ |
| #9 | `codex/oauth-integration-handoff` | `4a10d9d` | Đã xóa và xác minh trong lượt này |

- [x] #3/#4/#5/#9 có `merged_at`, SHA remote trùng SHA nguồn PR và không có PR mở dùng các nhánh này làm head/base.
- [x] `git merge-base --is-ancestor origin/<branch> origin/develop` trả mã 0 cho cả bốn nhánh trước khi xóa: toàn bộ commit đã tích hợp.
- [x] Xóa bốn nhánh bằng `git push origin --delete`; fetch/prune và `git ls-remote --heads origin` xác nhận chỉ còn `main`, `develop` và hai nhánh auth trước khi push nhánh tài liệu mới.
- [x] Giữ `main`, `develop` (default branch GitHub hiện tại), #6/#7; không đổi base khi #6 chưa merge.

## Local và phần còn lại

Đã dọn local #3/#4/#5/#9 bằng `git branch -d` sau khi kiểm tra đã tích hợp, không có thay đổi cần giữ và không được worktree sử dụng; không force-delete. Nhánh `codex/frontend-snapshot-a8dc637` là snapshot không có upstream nên giữ; `codex/pr-handoff-rules` có commit bổ sung sau HEAD merge #8 nên giữ. Local `develop` còn chậm so với remote; không tự reset. Giữ hai nhánh auth và main/develop. Nhánh tác vụ mới `codex/branch-cleanup-rules` tách từ `origin/develop` mới nhất để bàn giao.

- [ ] Sau khi #6 merge: kiểm tra diff, chuyển base #7 về `develop`, kiểm tra lại rồi dọn nguồn #6 nếu đủ điều kiện.
- [ ] Sau khi #7 merge: kiểm tra và dọn nguồn #7.
- [ ] Sau khi PR tài liệu này merge: người merge/agent lượt Git tiếp theo kiểm tra và dọn `codex/branch-cleanup-rules`.

## Nguyên nhân và quy tắc bổ sung

GitHub đang đặt `delete_branch_on_merge: false`; không có cơ chế tự xóa nhánh trong workflow CI (quyền `contents: read`). Rule cũ đã yêu cầu dọn thủ công nhưng chưa phân công trách nhiệm/thời điểm rà soát sau merge ngoài phiên. Không có bằng chứng lỗi quyền xóa trong lượt này: cả bốn thao tác đã thành công.

Đồng bộ RULES, AGENTS, Git workflow, bàn giao PR, template và skill nhãn: người merge chịu trách nhiệm; agent rà soát ở đầu lượt Git/PR kế tiếp; kiểm tra SHA/commit mới/head/base; đọc lại remote; ghi lý do nếu giữ. Sửa điều kiện dọn local để yêu cầu đồng thời không còn việc cần giữ và không được worktree sử dụng. Không bật auto-delete hoặc đổi branch protection trong lượt này.

## Kiểm chứng và giới hạn

Kiểm tra diff/whitespace, liên kết local và cấu trúc DOCX được ghi cùng snapshot bàn giao. Bộ render DOCX đi kèm không có LibreOffice `soffice.exe`: chưa kiểm tra trình bày trang của phần bổ sung, để checkbox chưa tick trong PR. CI cuối của PR mới phải được đọc theo SHA sau push; không dùng CI lịch sử thay kết quả hiện tại. Không chạy lại OAuth thật, không merge PR hoặc triển khai. Không thay đổi các kết quả kiểm thử/ảnh còn thiếu của #1–#9.
