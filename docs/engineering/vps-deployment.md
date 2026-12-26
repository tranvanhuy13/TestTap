# Khôi phục #43 và gỡ đề mẫu — 26/12/2026

Deploy `51922504548` lần đầu lỗi readiness candidate vì SQLite runtime còn 9 bảng, thiếu `recent_exam_views` và `archived_exam_starts`. Candidate bị dọn trước switch; active `535e12f` vẫn healthy và không pending journal. Đây là thiếu bước migration vận hành; pipeline không tự nâng schema.

Operator lấy deploy lock, thử migration hai lần trên bản sao QA từ image GitHub của `350645d`; checksum nội dung 9 bảng cũ giữ nguyên, integrity/khóa ngoại đạt. Sau đó dừng API cũ để ngừng ghi, backup SQLite API quyền 600 tại `/var/lib/testtap/before-discovery-20261226T083932594992.sqlite`, migrate runtime, kiểm tra cùng các bất biến và khởi động lại API cũ. Bản `before-discovery-20261226T083909008787.sqlite` là QA đã migrate, không phải backup schema cũ.

Rerun CD cùng SHA đã SUCCESS. Active/current cùng `350645db14b6e206b195bcfda793f4ed3a9b88da`, image GitHub `sha256:7d8325a2d735ef6169fbde4ce63792e4cab44e587b0c83c133677266779936dc`, database_ready=true; API mới healthy, API cũ đã dọn, không journal. Sáu probe gateway đúng revision đạt trước/sau drain. Qua Vercel live/ready và popular day/week/all đều 200; API cá nhân chưa đăng nhập trả 401. Ảnh production agent-browser ở 1440×1000/ngày và 390×844/tổng đã kiểm tra; không tạo lượt thi hoặc phiên Google cho nghiệm thu này.

#43 đã merge vào develop. Remote `feature/exam-discovery-api` đã xóa và đọc lại sau kiểm tra SHA không có commit mới, không PR mở phụ thuộc; worktree local giữ bằng chứng. Bản cải thiện thông báo readiness, runbook và gỡ đề mẫu theo yêu cầu tiếp theo nằm ở nhánh `bugfix/discovery-production-schema`, chưa merge/deploy. Google OAuth, nộp bài production và backup tự động chưa nghiệm thu.

Theo yêu cầu gỡ đề mẫu tiếp theo, đã xác minh đúng ID/title `original-demo-001`. Dưới deploy lock, dừng API, backup SQLite mới `/var/lib/testtap/before-withdraw-fixture-20261226T084601580428.sqlite` quyền 600, tạo bảng `withdrawn_exams` và một marker đúng ID; checksum 11 bảng trước đó giữ nguyên, integrity/khóa ngoại đạt. API active đã khởi động lại. Schema có 12 bảng, sẵn sàng trước deploy mới. App #43 chưa biết marker nên **đề vẫn hiển thị cho tới khi PR lọc publication được merge/deploy**; chưa tuyên bố đã gỡ trên UI production.

# Recovery #41 và kích hoạt SQLite — 26/12/2026

Cloudflare hiện proxy API host; User-Agent mặc định `Python-urllib/3.12` bị 403/error 1010, trong khi curl và User-Agent nhận diện TestTap trả đúng 404. Deploy run `51891437747` lỗi ở smoke sau switch và cả rollback. Đã áp bản vá User-Agent vào script của release #41, giữ bản gốc, recovery dưới deploy lock rồi triển khai lại đúng image GitHub đã CI xanh. 22 unit test Linux đạt; status/body/revision và token/admin vẫn được kiểm tra.

Theo yêu cầu mới, đã kích hoạt SQLite snapshot staged từ PR #40 sau đối chiếu checksum và integrity/khóa ngoại 9 bảng. Giữ snapshot và tạo backup bằng SQLite backup API; chỉ thay DATABASE_URL, không migrate hoặc chạy worker. Active `92da096c903be7e52b71bf1273fbf2ff61a61229`, digest `sha256:35e1ee2c38573780c1b60df7dd77a1ba5dba8e69efda9c27107c376ed2848519`, `database_ready: true`; current/state cùng release, không pending journal và đã dọn container cũ. Sáu probe gateway đạt, qua Vercel live/ready/exams đều 200 với 4 đề. Chi tiết backup/giới hạn tại [runbook SQLite](sqlite-temporary.md). Chưa nghiệm thu nộp bài/OAuth production hoặc backup tự động.

