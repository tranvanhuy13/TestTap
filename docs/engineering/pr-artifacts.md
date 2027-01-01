# Bằng chứng qua PR Artifacts

Theo yêu cầu ngày 20/12/2026, publish ảnh và báo cáo vào PR Artifact bằng extension [github/gh-pr-artifact](https://github.com/github/gh-pr-artifact). Mô tả PR chỉ giữ link artifact và tóm tắt kiểm chứng, không nhúng ảnh trực tiếp bằng `![](...)` hoặc HTML. Giữ nguyên bằng chứng lịch sử của PR cũ nếu không được giao chuyển đổi.

## Chuẩn bị

Cần GitHub CLI v2.0 trở lên và đăng nhập đúng tài khoản bằng `gh auth login`; kiểm tra bằng `gh auth status`.

```powershell
gh extension install github/gh-pr-artifact
gh pr-artifact publish --help
```

PR Artifacts đang public preview, quyền được cấp theo từng tài khoản. Cài extension không tự bật quyền preview. Nếu API từ chối hoặc chưa có quyền, ghi rõ bị chặn và để checklist bằng chứng chưa tick; giữ file local/CI artifact làm nguồn, không tự quay lại nhúng ảnh trong description. Không coi GitHub Actions artifact là PR Artifact đã publish.

## Publish và xác minh

1. Xác định đúng repo, số PR và SHA đầy đủ của revision thực sự được kiểm tra. Không gắn kết quả cũ vào HEAD mới nếu mã được kiểm tra đã thay đổi.
2. Tạo báo cáo Markdown UTF-8 trong `artifacts/` với revision, môi trường, lệnh/kết quả, phần chưa kiểm chứng. Ảnh UI phải từ ứng dụng chạy thật, có viewport/trạng thái; phần không có UI dùng ảnh đầu ra kiểm tra phù hợp. Che secret/dữ liệu cá nhân; không dùng mockup thay bằng chứng chạy thật.
3. Đưa ảnh vào nội dung báo cáo, ví dụ `![Kết quả kiểm tra](./checks.png)`, rồi upload tường minh từng file bằng `--attach`. Đường dẫn tương đối trong báo cáo được resolve theo thư mục chứa báo cáo trước, rồi thư mục hiện tại.

Ví dụ PowerShell (thay số PR và SHA bằng giá trị đã xác minh):

```powershell
gh pr-artifact publish 123 -R tranvanhuy13/TestTap --name testtap-evidence --body-file artifacts/pr-evidence/report.md --attach artifacts/pr-evidence/checks.png --commit <FULL_TESTED_SHA>
gh pr-artifact list 123 -R tranvanhuy13/TestTap --commit <FULL_TESTED_SHA> --json number,name,commitOid,url
gh pr-artifact view 123 <ARTIFACT_NUMBER> -R tranvanhuy13/TestTap --json body,commitOid,url
```

Các ký hiệu `<...>` là placeholder, không chạy nguyên văn. Dùng tên artifact ổn định: publish lại cùng tên cập nhật artifact của chính tác giả. Không sửa artifact người khác hoặc xóa bản cũ ngoài phạm vi được giao.

4. Kiểm tra exit code và kết quả từng file: báo cáo có thể đã lưu nhưng attachment upload lỗi. Đọc lại artifact, đối chiếu SHA, nội dung và URL ảnh đã upload; kiểm tra reviewer có thể truy cập. Chỉ tick khi cả báo cáo và ảnh cần thiết đều thành công.
5. Trong mục “Ảnh minh chứng” của description, đặt link Markdown thông thường tới URL artifact đọc lại từ CLI, kèm revision, trạng thái/viewport và kết quả tóm tắt. Cập nhật DOCX/checklist theo [bàn giao PR](pr-handoff.md) khi thực sự cập nhật PR.

## Tự động hóa trên Linux Remote VM & Desktop (`scripts/publish_pr_artifact.py`)

Trên Linux Remote VM (khi máy desktop tắt), extension `github/gh-pr-artifact` thường không được cài sẵn. Để bảo đảm kết quả PR Artifact **giống hệt máy Desktop**, dùng script stdlib thuần trong repo [`scripts/publish_pr_artifact.py`](../../scripts/publish_pr_artifact.py) (gọi đúng REST API của `github/gh-pr-artifact`: upload ảnh lên `uploads.github.com/user-attachments/assets` — chỉ reserve grant khi `GITHUB_ACTIONS=true` → `PUT /repos/{owner}/{repo}/pulls/{pr}/artifacts/{name}` → đọc lại `GET` xác minh SHA và URL ảnh):

```bash
# (Tùy chọn cho PR không có UI) Render log kiểm tra sang ảnh PNG (tự động che token/secret):
uv run --locked python scripts/render_evidence_image.py \
  --title "TestTap Verification" \
  --subtitle "HEAD: <FULL_TESTED_SHA> | Linux Remote VM" \
  --input-file artifacts/pr-evidence/checks.txt \
  --output artifacts/pr-evidence/checks.png

# Publish báo cáo Markdown + ảnh đính kèm và tự động xác minh lại SHA & URL ảnh:
python3 scripts/publish_pr_artifact.py \
  --pr <PR_NUMBER> \
  -R tranvanhuy13/TestTap \
  --name testtap-evidence \
  --body-file artifacts/pr-evidence/report.md \
  --attach artifacts/pr-evidence/checks.png \
  --commit <FULL_TESTED_SHA>
```

Thứ tự tự động lấy token (không bao giờ in ra log): `GH_ARTIFACT_UPLOAD_TOKEN` (secret đã cấu hình cho `api.github.com` và `uploads.github.com` trên Remote) → `GH_TOKEN`/`GITHUB_TOKEN` → `gh auth token` (trên Desktop). Có thể thêm `--dry-run` để kiểm tra ánh xạ đường dẫn ảnh trước khi gọi API. Không được bỏ qua việc publish PR Artifact trên Remote VM chỉ vì thiếu extension `gh-pr-artifact`.

## Quy tắc chung

Đây là quy trình CLI/script do agent hoặc người phụ trách chạy trong lượt cập nhật PR; không tự thêm quyền ghi hoặc workflow publish CI. Việc sửa skill/tài liệu không tự cấp quyền publish vào một PR bất kỳ.
