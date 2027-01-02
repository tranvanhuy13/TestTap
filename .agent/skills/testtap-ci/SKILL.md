---
name: testtap-ci
description: Thiết kế, mở rộng và điều tra kiểm thử CI TestTap trên GitHub Actions theo thay đổi web, API, worker và contract.
---

# Kiểm thử CI

Áp dụng cho mọi PR cùng skill `testtap-pr-labels`, theo yêu cầu chủ dự án. Đọc workflow, package manifest, lockfile và cấu hình test thực tế. Frontend có `npm run build` và `npm test` trong `frontend/`; backend và worker dùng Python 3.12, uv.lock và unittest. Workflow có scope, build/typecheck, demo API, hai job độc lập backend (PostgreSQL 17, worker/OCR và policy) / MySQL (integration, coverage và acceptance), CI summary bắt buộc cả hai thành công. Với revision lịch sử chưa có FE, ghi rõ job ứng dụng skipped, không gọi đó là test FE pass. Không giả định có pytest hoặc ghi CI thành công từ kết quả local. Sau push, đọc kết quả trên HEAD mới nhất, điều tra lỗi thuộc phạm vi và báo trạng thái thực tế.

## Chọn kiểm tra

Khi đổi menu/route dùng chung, rà tất cả `scripts/*ui_acceptance.py` và test navigation, không chỉ suite của màn đang sửa. Kiểm tra cả việc ẩn menu với user thường và luồng admin qua thanh điều hướng hiện hành. Lỗi bước browser acceptance không được quy thành lỗi MySQL chỉ từ tên job; đối chiếu kết quả từng step trước khi chẩn đoán hoặc retry.

| Phạm vi đổi | Kiểm tra cần cân nhắc |
| --- | --- |
| Web | Lint/typecheck/build đã khai báo; test UI bị ảnh hưởng |
| API/chấm điểm | Unit, quyền truy cập, nộp lặp và hết hạn |
| Worker/PDF | Parser với fixture được phép, validate đáp án và chống trùng |
| Contract/DB | Tương thích web/API/worker, migration trên DB thử nghiệm |
| Luồng chung | E2E khách làm bài và lịch sử riêng từng tài khoản |
| Tài liệu/skill | Link, định dạng skill; không cần toàn bộ app build nếu không ảnh hưởng mã |

Đường dẫn giúp chọn test nhưng contract hoặc logic dùng chung cần mở rộng kiểm tra sang thành phần tiêu thụ. Không xóa test thất bại hoặc nới assertion chỉ để CI xanh.

## Khi viết workflow

Tách job kiểm thử quyền đọc với job cần ghi metadata. Dùng pull_request cho mã PR không tin cậy; không checkout và chạy mã PR bằng pull_request_target có token ghi/secrets. Khai báo permissions tối thiểu, timeout, runtime theo manifest và dependency cài bằng lockfile. Pin action theo commit đã xác minh, giữ tên phiên bản trong comment; không bịa SHA.

DB và tài khoản test phải cô lập; không crawl website thật trong CI mặc định. Cache dựa trên runtime và lockfile, artifact không chứa secret/PDF riêng tư. Nếu dùng path filter với required check, thiết kế check tổng kết chạy cho mọi PR để tránh trạng thái chờ vô hạn khi job bị bỏ qua.

## Điều tra và báo cáo

Sau mỗi lượt cập nhật PR, ghi kết quả CI đúng revision và phần chưa kiểm chứng vào DOCX bàn giao (dùng `python3 scripts/update_handoff_docx.py` trên cả Desktop và Remote VM) cùng checklist mô tả đầy đủ theo `.github/pull_request_template.md` và `docs/engineering/pr-handoff.md`. Giữ PR mở, sẵn sàng review; CI pending/failed hoặc thiếu bằng chứng là checkbox chưa tick, không tự chuyển draft.

Gắn kết quả với commit SHA hiện tại; phân biệt failed, cancelled, skipped, pending. Kiểm tra đủ cả hai luồng CI `push` + `pull_request` (20 checks gồm 9 job CI push + 9 job CI PR + 2 Vercel khi tách nhánh theo Git Flow `feature/*`/`bugfix/*`). Đọc log job lỗi và tái hiện bằng cùng lệnh khi khả thi. Retry hữu hạn khi có bằng chứng lỗi hạ tầng, không lặp vô hạn. Báo lệnh/check đã chạy, kết quả, lỗi còn lại và môi trường thiếu. Chỉ chạy lại CI từ xa khi nhiệm vụ hiện tại cho phép; tạo skill không tự kích hoạt workflow, push hoặc thay branch protection.

## Bằng chứng PR

Khi bàn giao bằng chứng, dùng `python3 scripts/publish_pr_artifact.py` (chạy đồng nhất trên Remote VM và Desktop qua GitHub REST API / `$GH_ARTIFACT_UPLOAD_TOKEN`, không cần cài sẵn extension `gh-pr-artifact`) hoặc `gh pr-artifact publish` theo `docs/engineering/pr-artifacts.md`; publish báo cáo Markdown và ảnh bằng `--attach` (PR không có UI có thể render ảnh kết quả kiểm tra bằng `uv run --locked python scripts/render_evidence_image.py`), gắn SHA thực sự được kiểm tra rồi đọc lại artifact/attachment. Description chỉ giữ link artifact và tóm tắt, không nhúng ảnh. CI artifact đang có vẫn là nguồn kết quả, không đồng nghĩa đã publish PR Artifact. Thiếu quyền preview hoặc upload lỗi phải ghi chưa hoàn tất; không tự thêm quyền ghi CI để xử lý.