Đây là recovery vận hành với smoke script đã vá; run GitHub cũ vẫn failed. Bản sửa lâu dài trên nhánh `bugfix/deploy-smoke-user-agent`, chờ review/merge. Remote nguồn #41 `feature/exam-discovery-ui` đã xác minh SHA `0a3bb7c4` tích hợp develop, không có PR mở dùng head/base, xóa và đọc lại remote xác nhận; worktree local giữ nguyên. Nguồn #37–#40 đã không còn remote khi rà soát; workspace chính giữ nguyên thay đổi khác.

## Lịch sử stage SQLite — 26/12/2026

Chủ dự án yêu cầu chuyển MySQL local sang SQLite. Snapshot đầu đã chuyển đủ 9 bảng và đối chiếu số dòng/hash; MySQL nguồn giữ nguyên. Worktree feature/temporary-sqlite tách từ develop 253d5df. Runtime VPS lúc kiểm tra là testtap-api-253d5df793f5-e878d9ed, process healthy; đây là revision mới hơn snapshot cdcffb3 lịch sử bên dưới. Chưa chuyển traffic sang SQLite; cần PR merge và CI/CD theo runbook [SQLite](sqlite-temporary.md). Không đổi Vercel/domain/OCI hoặc bật worker.

# Trạng thái triển khai Vercel và VPS

## Thiết kế thay thế ngày 25/12/2026 — GHCR và blue-green

Theo yêu cầu mới, PR #36 thay toàn bộ build-on-VPS: runner GitHub build/push `ghcr.io/tranvanhuy13/testtap-api:sha-<SHA>`, VPS nhận SHA/digest/user qua forced SSH command, token ngắn hạn qua stdin, pull bằng digest. Candidate API chạy song song, kiểm health/revision/HEAD, reload Caddy chuyển route, HTTPS probe và drain 35 giây rồi stop/remove container cũ. Giữ image/release/volume, có rollback route cũ trước khi dọn candidate và journal phục hồi lượt gián đoạn. FE Vercel không đổi; chưa DB/migration/worker/OCI.

Đã kiểm tra Linux **17/17 test đạt**, gồm hai test release header. QA Docker thật trên network riêng đạt switch/new khi old vẫn chạy, rollback old, reject bad config vẫn giữ route, stop old vẫn gọi new; không restart edge trong QA. Bootstrap edge production một lần thành công: chỉ recreate Caddy để mount shared/edge và Unix admin socket; API `testtap-vps-web-api-1` vẫn image cdcffb3. Sáu probe HTTPS đúng status/release header; health qua Vercel 200. Không mở TCP admin và không đổi/xóa data volume.

Receiver shared đã cài giao thức mới `deploy SHA sha256:digest registry-user`, runtime credentials tạm; GitHub secrets/key cũ dùng lại. Chưa publish image GHCR hoặc deploy candidate production mới trước merge. Cần CI HEAD mới, PR review/merge và nghiệm thu lượt registry→VPS đầu tiên. Snapshot 24/12 bên dưới giữ lịch sử, không phải thiết kế hiện hành.

## Snapshot ngày 24/12/2026

Frontend public: `https://testtap.io.vn` trên Vercel. Backend: `https://api.testtap.io.vn` trên VPS `161.248.147.14`. Giữ CNAME gốc Vercel và A `api` về VPS, DNS only. Backend/public frontend đang dùng nguồn `cdcffb37df31a7f624968582940bf46dd5dd25f2`; không suy revision này đã merge develop. Chưa deploy database, migration hoặc worker, chưa nghiệm thu OAuth, luồng làm bài hoặc backup/restore.

