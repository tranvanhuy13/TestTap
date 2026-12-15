# Frontend desktop cơ bản

React + TypeScript + Vite, CSS theo token, icon lucide-react và React Router. Không có framework/backend Node trong kiến trúc production; mock API Node chỉ phục vụ dev/preview cục bộ. `backend/` dành cho Python, `worker/` dành cho crawl/PDF Python.

Backend FastAPI đã có adapter SQLAlchemy/MySQL; xem `backend/README.md`. Frontend chỉ gọi HTTP API; không kết nối trực tiếp database hay chứa thông tin truy cập MySQL.

## Các route

| Route | Mục đích |
| --- | --- |
| `/` | Tìm/lọc theo loại nội dung, thời lượng, sắp xếp và bắt đầu làm ngay |
| `/exams/:id` | Thông tin và thời lượng bài, nút bắt đầu |
| `/attempts/:id` | Đoạn đọc, câu hỏi, đồng hồ, lưu lựa chọn, đánh dấu và nộp |
| `/results/:id` | Tổng kết, lọc đúng/sai/trống, đối chiếu lời giải, lưu cục bộ |
| `/history` | Bảng lịch sử đã lưu trên trình duyệt; có tìm kiếm và xóa sau xác nhận |
| `/progress` | Tỷ lệ đúng gộp, thời gian và biểu đồ các bài đã lưu |

## Ranh giới dữ liệu

`src/lib/api.ts` gọi FastAPI qua Vite proxy cùng origin, gửi cookie phiên và giữ mã HTTP cho lỗi nghiệp vụ. `npm run dev` / `npm run preview` mặc định trỏ `http://127.0.0.1:8000`; `TESTTAP_API_URL` đổi địa chỉ. `TESTTAP_API_MODE=mock` là chế độ mô phỏng tường minh, không tự fallback khi backend không chạy. Backend chạy riêng theo `backend/README.md`. Các type câu hỏi trước nộp và kết quả sau nộp tách trong `src/types.ts`. Không import `contracts/examples` có đáp án hoặc `mock/fixtures.mjs` vào `src/`.

API mẫu quản lý phiên qua cookie HttpOnly, chỉ bind 127.0.0.1, kiểm tra quyền từng lượt, validate lựa chọn và chặn xem đáp án trước nộp. Submit lặp trả cùng kết quả. Đồng hồ FE là chỉ báo; API quyết định hết hạn. Chưa có background worker đóng lượt, DB hoặc API xác thực production. API mock mất dữ liệu RAM khi restart.

Luồng thư viện → tạo lượt → lưu đáp án → nộp → kết quả dùng Python API. Reload giữ đáp án nhờ database và cookie; serverNow giúp đồng hồ không phụ thuộc đồng hồ hệ thống client, server vẫn quyết định thời hạn. Nộp chờ request lưu đang chạy; nhận 409 khi lưu sẽ mở kết quả đã kết thúc. Thang điểm server hiển thị khi có `score`. Bộ lọc môn lấy từ danh sách đề, chưa có năm trong contract.

Nút “Đăng nhập” thông báo chưa có tài khoản. “Lưu kết quả” mở modal ghi rõ bản demo chỉ lưu trên trình duyệt. Không giả lập Google thành công; không coi localStorage là kiểm soát quyền cho dữ liệu người dùng thật. Lịch sử/tiến bộ vẫn là dữ liệu thiết bị do người dùng chọn lưu; chưa có API tài khoản. Không tự ghép lượt khách vào tài khoản theo REQUIREMENTS.md.

## Thiết kế tham chiếu

[Figma PC v2](https://www.figma.com/design/NbBO6ExwHbxnwh3md32KMW?node-id=17-159). Phiên plugin bị giới hạn Starter, không lấy được design context/ảnh mới khi triển khai. Bố cục dựa trên script tạo PC v2 đã lưu và các token gốc: Inter, brand #0b6b50, nền #f6f8f6; sidebar/lưới ba cột, workspace thi ba vùng, lịch sử bảng. Không tuyên bố so khớp pixel hoàn toàn với Figma. CSS sửa tình trạng bảng số câu tràn ở cột hẹp bằng grid tự co.

Font Inter tải qua Google Fonts với system-font fallback; nếu dùng trong môi trường không có mạng có thể self-host font sau khi kiểm tra license/nguồn. Không phụ thuộc ảnh/URL asset tạm Figma.

## Kiểm tra

`npm run build` chạy strict TypeScript và Vite production build. `npm test` kiểm tra mock API: response không lộ đáp án, cô lập phiên khách, đáp án không hợp lệ, nộp lặp, không sửa sau nộp, hết giờ. Browser QA theo agent-browser và lưu ảnh trong `artifacts/` (không đưa dữ liệu runtime vào Git). PR UI phải có ảnh minh chứng từ bản chạy thật theo RULES.md.
