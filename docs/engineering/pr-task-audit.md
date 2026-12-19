# Rà soát mới nhất

Xem [checklist PR #1–#24 ngày 19/12/2026](pr-checklist-audit-2026-12-19.md).
Nội dung bên dưới giữ nguyên làm lịch sử, không dùng làm trạng thái hiện tại.

# Cập nhật resolve conflict và merge #12 — 15/12/2026

Chủ dự án đã cấp quyền tự merge. Develop `72105ac` đã chứa #11; #12 đang hợp nhất nền mới. Xung đột duy nhất ở DOCX được ghép giữ nguyên bàn giao #11 và audit #12. Kết quả CI mới, SHA merge và dọn nhánh được ghi sau khi xác minh trong mô tả PR. Không suy approval từ merge. Các phần chưa tick bên dưới tiếp tục thiếu bằng chứng; chỉ tích hợp/dọn nhánh có thể hoàn tất sau merge.

## Snapshot trước merge — giữ để đối chiếu

# Rà soát checklist PR #1–#11 — 15/12/2026

Nguồn: GitHub API PR, danh sách branch và CI theo HEAD nguồn; develop `219539b`, #11 `5545d4e`. Không chạy lại revision lịch sử nếu không ghi riêng bên dưới. Nhãn #1–#11 đã đọc lại, đủ type/risk/area/priority và phù hợp phạm vi.

## Kết quả từng PR

| PR | Có thể tick / sửa trạng thái | Chưa tick hoặc skip và lý do |
| --- | --- | --- |
| #1 | CI lịch sử success, đã merge, nguồn remote không còn | Enforcement/required checks chưa được xác minh; không đổi bảo vệ nhánh trong lượt này. Auto-labeler/bot review là mở rộng, chưa cấu hình. |
| #2 | Đã merge, CI nguồn success | Chưa có coverage/Lighthouse/E2E tự động; QA browser thủ công không thay số liệu này. Giữ lịch sử cục bộ tại revision cũ. |
| #3 | Backend đã merge; auth/migration bổ sung qua #6 đã vào develop | Rate limit, TTL 7 ngày và giám sát chưa triển khai. Skip thao tác xóa dữ liệu thật theo giới hạn dự án; cần tác vụ vận hành và kiểm thử riêng. |
| #4 | Worker đã merge, 8/8 test fixture hiện tại đạt | OCR/nhiều mã/đúng–sai/trả lời ngắn ngoài MVP Tiếng Anh một đáp án. PDF thật/quyền xuất bản thiếu đầu vào được duyệt, chưa nghiệm thu. |
| #5 | Bổ sung screenshot GitHub Actions run 49297927320, đúng HEAD 84fe7e9, viewport 1440×1000 | Ảnh summary CI lịch sử, không phải chạy lại hoặc ảnh log uv chi tiết. |
| #6 | Đã merge vào develop tại 219539b; 28/28 test MySQL trên nhánh tích hợp hiện tại đạt | Google client thật chưa được cung cấp. Giữ nguồn backend 7d9ce8b vì có merge #7 sau #6, chưa vào develop. |
| #7 | Đã merged nhưng đích là nhánh backend, không phải develop; mở PR tích hợp sửa đích | Không tick bước chuyển base về develop vì điều đó đã không xảy ra. Google thật/UI sau login vẫn thiếu. Chỉ tick tích hợp sau PR mới merge. |
| #8 | #9 đã merge, cập nhật ảnh #5 và trạng thái #6 | OAuth thật chưa kiểm tra; TTL chưa triển khai. |
| #9 | Bản bàn giao/quyết định đã merge vào develop | Không tick chuỗi #6→chuyển base #7→develop vì #7 merge sai đích; PR mới sửa. OAuth/TTL còn thiếu. |
| #10 | Quy tắc đã merge; nhánh codex/branch-cleanup-rules không còn trên remote | Giữ hai nhánh auth vì còn commit cần tích hợp. Không đổi base PR #7 đã merge hoặc xóa mã còn thiếu trong develop. |
| #11 | 34/34 test backend đạt trên MySQL QA local, không skipped; browser sau xác thực và xếp/theo dõi job queued ở 1440/1280/390 đã kiểm tra | Chưa E2E ingest PDF thật, quyền sử dụng và độ chính xác từng nguồn. PR vẫn mở/non-draft, chưa approval/merge/deploy. |

## Kiểm chứng mới

- Nhánh tích hợp từ develop `219539b`, merge `7d9ce8b` vào nhánh PR riêng; mã kiểm tra tại `0f05277`. Không merge vào nhánh chung. Diff ứng dụng là frontend #7 (16 file), không đưa admin #11 vào PR tích hợp.
- React 19/Vite, npm ci theo lockfile, npm run build (TypeScript/Vite) đạt; npm test 1/1 test API demo đạt, không phải test OAuth.
- Nhánh tích hợp: backend unittest 28/28 đạt trên MySQL QA riêng, gồm đăng nhập/nộp đồng thời; worker 8/8 đạt bằng fixture/mock mạng. SQLite chỉ xuất hiện trong test migration có sẵn, không đổi database ứng dụng.
- HEAD #11 `5545d4e`: backend unittest 34/34 đạt trên MySQL QA local, không skipped (gồm 6 test admin). Dùng cấu hình QA sẵn có tại backend/.env.test, không ghi secret vào báo cáo/Git. Kết quả mới thay trạng thái lỗi kết nối cũ, không rewrite kết quả cũ.
- Browser agent-browser 0.45.0: frontend qua FastAPI/MySQL QA, khách vào /history được chuyển form login; click Google báo thiếu cấu hình; 1440×1000 và 390×844 đã xem ảnh. Không dựng phiên Google giả.
- UI #11 tại local loopback với khóa QA tổng hợp cấu hình hợp lệ, hàng đợi cô lập: kết nối, đọc nguồn, enqueue discovery, đọc trạng thái queued; 1440×1000, 1280×900, 390×844. Không chạy worker job này, không tải nguồn thật. Mobile scrollWidth=390 bằng viewport; browser errors rỗng. Ảnh đã xem lại, gồm toàn trang desktop/mobile. Chưa nghiệm thu tất cả trạng thái ingest/lỗi.
- CI trên HEAD nguồn #1–#11 đều success khi đọc lại GitHub; đây là kết quả lịch sử, không thay CI của PR tích hợp sau push.
- DOCX đã cập nhật nội dung và kiểm tra ZIP; thử renderer đi kèm vẫn báo thiếu soffice.exe. Không tick bố cục cho bất kỳ snapshot nào chưa được render. Không cài thêm công cụ chỉ để đổi checkbox.

## Sau merge

Remote #1–#5/#8–#10 không còn nhánh nguồn. Giữ main/develop, nhánh admin #11 và hai nhánh auth. Backend remote `7d9ce8b` khác HEAD merge #6 `95ee8b4`; frontend `09cb1d6` chưa có trong develop. Nhánh PR tích hợp chứa cả hai để review; sau khi PR này được merge phải kiểm tra SHA mới, phụ thuộc và ancestor rồi mới dọn. Không tự merge/deploy.

Ảnh và giới hạn: [evidence/pr-task-audit](evidence/pr-task-audit/README.md). Snapshot DOCX dùng chung cho cả lượt cập nhật checklist #1–#11; giữ nội dung lịch sử có ngày.
