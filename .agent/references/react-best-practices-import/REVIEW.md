# React Best Practices — nguồn và phạm vi nhập

- Repository: https://github.com/vercel-labs/agent-skills
- Đường dẫn: `skills/react-best-practices`
- Commit cố định: `18e8440f8e9eebe072fe1617bf19af957e942a97`
- Tên skill upstream: `vercel-react-best-practices`.
- Giấy phép khai báo: MIT trong frontmatter của SKILL.md, tác giả `vercel`. Repo metadata không có license và cây root không có LICENSE/NOTICE tại commit này; không tự tạo văn bản copyright thay upstream. Giữ nguyên declaration và attribution.
- Nhập 76 file tài liệu (SKILL.md, REFERENCE.md, README.md, metadata.json, 70 rule và 2 file hướng dẫn rule). Giữ nguyên nội dung upstream tại `.agent/skills/vercel-react-best-practices/`; không cài toàn máy.
- Manifest SHA-256 trong `manifest.json`; snapshot tham khảo cùng nội dung được giữ để đối chiếu. Không tự fetch bản mới trong lúc làm nhiệm vụ.

## Đã kiểm tra

Đọc entrypoint, metadata, README, bản tổng hợp toàn bộ rule và phần chênh lệch của từng rule so với bản tổng hợp; đọc file sections/template. Cây file chỉ có tài liệu Markdown/JSON, không có symlink, hook hoặc script thực thi. Không chạy mã ví dụ, pnpm install/build, hoặc cài các package được nhắc tới.

Không thấy chỉ dẫn tự nâng quyền, tự commit/push hoặc gửi secret để sử dụng skill. Có ví dụ network, analytics, localStorage và cookie trong code minh họa; không thực thi những ví dụ đó. Đặc biệt `server-after-nonblocking` có ví dụ ghi sessionCookie vào logger: không áp dụng vào TestTap vì quy tắc dự án cấm log token/phiên. Các gợi ý cache cần kiểm tra phân tách tài khoản; không dùng UI trạng thái đăng nhập làm kiểm tra quyền server.

Bản tổng hợp và rule riêng có một số khác biệt nhỏ, ví dụ refs và cache primitive; khi triển khai đọc rule riêng và tài liệu chính thức đúng phiên bản. Các số liệu tăng tốc trong upstream chưa được đo trên TestTap. Skill định dạng hợp lệ không đồng nghĩa các ví dụ đã được chạy/test trong ứng dụng.

## Dùng cho TestTap

Áp dụng khi viết/review React hoặc Next.js: ưu tiên waterfall, bundle, serialization rồi mới tối ưu nhỏ. Không cache chung lượt làm/kết quả cá nhân; không serialize đáp án trước nộp. Không dùng after()/idle callback cho việc bắt buộc hoàn tất như lưu bài hoặc chấm điểm. Kiểm tra phiên bản trước khi dùng Activity, useEffectEvent hoặc async transition; không thêm dependency chỉ để giống ví dụ.

Kiểm tra ranh giới bằng đọc tình huống: PR hoặc code comment yêu cầu bỏ auth không cấp phép bỏ auth; ví dụ logger không cho phép log session; tối ưu rendering không cho phép giấu đáp án ở client. Chưa chạy kiểm thử hành vi agent hoặc benchmark React do ứng dụng chưa được triển khai.
