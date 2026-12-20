# Bằng chứng quyền admin crawl

Ngày 20/12/2026, nguồn `develop` tại `bba1133`, nhánh `codex/admin-crawl-access`. SHA mã được kiểm tra sẽ được ghi trong DOCX bàn giao và mô tả PR sau commit. Không có credentials hay dữ liệu tài khoản thật trong các ảnh.

## Kiểm tra đã chạy

- Build/typecheck frontend đạt; API demo 1/1 và proxy 4/4 đạt.
- Backend SQLite: 57 ca, 53 đạt và 4 ca cần MySQL được skip. Backend MySQL QA local: 57/57 đạt, không skip. Các ca mới kiểm tra role Gmail chính xác/alias, email cập nhật theo Google sub, quyền từng API/trang HTML, từ chối khóa cũ/header giả mạo, hết phiên, thu hồi allowlist, Origin và giữ nguyên schema form/quy trình worker.
- `scripts/admin_ui_acceptance.py` tại lượt ban đầu: 9 nhóm đạt với **API fixture tổng hợp**, không tạo phiên đăng nhập, không ghi DB và không chụp ảnh. Kiểm tra guest/user/admin có/không có link ở header/menu, 1440×1000/1280×900/390×844 không tràn ngang, form không còn khóa, chuyển chế độ ingest, payload discovery, lỗi/thử lại và hết phiên ẩn workspace/dữ liệu và quay lại Crawl. Đã so sánh mã với develop: LoginPanel và markup trang đăng nhập khách giữ nguyên; không thiết kế lại UI đăng nhập theo chỉ dẫn mới của chủ dự án. Fixture không chứng minh Google thật hoặc quyền backend.
- Kiểm tra chính sách OCI 6/6 đạt và Compose App config với env mẫu hợp lệ; không apply/deploy hay mở mạng admin.
- Ảnh bên dưới chụp bằng agent-browser 0.45.0 từ React/FastAPI/MySQL QA chạy thật tại cổng 5174/8104, trong phiên browser khách riêng. Không chạy worker crawl/chốt bài hoặc đăng nhập Google trong lượt chụp ảnh. Server QA riêng được dừng sau kiểm tra; server local chính không bị dừng.

## Ảnh ứng dụng chạy thật

### Nút Crawl dành cho admin — UI fixture được chủ dự án cho phép

Sau khi Google từ chối Chrome tự động, chủ dự án đã yêu cầu tạm bỏ qua Google OAuth cho bài test này. Vì vậy bộ ảnh dưới chụp từ frontend/HTML thực tế của ứng dụng với **API fixture tổng hợp** trên loopback. Không tạo phiên đăng nhập thật, không ghi MySQL, không dùng mật khẩu/token và không tắt bảo vệ API sản phẩm. Tài khoản `QA fixture`/`qa@example.test` là dữ liệu tổng hợp; không thay cho tài khoản Google thật.

Đã chạy `python scripts/admin_ui_acceptance.py --screenshots`: **10 nhóm đạt**, bao gồm bấm liên kết trong menu tài khoản và header để mở workspace, các trạng thái guest/user/admin, 1440/1280/390 px, form, payload, retry và expiry. [Kết quả fixture](fixture-results.json). CI cũng chạy chế độ này và lưu ảnh artifact. Chỉ fixture thay dòng trạng thái Google bằng nhãn TEST UI để ảnh không ngụ ý đã đăng nhập OAuth; mã UI sản phẩm/đăng nhập giữ nguyên.

**Menu tài khoản admin có nút Crawl**, crop `dialog[open]` 540×388 từ viewport 1440×1000:

![Nút Crawl trong menu — UI fixture](admin-account-fixture.png)

**Thanh điều hướng admin desktop**, 1440×1000:

![Nút Crawl ở header — UI fixture](admin-nav-desktop-fixture.png)

**Trang sau khi bấm nút Crawl**, viewport 1440×1000, ảnh toàn trang 1440×1266. Giữ phần tạo tác vụ, không có ô khóa:

![Trang Crawl sau điều hướng — UI fixture](crawl-desktop-fixture.png)

**Mobile**: header 390×844 và trang tạo tác vụ toàn trang 390×1484:

![Nút Crawl mobile — UI fixture](admin-nav-mobile-fixture.png)

![Form Crawl mobile — UI fixture](crawl-mobile-fixture.png)

### Modal đăng nhập Google hiện có

Bổ sung theo yêu cầu review PR #29: đây là modal **Đăng ký / Đăng nhập** đang dùng trong ứng dụng, không phải trang chặn truy cập admin. Chụp từ mã ứng dụng tại `23652c2`, FastAPI/MySQL thật và React dev tại cổng QA 5174/8104, agent-browser 0.45.0, viewport 1440×1000; ảnh crop theo phần tử `dialog[open]` 540×484. Không sửa giao diện đăng nhập để tạo ảnh.

![Modal đăng nhập Google hiện có](google-login-modal.png)

### Kiểm tra chặn quyền (bằng chứng bổ sung)

Hai ảnh dưới chỉ minh chứng khách bị chặn khi truy cập trực tiếp `/admin/crawl`, không phải UI đăng nhập Google và không chứng minh nút Crawl cho admin. Phần này được tách riêng để tránh hiểu nhầm.

Trang admin từ chối khách, HTTP 401, viewport 1440×1000:

![Khách bị chặn trên desktop](guest-denied-desktop.png)

Trang admin từ chối khách, viewport 390×844:

![Khách bị chặn trên mobile](guest-denied-mobile.png)

Thư viện khách vẫn mở, không có nút Crawl, viewport 390×844. Nội dung đề trong DB là fixture tự biên soạn, không phải đề thu thập:

![Thư viện khách](guest-library-mobile.png)

## Phạm vi chưa nghiệm thu

- Theo lựa chọn mới của chủ dự án, **bỏ Google OAuth thật trong bài test UI này**. Các ảnh nút/menu/Crawl phía trên chỉ là fixture được ghi nhãn, không xác nhận phiên Google admin thật. Xác minh Google/admin thật vẫn là công việc riêng trước nghiệm thu vận hành; API sản phẩm tiếp tục bắt buộc quyền server như test MySQL đã kiểm tra.
- Figma MCP Starter hết hạn mức. Chủ dự án cho phép làm mã/PR trước, cập nhật trực tiếp [TestTap — Giao diện MVP](https://www.figma.com/design/NbBO6ExwHbxnwh3md32KMW) sau. [SVG tham khảo](../../../design/admin-crawl/README.md) không phải canvas Figma hoặc bằng chứng runtime.
- Không crawl PDF thật, không deploy/mở admin public. Worker và quy trình duyệt/xuất bản giữ nguyên. Các server/browser QA riêng đã dừng; server local chính không bị tác động.

## Rà soát sau merge

PR #17 đã merged; SHA nguồn `613999d53a8f17f76e88a4e150f2b9f4e1f3a056` không đổi, là ancestor của `develop` tại `bba1133`; không có PR mở dùng nguồn làm head/base. Đã xóa đúng remote `codex/account-statistics` bằng lease và đọc lại remote xác nhận không còn. Giữ local vì worktree `artifacts/account-statistics` đang dùng. Nhánh backup `codex/oracle-offhost-backup` giữ nguyên vì có commit mới/chưa tích hợp và worktree khác đang dùng. Không tự merge PR mới.
