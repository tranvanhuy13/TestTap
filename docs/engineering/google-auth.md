# Đăng nhập Google

## Phạm vi

Backend có Google OIDC Authorization Code + PKCE S256, state và nonce một lần; cookie phiên TestTap lưu hash trong DB và hết hạn tuyệt đối sau 7 ngày. Định danh bằng Google `sub`, không ghép tài khoản bằng email. Chỉ xin `openid email profile`, không lưu Google access/refresh token. Ngày 19/12/2026 đã cấu hình client local và kiểm tra chuyển tới trang Google đăng nhập mang tên TestTap; callback sau đăng nhập thật vẫn chưa được xác minh. Xem [bằng chứng và giới hạn](evidence/oauth-local/README.md).

Khách chỉ chọn đề, làm bài và xem kết quả/lời giải của lượt thuộc phiên khách. Lịch sử, thống kê và chức năng tài khoản yêu cầu đăng nhập; giao diện đưa khách đến đăng nhập rồi quay lại chức năng đã chọn. Không tự nhập lịch sử trình duyệt hoặc chuyển lượt khách sang tài khoản. Lượt đã bắt đầu giữ chủ sở hữu, phiên bản và hạn nộp ban đầu.

## Cấu hình Google Cloud

1. Tạo/chọn project Google Cloud cho TestTap; cấu hình Google Auth Platform, tên ứng dụng, email hỗ trợ và audience phù hợp. Khi Testing, thêm tài khoản thử nghiệm.
2. Tạo OAuth client loại **Web application**, tách client development và production.
3. Khai báo authorized redirect URI chính xác: `http://127.0.0.1:5173/api/auth/google/callback` cho local. Dùng cùng hostname khi mở ứng dụng; không trộn localhost và 127.0.0.1. Production dùng `https://<domain>/api/auth/google/callback`.
4. Cấp biến môi trường `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` cho backend qua cấu hình riêng. Không đưa secret vào Git, chat hoặc biến `VITE_*`. Ứng dụng không tự đọc `.env`.
5. `APP_ORIGIN` là origin frontend chính xác; frontend và API cùng origin qua proxy. Chỉ đặt `COOKIE_SECURE=false` cho HTTP loopback local; production phải dùng HTTPS/Secure.

Thiếu cấu hình, endpoint bắt đầu trả 503 với thông báo tiếng Việt. Không có chế độ giả đăng nhập trong ứng dụng.