Probe HTTPS trước thay đổi CD: trang chủ/live qua Vercel 200; readiness/data 503; admin 404; gọi API host không token 404. Gateway token chỉ nằm ở secret runtime Vercel/VPS. Release VPS trước CD: `/home/deploy/testtap/releases/cdcffb3`, image API `sha256:7854e1b5b079ec155d09cfabfaf140c092950ad009bf6fd1c1b33b608acddb29`, edge `sha256:bcf827a02d06eeb4e25a21ebaef430be535b865899b1d81a73990531192c05f8`.

## Tự động hóa đang đưa qua PR

- Nguồn triển khai cấu hình: nhánh `codex/vps-auto-deploy`, tách từ remote develop `6074e386673e8f4aa071ea52223874a0a63095a8` (CI push `51082515041` success). Worktree cô lập, không gom thay đổi chưa commit trong checkout chính.
- Đã cấu hình/xác minh Vercel project `testtap` nối GitHub `tranvanhuy13/TestTap`, Root Directory `frontend`, Production Branch `develop`, Vite/build `npm run build`/output `dist`. Không đổi domain hoặc giá trị gateway; Git deployments tự build frontend, không chờ toàn bộ GitHub CI.
- Đã tạo GitHub environment `production`, chỉ cho `develop`, vars `VPS_HOST`/`VPS_USER`, secrets `VPS_CI_SSH_KEY`/`VPS_KNOWN_HOSTS`. Không lưu giá trị secret trong tài liệu. GitHub connector chỉ có quyền đọc; dùng GitHub CLI tài khoản `tranvanhuy13` có quyền repo/workflow để cấu hình.
- SSH key CD riêng: public fingerprint `SHA256:BX4HKn9NqzuBEGznA88eSQq3XqxSm1mUMF2lMRTeIGU`; `restrict` và forced command tại `shared/ci-entrypoint.sh`. Test thật: lệnh `whoami` bị từ chối exit 64; deploy SHA cũ `cdcffb3…` bị từ chối exit 75. Host keys lấy từ known_hosts đã tin cậy, không dùng ssh-keyscan để tin host mới.
- Đã cài receiver vào VPS và tạo `current` trỏ release `cdcffb3` làm rollback ban đầu. Chưa chuyển API sang release CD mới. Workflow chưa có trên default branch nên auto backend chưa được coi hoạt động trước khi PR được merge.
- Workflow mới chỉ deploy sau CI push success của HEAD develop; manual run cũng cùng điều kiện. Giữ lock server, kiểm tra HEAD lại trước rollout, healthcheck, rollback App khi rollout/smoke lỗi. Không dùng GHCR hoặc quyền packages write.

## Kiểm chứng

- actionlint 1.7.12 (binary trong artifacts, SHA256 đối chiếu checksums release): hai workflow CI/CD không lỗi.
- Bash syntax và Python preflight syntax đạt. Windows chạy 3 smoke unit test, skip rõ 6 shell integration test.
- Container Linux Python 3.12 cô lập, không mount Docker socket: **9/9 test đạt**, gồm build failure, rollout failure, smoke failure/rollback, DB guard, stale SHA và health body/header.
- Trên VPS, Compose config và Caddy validate từ `compose.ci.yml` đạt; gateway thật 6 probe đạt. Các bước này không thay container API đang chạy.
- Còn chờ: CI remote trên HEAD PR, review/merge và lượt workflow_run backend đầu tiên; chưa nghiệm thu lỗi production bằng fault injection, chưa diễn tập rollback production hoặc kiểm chứng FE/BE update nguyên tử.

## Rà soát sau merge cũ

PR #35 đã merge tại `6074e38`; head remote `bcc22864fd52e2443d0fc29a4fcde3046983a3e8` khớp head PR, là ancestor develop và không có PR mở dùng head/base. Đã xóa remote `codex/feature/crawl-ocr` rồi đọc lại branches xác nhận không còn. Không xóa branch local/worktree công việc khác. Giữ `develop`, `main` và `codex/oracle-offhost-backup` ngoài phạm vi dọn này.

Chi tiết vận hành và bước kích hoạt sau merge: [deploy/vps/README.md](../../deploy/vps/README.md). Không tự merge để kích hoạt CD.
