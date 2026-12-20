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

Đây là quy trình CLI thủ công; không tự thêm quyền ghi hoặc workflow publish CI. Việc sửa skill không tự cấp quyền publish vào một PR bất kỳ.