Nguồn: [Google OIDC](https://developers.google.com/identity/openid-connect/openid-connect), [PyJWT](https://pyjwt.readthedocs.io/en/stable/usage.html).

## Nâng cấp database và chạy

### Chạy local bằng file client JSON

Tải JSON của OAuth client **Web application**, lưu tại
`backend/.env.google-client.json` (được `.env.*` bỏ qua trong Git).
Client phải có redirect URI `http://127.0.0.1:5173/api/auth/google/callback`
trước khi tải JSON. Không đưa file này vào Git, chat hoặc biến `VITE_*`.

Từ root repository, cài dependency bằng `uv sync --locked`, đặt `DATABASE_URL`
của MySQL local rồi kiểm tra cấu hình và chạy API:

```powershell
$env:DATABASE_URL='mysql+pymysql://testtap:MAT_KHAU@127.0.0.1:3306/testtap?charset=utf8mb4'
uv run --locked python scripts/run_google_oauth_local.py --check
uv run --locked python scripts/run_google_oauth_local.py
```

Thay mật khẩu mẫu bằng cấu hình riêng của máy. Script không tự đọc `.env`.
Dùng `--client-json <đường-dẫn>` nếu file ở ngoài checkout; bảo đảm vị trí đó
không bị theo dõi bởi Git. `--check` chỉ kiểm tra định dạng và callback,
không kết nối MySQL/Google hoặc xác minh secret còn hiệu lực.

Script nạp secret vào môi trường process API, không in hay ghi lại secret;
chỉ lắng nghe `127.0.0.1:8000`, tắt access log, cố định APP_ORIGIN/callback
ở `127.0.0.1:5173` và COOKIE_SECURE=false cho HTTP loopback. Chỉ dùng local.
Không tự migration; database cũ cần sao lưu, dừng API/worker và nâng cấp schema
theo phần bên dưới trước khi khởi động.

Ở terminal khác, vào `frontend/`, chạy `npm ci` rồi `npm run dev` và mở
`http://127.0.0.1:5173/login`. Callback qua proxy frontend cổng 5173;
không dùng cổng 8000 hoặc trộn `localhost` với `127.0.0.1`.

### Nâng cấp schema

Ứng dụng chỉ chấp nhận `DATABASE_URL` dạng `mysql+pymysql://`; không có fallback SQLite. SQLite trong unit test là môi trường kiểm tra cô lập qua factory truyền tường minh, không phải lựa chọn database của ứng dụng. QA tích hợp đã chạy trên dịch vụ MySQL80 8.0.46 của máy bằng database/tài khoản thử nghiệm riêng có quyền giới hạn, theo chỉ định chủ dự án. CI dùng image MySQL 8.0.46.

Sao lưu DB bằng quy trình vận hành của môi trường, dừng API/worker khi nâng cấp. Cài dependency bằng `uv sync --locked`. Từ `backend/`, chạy:

```powershell
uv run --locked python -m app.cli migrate
uv run --locked python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Migration bổ sung bảng users/auth_sessions/oauth_transactions và `attempts.user_id` nullable, FK/index; không sửa dữ liệu lượt khách. Có thể chạy lại sau gián đoạn DDL. Không dùng `init-db` thay migration cho database cũ. Rollback ứng dụng phải giữ schema bổ sung, không xóa dữ liệu tài khoản.

Tắt access log hoặc lọc toàn bộ query callback tại proxy/APM để không ghi authorization code/state. Không log cookie, token, secret hoặc response token Google. Cấu hình timeout/rate limit tại ingress trước production. Dọn phiên và transaction hết hạn theo chính sách vận hành; transaction hết hạn cũng được dọn khi khởi tạo đăng nhập.

## Contract

| Endpoint | Kết quả |
| --- | --- |
| GET `/api/auth/google/start?returnTo=/history` | Redirect Google; returnTo chỉ chấp nhận `/`, `/history`, `/progress` |
| GET `/api/auth/google/start?redirect=false&returnTo=/history` | Cùng giao dịch/cookie, trả `{url}` cho frontend điều hướng; lỗi cấu hình trả JSON 503 |
| GET `/api/auth/google/callback` | Tiêu thụ state, đổi code, xác minh ID token; cấp cookie rồi redirect |
| GET `/api/auth/me` | `{user: {id, name, email} \| null}` |
| POST `/api/auth/logout` | `{signedOut: true}`; bắt buộc Origin đúng APP_ORIGIN |
| GET `/api/me/attempts?offset=0&limit=20` | `{items: Result[], total, availableSubjects}`; limit 1–100, chỉ lượt đã kết thúc của tài khoản; bộ lọc ở [thống kê tài khoản](account-statistics.md) |
| GET `/api/me/statistics` | submittedCount, averageScore (null nếu chưa có bài), totalSeconds, totalQuestions, correctCount, incorrectCount, unansweredCount, availableSubjects; bySubject (số lượt/điểm trung bình theo môn); recentAttempts (tối đa 8 lượt gần nhất theo thời gian, chỉ metadata/điểm) |

`Attempt` và `Result` mới có `accountOwned` để UI phân biệt lượt khách/tài khoản. Lượt tài khoản chỉ được đọc/sửa/nộp bởi đúng tài khoản, không thể dùng cookie khách để truy cập sau logout. Nộp lặp không tạo thêm lịch sử. Lịch sử giữ phiên bản đề cũ. Khi trình duyệt còn cookie tài khoản nhưng phiên hết hạn, tạo lượt mới trả 401 để tránh vô tình tạo bài khách.

## Kiểm chứng

Test tự động chạy bằng `uv run --locked python -m unittest discover -s tests -v` từ backend; CI chạy cả SQLite và MySQL. HTTP Google/JWKS được thay bằng mock ở test; chữ ký RS256 và claim vẫn được kiểm tra bằng khóa test tự tạo. Không thay việc chạy OAuth thật bằng kết quả test này.

Sau khi cấp client: thử đăng nhập mới/lại, hủy consent, callback lỗi, vào history/progress, nộp bài tài khoản, đăng xuất và kiểm tra tài khoản khác không mở được lượt cũ. Kiểm tra cookie Secure trên HTTPS và không có code/token trong log.

## Chẩn đoán callback thất bại

Callback vẫn chỉ trả thông báo chung cho trình duyệt. Log server ghi event `oauth_callback_failed` với nhóm lỗi cố định: `invalid_transaction`, `provider_cancelled_or_missing_code`, `token_exchange_rejected`, `token_exchange_connection`, `signing_keys_connection`, `invalid_identity_response` hoặc `account_transaction_conflict`. Chỉ mã OAuth thuộc allowlist mới được ghi thêm (`invalid_grant`, `invalid_client`, `unauthorized_client`, `access_denied`, `temporarily_unavailable`).

Không ghi URL/query, code/state, cookie, nonce/verifier, token, nội dung exception, error_description hoặc claim tài khoản. Có test dùng dữ liệu nhạy cảm tổng hợp để kiểm tra các trường này không lọt vào log. Nhóm lỗi phục vụ khoanh vùng, không thay bằng chứng nguyên nhân cụ thể; không tắt TLS, xác minh chữ ký hoặc kiểm tra nonce để làm đăng nhập qua được.

Với lỗi xác minh danh tính, log bổ sung tên lớp exception (`errorType`), không có message hoặc token. Nếu là `ImmatureSignatureError`, kiểm tra giờ hệ điều hành/nguồn NTP: token có thể được cấp sau thời gian máy đang hiểu là hiện tại. Giữ kiểm tra `iat`; đã có regression test từ chối token có `iat` trong tương lai. Đồng bộ giờ toàn máy cần quyền quản trị và sự đồng ý của chủ máy.
