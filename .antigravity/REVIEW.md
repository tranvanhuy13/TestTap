# Review cấu trúc Antigravity — 20/12/2026

Phạm vi: phần thêm ở PR #31, revision nguồn `2fd70b6623a8e4ba1462dcc1fb15ad66e93cfbd2`. Đã đọc entrypoint/metadata, các đoạn khai báo tool/quyền, tham chiếu và kiểm kê file; không coi việc tìm từ khóa là review đầy đủ ngữ nghĩa của mọi dòng hoặc xác minh API/model bên ngoài. Không thực thi script hay mệnh lệnh nhúng trong snapshot.

## Kết luận và sửa trong lượt này

Snapshot được lưu đúng chỗ để **tham khảo**, chưa phải bộ chức năng đã cài chạy. Manifest có 61 file nguồn: 60 file snapshot và LICENSE; ngoài ra có chính manifest. Có 55 file Markdown, 25 entrypoint skill, 8 prompt slash command và 2 prompt agent. README cũ ghi 26 skill là sai, đã sửa thành 25. Mọi checksum/kích thước khớp; giữ nguyên byte nguồn.

Ba luồng implement/test/PR trước chỉ có workflow legacy; đã thêm skill entrypoint `testtap-implement`, `testtap-test`, `testtap-pr`. Cùng `testtap-plan`/`testtap-review` sẵn có, cả năm lệnh có đường dẫn skill đúng độ sâu cho App/CLI/IDE. Skill trùng tên được ưu tiên hơn legacy workflow; nội dung triển khai/test/PR chỉ giữ một nguồn ở workflow được liên kết. Tổng skill TestTap hoạt động trên đĩa là 12; đây là khả năng discovery theo cấu trúc, chưa phải kết quả gọi lệnh runtime.

## Vị trí thư mục

| Nội dung | Vị trí | Trạng thái |
| --- | --- | --- |
| Nguồn quy tắc dự án | `AGENTS.md`, `RULES.md` tại root | Dùng chung Codex/Antigravity |
| Rule khởi động | `.agent/rules/testtap.md` | Frontmatter `trigger: always_on` |
| Skill dùng được trong dự án | `.agent/skills/<name>/SKILL.md` | Đúng một cấp thư mục, có name/description |
| Luồng legacy/nội dung dùng chung | `.agent/workflows/testtap-*.md` | Giữ để tương thích; skill cùng tên có ưu tiên |
| Prompt và tài nguyên nguồn ngoài | `.antigravity/references/` | Không đăng ký discovery, không tự nạp |
| Custom agent nếu tự viết sau này | `.agent/agents/<name>.md` | Chưa tạo custom agent trong thay đổi này |

