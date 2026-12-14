# Quy ước nhãn PR

Mỗi PR có đúng một `type`, một `risk`, một `priority` và ít nhất một `area`. Nhãn phản ánh diff cuối và tác động thực tế, không suy ra chỉ từ tên nhánh. Agent đọc lại nhãn và CI trên HEAD mới nhất sau khi cập nhật PR.

| Nhóm | Giá trị | Cách chọn |
| --- | --- | --- |
| type | feat, fix, refactor, ci, docs, test, chore, perf | Chọn mục đích chính. Refactor thay cấu trúc mà không đổi hành vi; ci thay pipeline kiểm tra; chore là bảo trì còn lại. |
| risk | low, medium, high | Low: thay đổi cô lập, dễ hoàn tác, không ảnh hưởng dữ liệu thật/quyền/chấm điểm production. Medium: đổi logic sản phẩm, dependency hoặc tích hợp cần kiểm tra hồi quy. High: auth/quyền, điểm production, migration phá vỡ, dữ liệu hoặc workflow có quyền ghi/secrets. |
| area | frontend, backend, worker, database, contracts, ci, infra, docs, skills, test | Chọn tất cả thành phần thực sự bị tác động. Thư mục trống hoặc tài liệu đề xuất DB chưa phải thay đổi logic backend/DB. |
| priority | p0, p1, p2, p3 | P0: sự cố nghiêm trọng cần xử lý ngay. P1: chặn công việc quan trọng hoặc mốc đã chốt. P2: công việc bình thường, mặc định khi chưa có yêu cầu ưu tiên. P3: cải tiến có thể hoãn. |

Tên nhãn đầy đủ có khoảng trắng sau dấu hai chấm, ví dụ `type: feat`, `risk: low`, `area: frontend`, `priority: p2`. Không gán nhiều type/risk/priority để mô tả mọi commit; dùng mô tả PR giải thích phần phụ. Rủi ro cao không tự động có ưu tiên cao và ngược lại.

Danh mục màu và mô tả nằm tại [pr-labels.json](../../.github/pr-labels.json). Khi thay phân loại, chỉ bỏ nhãn cũ thuộc các nhóm được giao; giữ nhãn thủ công khác. Nhãn GitHub mặc định vẫn tồn tại ở cấp repo; hai nhãn tổng quát do agent gán trước đây trên PR #1/#2 được thay bằng bộ chi tiết này.

## Hai PR hiện tại

- PR #1: `type: ci`, `risk: low`, `area: ci`, `area: infra`, `area: docs`, `area: skills`, `priority: p2`. Workflow chỉ có quyền đọc; yêu cầu MySQL chưa triển khai, không có migration hay sửa dữ liệu thật.
- PR #2: `type: feat`, `risk: low`, `area: frontend`, `area: docs`, `area: test`, `priority: p2`. FE và API mẫu cục bộ chưa dùng tài khoản hoặc dữ liệu production.

Gán nhãn hiện do agent thực hiện theo skill khi tạo/cập nhật PR; chưa có auto-labeler cho PR tạo ngoài luồng này.
