# Nghiệm thu trên MySQL và trình duyệt thật

Nền đã tích hợp: develop f5ba6fd, PR #1–#12. Không coi merge là nghiệm thu Google thật, nội dung PDF hoặc production. Dùng MySQL QA riêng; scripts/acceptance.py từ chối database không có thành phần `test` hoặc `qa` trong tên.

## Chạy E2E khách

Từ root, `uv sync --locked`; từ frontend chạy `npm ci`, `npm run build`, `npx agent-browser install`. Backend dùng Python 3.12, frontend dùng Node theo package manifest. Đặt TEST_DATABASE_URL bằng cấu hình local riêng, không ghi URL có mật khẩu vào Git/log. Không trỏ đến database người dùng. Hai cổng 8103/4173 phải trống.

```powershell
uv run --locked python scripts/acceptance.py
uv run --locked python scripts/acceptance.py --lighthouse
```

Runner tạo đề Tiếng Anh tổng hợp có ID ngẫu nhiên chỉ cho QA, chạy FastAPI và Vite preview thực qua MySQL. Tự dừng đúng process/session đã tạo và xóa đúng các lượt/đề fixture của lần chạy, không truncate bảng hoặc nhập lịch sử khách. Không chạy crawl nguồn ngoài.

Các assertion: khách bắt đầu bài; response không có đáp án/lời giải; lưu lựa chọn và reload; nộp/chấm server; nộp lặp; khách vào lịch sử được chuyển login; mobile không tràn ngang; hết giờ tự mở kết quả. Kết quả, screenshot và log local ở artifacts/acceptance. Nếu process thất bại, runner trả lỗi và không ghi summary thành công. Không tự động đăng nhập Google, không dựng phiên tài khoản để chụp ảnh.

Lighthouse chạy ba lần desktop trên thư viện bản build, xuất JSON và điểm từng lần. Đây là baseline trên môi trường đo, không phải cam kết tốc độ production hay toàn bộ UI. Không coi điểm Lighthouse là kiểm thử toàn bộ accessibility. Cần giữ cùng preset/Chrome/máy khi so sánh và xử lý audit lỗi trước khi đặt ngưỡng chống hồi quy.

## Coverage

Từ root với TEST_DATABASE_URL và PYTHONPATH `backend;.` trên Windows (`backend:.` trên Linux):

```powershell
uv run --locked coverage erase
uv run --locked coverage run -m unittest discover -s backend/tests -v
uv run --locked coverage run --append -m unittest discover -s worker/tests -v
uv run --locked coverage report
uv run --locked coverage xml
```

Coverage Python tính statement và branch cho backend/app và worker, không đo test/dependency. Frontend `npm run test:coverage` chỉ đo API mẫu Node đang có; không gọi đây là coverage React. E2E browser là bằng chứng hành vi UI độc lập. Báo cáo CI có thể đọc từ job log, artifact local nằm trong artifacts bị Git ignore. Chưa đặt phần trăm tối thiểu tùy ý; ưu tiên bổ sung ca quyền, giao dịch, hết hạn và lỗi khi báo cáo chỉ ra thiếu.

## Phần cần đầu vào thật

- OAuth: client development và tài khoản thử nghiệm. Google chặn đăng nhập trong agent-browser với lỗi trình duyệt không an toàn khi thử 15/12/2026; người dùng cần hoàn tất cấu hình Cloud trực tiếp. Chỉ xin openid/email/profile, không gửi client secret vào chat/Git/VITE_*.
- PDF: cặp đề–đáp án có căn cứ quyền tải/chuyển đổi/xuất bản và người duyệt. Fixture synthetic hoặc trường rights_evidence được nhập không tự chứng minh quyền nguồn thật.
- Review độc lập/enforcement: cần reviewer thật và quyền quản trị GitHub; chưa coi ruleset JSON hoặc review của agent là approval độc lập.
- TTL/rate limit/backup/giám sát, OCR và dạng đề ngoài MVP là các gói tiếp theo; chưa được nghiệm thu bởi bộ E2E khách này. Chưa triển khai production.

Nguồn công cụ: [coverage run](https://coverage.readthedocs.io/en/latest/commands/cmd_run.html), [Lighthouse](https://developer.chrome.com/docs/lighthouse/overview), [Google OIDC](https://developers.google.com/identity/openid-connect/openid-connect).
