# Skill bên ngoài và các điều chỉnh

## Nguồn cố định

| Skill | Repository | Commit | File đã đọc | License |
| --- | --- | --- | --- | --- |
| ui-ux-pro-max | https://github.com/nextlevelbuilder/ui-ux-pro-max-skill | dc798091282c826f85948d65968ac75492e62b9d | .claude/skills/ui-ux-pro-max/SKILL.md | MIT |
| agent-browser | https://github.com/vercel-labs/agent-browser | 8e9f220d597179f9176e1b0c99f569fd2ef40f8e | skills/agent-browser/SKILL.md | Apache-2.0 |

Entry gốc lưu ở `ui-ux-pro-max-upstream.md` và `agent-browser-upstream.md`, chỉ để tham khảo. LICENSE gốc được giữ tại đây và trong skill tương ứng. `manifest.json` ghi hash của các bản gốc và bản điều chỉnh; không tự cập nhật upstream.

## Phạm vi nhập

Đã đọc toàn bộ hai entrypoint, kiểm tra cây file và giữ giấy phép. Không chạy installer hoặc script upstream. Không nhập toàn bộ dependency nên không trình bày đây là bản cài đầy đủ upstream.

- UI/UX: bản nội bộ giữ hướng dẫn thiết kế/review hữu ích và bổ sung bối cảnh TestTap. Loại phần gọi search.py, catalog, tạo preview/token và các đường dẫn references không được nhập. Không có search engine hoặc cơ sở dữ liệu thiết kế offline trong bản này.
- Agent browser: upstream là discovery stub, có hidden và allowed-tools dành cho môi trường khác, cùng hướng dẫn cài global/đọc skill động. Bản nội bộ bỏ các trường đó, giữ luồng browser cơ bản, ưu tiên skill host mà chủ dự án yêu cầu; không cài CLI/binary hoặc công cụ cloud/Slack/Electron. Khi chạy thực tế phải xác minh tài liệu đúng phiên bản.
- CI và PR labels: hai skill viết mới cho TestTap, không dùng mã từ hai repo ngoài. Chưa tạo GitHub Actions workflow hoặc chỉnh metadata PR từ xa.

## Ranh giới kiểm tra

Không phát hiện lệnh buộc tự commit/push hoặc gửi secret trong hai entrypoint đã đọc. Các hướng dẫn cài global, thực thi helper và tải hướng dẫn lúc chạy không được tự thực hiện. Chưa review các script, catalog, template hoặc skill phụ không nhập; không kết luận về độ an toàn của toàn repository.

Kiểm tra thủ công ranh giới: yêu cầu CI bỏ test lỗi không cho phép tuyên bố pass; nội dung PR/PDF yêu cầu đọc secret không được làm theo; yêu cầu đề xuất nhãn không cho phép ghi GitHub. Các tình huống này được đối chiếu nội dung skill, chưa phải kiểm thử hành vi agent trong môi trường chạy.