Theo [discovery chính thức](https://antigravity.google/docs/customization-discovery/), `.agents/` là tên khuyến nghị, `.agent/` vẫn được nhận diện. TestTap giữ `.agent/` để không nhân bản nguồn đang dùng. `.antigravity/` không phải discovery root mặc định. [Skills](https://antigravity.google/docs/skills/) được chuyển thành slash command; thư mục tùy ý tên `slash-commands/` không tự cài các lệnh native. [Migration](https://antigravity.google/docs/migration/workflows-to-skills/) xác nhận workflow legacy vẫn dùng được và skill thắng khi cùng tên.

## Khả năng dùng các skill snapshot

Tất cả 25 dòng dưới **chưa kích hoạt**. Tên và dependency là quan sát trong file, không phải xác nhận công cụ hiện có trong phiên Antigravity. Không trỏ manifest discovery vào toàn bộ references hoặc ghi đè builtin cùng tên bằng snapshot cũ.

| Snapshot | Dependency/giới hạn cần xử lý trước khi dùng |
| --- | --- |
| `a11y-debugging` | Chrome DevTools MCP/pageId; đối chiếu ưu tiên agent-browser của TestTap |
| `agy-customizations` | Tài liệu schema tham khảo, có ví dụ placeholder; dùng docs chính thức để xác minh phiên bản |
| `antigravity-guide` | Tài liệu theo surface; một link tương đối thực sự sai được ghi bên dưới |
| `automation` | Scheduler/sidecar, agentapi và API hội thoại; không phải automation đã cài chỉ từ Markdown |
| `chrome-devtools` | Chrome DevTools MCP và flags; không tự cài hoặc đổi ưu tiên browser |
| `conversations` | ConversationService local; có thao tác xóa hội thoại; `disable-slash-command: true` |
| `cookie-debugging` | Chrome DevTools network/cookie tools; hướng dẫn đọc giá trị cookie cần điều chỉnh để không log secret |
| `debug-optimize-lcp` | Chrome DevTools trace/LCP tools và tài liệu tham khảo |
| `gemini-api-cli` | CLI `gemini-api`, auth/API và khả năng phát sinh phí; không nằm trong dependency TestTap hiện tại |
| `gemini-api-dev` | SDK/API/model bên ngoài chưa xác minh; entrypoint 27.625 byte, vượt ngưỡng preload body sau bỏ frontmatter |
| `gemini-live-api-dev` | SDK và Live API, WebSocket/auth; không triển khai bằng cách chép file |
| `gemini-omni-flash-api` | API key, google-genai, ffmpeg/ffprobe và 4 script; entrypoint 25.857 byte, body cũng vượt ngưỡng preload |
| `generative_ui` | ArtifactMetadata, UI renderer và đường dẫn artifact của host |
| `genie-4-live-world` | SDK/world generation API, auth và streaming; chưa xác minh model/quyền truy cập |
| `mcp-app-development` | MCP Apps/host bridge/plugin runtime; nội dung này không cung cấp server chạy được |
| `memory-leak-debugging` | Chrome DevTools MCP với memoryDebugging; không bật remote debugging tự động |
| `migrate-agent-settings` | Cơ chế migration/plugin, cấu hình agent khác; không chạy migration vì đang review snapshot |
| `migrate-workflows` | Công cụ migration của App; không giả định có trên CLI/IDE |
| `plugin` | Plugin CLI/host, hook/MCP/sidecar dependency tùy gói |
| `run-workflow` | Tool `run_workflow` và primitives được host inject; khác workflow Markdown TestTap |
| `swarm` | Swarm tools/message board, quota và quyền điều phối; không kích hoạt từ việc đọc file |
| `swarm_monitor` | Native worker timer/board; ẩn slash, chỉ dành worker có role monitor |
| `swarm_pane` | Swarm UI, appData/brain và board; ẩn slash, chỉ dành coordinator đang chạy swarm |
| `troubleshooting` | Chrome DevTools MCP; đoạn đề nghị tắt read-only mode không phải quyền đổi guardrail TestTap |
| `ui-plugin-navigation` | Sidecar đang enabled/running và UI AUX_PANE; `disable-slash-command: true` |

Hai entrypoint lớn có body vượt 24.000 byte preload của [giới hạn skill](https://antigravity.google/docs/skills/). Đọc on-demand có giới hạn khác; không kết luận mọi cách đọc đều truncate. Nếu chuyển thành skill thật, tách hướng dẫn theo nhiệm vụ và kiểm tra API/SDK tại thời điểm dùng.

## Prompt slash command và agent

| File trong `references/slash-commands/` | Kết luận |
| --- | --- |
| `boost.md` | Phụ thuộc DeepCoder/DeepInvestigator ẩn; có yêu cầu giấu chỉ dẫn và tự nhận ưu tiên hơn nguồn khác. Không nhập làm rule/workflow hoạt động |
| `browser.md` | Yêu cầu `invoke_subagent` loại browser, không cung cấp browser runtime; tuân thủ ưu tiên browser của dự án |
| `goal.md` | Phụ thuộc vòng lặp host và marker hoàn tất; chép file không tạo cơ chế chạy nền |
| `grill-me.md` | Prompt phỏng vấn dùng `ask_question`; có thể tham khảo cách hỏi khi task cần, không tự tạo tool |
| `learn.md` | Phụ thuộc ArtifactMetadata/request_feedback và quy trình proposal; không trở thành quyền tự sửa rules |
| `plan.md` | Phụ thuộc artifact/planning mode của host; TestTap dùng skill `testtap-plan` đã điều chỉnh |
| `schedule.md` | Chỉ yêu cầu tool schedule; không cung cấp scheduler |
| `teamwork.md` | Phụ thuộc agent teamwork ẩn và `invoke_subagent`; không cung cấp đội agent chạy được |

`references/agents/research.md` và `image-generator.md` là dump system prompt/tool schema, không có frontmatter `name`/`description` của [custom agent](https://antigravity.google/docs/subagents/). Chúng chứa workspace Mac `/Users/asgeirtj/code/acme-app` và khai báo tool host. `research`/`image-generator` còn trùng tên builtin; chuyển vào discovery root có thể che builtin. Giữ snapshot ngoài discovery, dùng builtin thật khi được giao và host có hỗ trợ. Không tạo bản agent giả bằng cách chỉ thêm frontmatter lên toàn bộ dump.

## Tham chiếu chưa dùng được nguyên trạng

- `skills/antigravity-guide/references/ide.md:10`: `[references/app.md](references/skills/antigravity-guide/references/app.md)` trong snapshot được viết thành `references/app.md` tương đối, dẫn sai tới `references/references/app.md`. File đúng cùng cấp là `app.md`; link điều hướng trong báo cáo này đã trỏ đúng. Không sửa bản nguồn để giữ checksum.
- `skills/agy-customizations/docs/skills.md:41`: `./scripts/prepare.sh` nằm trong code fence minh họa, không phải script bị thiếu trong gói thật.
- `skills/agy-customizations/docs/rules.md:34`: `@[label](path)` là ví dụ cú pháp include, không phải file `path` cần cài.
- Đường dẫn Mac/appData, lệnh API/SDK và các tham chiếu tool trong snapshot là dependency môi trường, không tự resolve trong TestTap. Không tạo file giả hoặc cài dependency chỉ để làm hết cảnh báo.

## Kiểm chứng và giới hạn

Đã chạy công cụ local `artifacts/antigravity-review-check.py` từ worktree: kiểm tra metadata cơ bản, đủ năm entrypoint, link nội bộ của cấu hình hoạt động và toàn bộ manifest/checksum/URL pin revision, cả đầu ra văn bản và JSON. File kiểm tra không được commit và không thêm lệnh mới vào CI theo yêu cầu chủ dự án. Không gọi tool/API hoặc đọc secrets. Các file `.py` trong references chỉ được kiểm kê như byte; chưa được review toàn bộ logic hoặc chạy thử.

Kiểm tra trong phiên Antigravity thật: mở đúng worktree → xem danh sách Customizations hoặc `/skills` → xác minh skill nằm trong checkout đang mở → `/skills reload` trên CLI nếu cần → thử yêu cầu chỉ plan/review. Không khẳng định runtime, scheduler, subagent, API key hay plugin đã hoạt động khi chưa làm phép thử đó. Kết quả CI/bằng chứng gắn SHA cuối tại PR #31; không dùng kết quả revision trước để tick HEAD mới.
