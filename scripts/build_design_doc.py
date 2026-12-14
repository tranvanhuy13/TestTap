from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs' / 'design'
ASSETS = OUT / '_build'
ASSETS.mkdir(parents=True, exist_ok=True)
FONT = 'C:/Windows/Fonts/times.ttf'

def diagram(name, boxes, arrows, size=(1500, 950)):
    im = Image.new('RGB', size, 'white')
    dr = ImageDraw.Draw(im)
    ft = ImageFont.truetype(FONT, 29)
    for a, b in arrows:
        dr.line([a, b], fill='#51616C', width=4)
        import math
        t = math.atan2(b[1]-a[1], b[0]-a[0])
        dr.polygon([b, (b[0]-18*math.cos(t-.5),b[1]-18*math.sin(t-.5)),(b[0]-18*math.cos(t+.5),b[1]-18*math.sin(t+.5))], fill='#51616C')
    for rect, text in boxes:
        dr.rounded_rectangle(rect, radius=12, fill='#F0F5F8', outline='#546F83', width=3)
        x1,y1,x2,y2 = rect
        dr.multiline_text(((x1+x2)/2,(y1+y2)/2), text, font=ft, fill='#142D40', anchor='mm', align='center', spacing=10)
    path=ASSETS/name
    im.save(path)
    return path

arch=diagram('architecture.png',[
 ((430,25,1070,125),'KHÁCH / NGƯỜI CÓ TÀI KHOẢN'),
 ((250,200,1250,340),'WEB NEXT.JS\nThư viện đề → Chi tiết → Làm bài → Kết quả\nTài khoản: lịch sử và thống kê'),
 ((250,420,1250,580),'API FASTAPI\nDanh mục đề • Phiên làm bài • Chấm điểm\nXác thực • Lịch sử • Kiểm tra quyền'),
 ((80,700,690,850),'POSTGRESQL\nPhiên bản đề, đáp án, lượt làm, user'),
 ((820,700,1420,850),'KHO FILE\nPDF gốc riêng tư, ảnh đề được phép'),
], [((750,125),(750,200)),((750,340),(750,420)),((500,580),(380,700)),((1000,580),(1120,700))], (1500,900))
pipeline=diagram('pipeline.png',[
 ((50,40,690,160),'Nguồn được phép → Crawl có kiểm soát'),
 ((810,40,1450,160),'Lưu PDF gốc, URL, checksum'),
 ((810,260,1450,400),'PDF text → Trích xuất\nPDF scan → OCR (giai đoạn sau)'),
 ((50,260,690,400),'JSON nội bộ\nCâu hỏi, lựa chọn, đáp án, ảnh, mã đề'),
 ((50,510,690,650),'Validate cấu trúc và đáp án\nLỗi → giữ lại để sửa'),
 ((810,510,1450,650),'Người phụ trách đối chiếu PDF\nChưa đạt → sửa và kiểm tra lại'),
 ((430,760,1070,890),'Xuất bản phiên bản đề bất biến\nWebsite chỉ nhận đề đã duyệt'),
], [((690,100),(810,100)),((1130,160),(1130,260)),((810,330),(690,330)),((370,400),(370,510)),((690,580),(810,580)),((1130,650),(1000,760))])
wire=diagram('exam-wireframe.png',[
 ((30,25,1470,105),'TestTap     Thư viện đề     Lịch sử     Thống kê     Tài khoản'),
 ((30,145,1020,260),'ĐỀ THI THỬ TOÁN — MÃ ĐỀ 001\nThi thử toàn đề / Luyện tập theo phần'),
 ((30,300,1020,530),'Câu 1. Nội dung câu hỏi, công thức, hình ảnh\nA. Lựa chọn     B. Lựa chọn\nC. Lựa chọn     D. Lựa chọn'),
 ((30,570,1020,800),'Câu 2. Nội dung câu hỏi tiếp theo\nChọn đáp án • Đánh dấu xem lại'),
 ((1070,145,1470,370),'Thời gian còn lại\n45:00\nĐã trả lời: 12/40'),
 ((1070,410,1470,660),'Bảng số câu\n1  2  3  4  5\n6  7  8  9  10\nTrạng thái có nhãn rõ'),
 ((1070,710,1470,800),'NỘP BÀI'),
], [], (1500,850))

doc=Document()
sec=doc.sections[0]
sec.page_width=Inches(8.5); sec.page_height=Inches(11)
sec.top_margin=sec.bottom_margin=sec.left_margin=sec.right_margin=Inches(1)
for st in doc.styles:
    if st.type in (1,2):
        st.font.name='Times New Roman'
        st.font.color.rgb=RGBColor(0,0,0)
        rpr=st.element.get_or_add_rPr()
        fonts=rpr.find(qn('w:rFonts'))
        if fonts is not None:
            for key in list(fonts.attrib):
                if key.endswith('Theme'): del fonts.attrib[key]
            fonts.set(qn('w:eastAsia'),'Times New Roman')
normal=doc.styles['Normal']
normal.font.size=Pt(12)
normal.paragraph_format.line_spacing=1.1
normal.paragraph_format.space_after=Pt(6)
for nm,sz in [('Title',19),('Heading 1',15),('Heading 2',13)]:
    st=doc.styles[nm]; st.font.size=Pt(sz); st.font.bold=True
    st.paragraph_format.keep_with_next=True
    st.paragraph_format.space_before=Pt(12); st.paragraph_format.space_after=Pt(6)
for b in doc.styles['Title'].element.xpath('./w:pPr/w:pBdr/w:bottom'): b.set(qn('w:val'),'nil')
footer=sec.footer.paragraphs[0]
footer.alignment=2
field=OxmlElement('w:fldSimple'); field.set(qn('w:instr'),'PAGE'); footer._p.append(field)

def p(t,style=None): return doc.add_paragraph(t,style)
def h(t): doc.add_heading(t,1)
def bullet(t): p(t,'List Bullet')
def page(): doc.add_page_break()
def pic(path,caption):
    doc.add_picture(str(path),width=Inches(6.45))
    cp=p(caption); cp.paragraph_format.space_after=Pt(8)
    for r in cp.runs: r.font.size=Pt(10)
def table(headers, rows, widths=None):
    t=doc.add_table(rows=1, cols=len(headers)); t.autofit=False
    if widths:
        for col,w in zip(t.columns,widths): col.width=Inches(w)
    for c,txt in zip(t.rows[0].cells,headers): c.text=txt
    repeat=OxmlElement('w:tblHeader'); t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for row in rows:
        for c,txt in zip(t.add_row().cells,row): c.text=txt
    for i,row in enumerate(t.rows):
        for c in row.cells:
            c.vertical_alignment=0
            tcpr=c._tc.get_or_add_tcPr()
            borders=OxmlElement('w:tcBorders')
            for edge in ('top','left','bottom','right'):
                e=OxmlElement('w:'+edge); e.set(qn('w:val'),'single'); e.set(qn('w:sz'),'4');e.set(qn('w:color'),'D9D9D9');borders.append(e)
            tcpr.append(borders)
            if i==0:
                sh=OxmlElement('w:shd'); sh.set(qn('w:fill'),'E8EDF1'); tcpr.append(sh)
            for par in c.paragraphs:
                par.paragraph_format.space_after=Pt(5)
                for r in par.runs: r.font.size=Pt(11); r.bold=(i==0)
    return t
def link(label,url):
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    par=doc.add_paragraph(); el=OxmlElement('w:hyperlink');el.set(qn('r:id'),par.part.relate_to(url,RT.HYPERLINK,is_external=True))
    r=OxmlElement('w:r');pr=OxmlElement('w:rPr'); co=OxmlElement('w:color');co.set(qn('w:val'),'245B85');pr.append(co);r.append(pr);tx=OxmlElement('w:t');tx.text=label;r.append(tx);el.append(r);par._p.append(el)

doc.add_heading('TestTap — Thiết kế hệ thống',0)
p('Bản đề xuất để duyệt trước triển khai, phiên bản 0.2, ngày 14/12/2026.')
p('TestTap là website luyện thi THPT: người dùng chọn đề, làm bài và xem kết quả ngay mà không cần đăng nhập. Người có tài khoản được lưu lịch sử và xem thống kê cá nhân. Thiết kế tổ chức thư viện đề và trang chi tiết tham khảo Study4, còn nội dung, nhận diện và quy trình dữ liệu được thiết kế riêng cho TestTap.')
h('1. Mục tiêu và phạm vi')
table(['Trong MVP','Mở rộng sau'],[
 ('Thư viện đề, tìm kiếm và lọc môn/năm; chi tiết đề; thi thử toàn đề.','Luyện tập chọn phần và thời gian tùy chỉnh.'),
 ('Trắc nghiệm một đáp án đúng; chấm điểm phía server.','Đúng/sai và trả lời ngắn với schema, quy tắc chấm riêng.'),
 ('PDF text → JSON → kiểm định → xuất bản.','OCR bản scan và hỗ trợ công thức phức tạp hơn.'),
 ('Đăng nhập, lịch sử và thống kê cơ bản.','Sổ câu sai, đề yêu thích, thảo luận, gợi ý luyện tập.')
],[3.25,3.25])
h('2. Cơ sở tham khảo Study4')
p('Quan sát công khai: thư viện đề phân loại theo kỳ thi/môn, có tìm kiếm, thẻ đề hiển thị thời lượng, số câu và nhãn. Trang chi tiết có các tab thông tin, luyện tập và làm full test; phần luyện tập cho chọn phần và thời gian.')
link('Study4 — Thư viện đề thi', 'https://study4.com/tests/')
link('Study4 — Trang chi tiết đề được tham khảo','https://study4.com/tests/7040/ielts-collection-4-listening-test-1/')
p('Chỉ khảo sát các trang công khai, chưa xác minh màn hình kết quả hoặc dashboard sau đăng nhập. Kiến trúc backend và màn hình thi dưới đây là đề xuất TestTap, không phải mô tả hệ thống nội bộ Study4. Không sao chép logo, tài sản hoặc đề thi của Study4.')

page(); h('3. Cấu trúc màn hình và điều hướng')
p('Trang chủ mở trực tiếp thư viện đề. Thanh điều hướng gồm Thư viện đề, Lịch sử, Thống kê và Đăng nhập/Tài khoản. Khách truy cập lịch sử/thống kê được mời đăng nhập; đường làm bài vẫn mở.')
table(['Màn hình','Nội dung và hành động chính'],[
 ('Thư viện đề','Tìm theo tên; lọc môn, năm, nguồn; phân trang. Thẻ đề có tên, thời lượng, số câu, nguồn và nút Làm đề ngay/Chi tiết.'),
 ('Chi tiết đề','Tên, môn, năm, mã đề, thời lượng và nguồn. Tab Thông tin và Thi thử toàn đề trong MVP. Luyện tập theo phần ở giai đoạn mở rộng.'),
 ('Làm bài','Câu hỏi và lựa chọn; bảng số câu; đồng hồ; đánh dấu xem lại; xác nhận trước nộp khi còn câu trống.'),
 ('Kết quả','Điểm, đúng/sai/chưa trả lời, thời gian; xem từng câu, lựa chọn đã chọn và đáp án. Lời giải chỉ hiện khi đã có nội dung được duyệt.'),
 ('Lịch sử cá nhân','Danh sách lượt làm theo môn, ngày, điểm; mở lại đúng phiên bản đề đã làm.'),
 ('Thống kê cá nhân','Số bài đã nộp, điểm trung bình theo môn/thang điểm, diễn biến theo thời gian. Không gộp điểm khác thang mà chưa chuẩn hóa.')
],[1.35,5.15])
h('Nguyên tắc giao diện')
bullet('Bố cục sáng, dễ đọc, dùng màu nhấn nhất quán và khoảng cách rõ ràng. Ưu tiên câu hỏi, công thức và vùng bấm đáp án.')
bullet('Desktop: danh sách đề dạng lưới, màn hình thi hai cột. Mobile: một cột; đồng hồ gọn và bảng số câu mở bằng nút riêng.')
bullet('Có focus bàn phím, nhãn control, trạng thái không chỉ dựa vào màu và vùng bấm khoảng 44×44 CSS px. Không để thanh cố định che câu hỏi.')
bullet('Đề thiếu lời giải vẫn cho xem đáp án đã duyệt; không tạo lời giải hoặc số lượt làm giả để lấp giao diện.')

page(); h('4. Phác thảo màn hình làm bài')
pic(wire,'Hình 1. Wireframe đề xuất TestTap trên desktop; số câu và thời gian chỉ minh họa.')
h('Luồng thi thử toàn đề')
p('Thư viện → Làm đề ngay → server tạo lượt làm và hạn nộp → trả lời → nộp/hết giờ → server chấm → kết quả. Trang chi tiết là lựa chọn bổ sung, không là bước bắt buộc trước khi làm bài.')
bullet('Chưa nộp: response không chứa đáp án đúng hoặc lời giải. Khi đang thi, có thông báo rõ về trạng thái đồng bộ câu trả lời.')
bullet('Hết giờ: server đóng lượt và chấm từ câu trả lời đã lưu, kể cả khi tab đóng. Đề xuất tự lưu câu trả lời phía server; chính sách tiếp tục bài sau tải lại cần chủ dự án chốt.')
bullet('Nộp lặp trả lại cùng một kết quả, không tạo thêm lượt hoặc lịch sử. Giao diện báo kết quả nộp thất bại và cho kiểm tra lại trạng thái.')
bullet('Khách xem kết quả trong phiên, không cam kết lịch sử lâu dài. MVP không tự ghép bài đã làm trước đăng nhập vào tài khoản.')
h('Luyện tập theo phần — mở rộng')
p('Cho chọn phần/chủ đề và thời gian riêng khi dữ liệu đã gắn nhãn chính xác. Tách thống kê luyện tập khỏi thi thử toàn đề để so sánh kết quả có ý nghĩa; chưa mở chức năng này trong MVP đầu tiên.')

page(); h('5. Kiến trúc hệ thống')
pic(arch,'Hình 2. Kiến trúc MVP đề xuất; chưa chốt nhà cung cấp đăng nhập và nơi triển khai.')
table(['Thành phần','Trách nhiệm'],[
 ('Next.js + TypeScript','Hiển thị thư viện, đề, câu trả lời, kết quả và tài khoản; không quyết định điểm hoặc thời hạn hợp lệ.'),
 ('FastAPI','Kiểm tra quyền, phiên khách, lượt làm, deadline, chấm điểm và thống kê. Cấp dữ liệu công khai khác dữ liệu nội bộ.'),
 ('Worker Python','Crawl, trích xuất, chuẩn hóa và validate ngoài request thi. MVP chạy bằng lệnh; thêm hàng đợi khi cần.'),
 ('PostgreSQL và kho file','DB lưu dữ liệu nghiệp vụ. PDF gốc/JSON đáp án nằm riêng tư; chỉ tài nguyên câu hỏi đã duyệt được cấp cho web.')
],[1.7,4.8])
p('Worker nhập dữ liệu qua quy trình nội bộ có kiểm soát. Cả worker và API dùng contract trong contracts/; không cho crawler ghi thẳng thành đề công khai.')

page(); h('6. Pipeline dữ liệu đề thi')
pic(pipeline,'Hình 3. Pipeline đề thi; các nhánh lỗi không được tự chuyển sang xuất bản.')
bullet('Lưu nguồn, thời điểm tải, checksum, mã đề, trang gốc và phiên bản parser. Chống trùng và chạy lại không nhân đôi đề.')
bullet('JSON nội bộ chứa đáp án; schema công khai chỉ có phần cần làm bài. Thiếu đáp án, sai mã đề, thiếu lựa chọn hoặc số câu không khớp phải chặn xuất bản.')
bullet('Ảnh, bảng và công thức không đọc được phải đánh dấu để sửa; đối chiếu trực quan PDF trước duyệt. Không suy đoán đáp án.')
bullet('Nguồn crawl phải được phép sử dụng; có timeout, retry giới hạn và giới hạn tốc độ. Không vượt đăng nhập hoặc cơ chế kiểm soát truy cập.')
bullet('Trạng thái: discovered → downloaded → extracted → normalized → needs_review → published; lỗi lưu failed cùng lý do và có thể thử lại có kiểm soát.')

page(); h('7. Dữ liệu, API và kiểm thử')
table(['Nhóm dữ liệu','Vai trò và quan hệ'],[
 ('User, Session','Tài khoản hoặc phiên khách; quyền sở hữu lượt làm được xác minh phía server.'),
 ('SourceDocument, ImportJob','Nguồn, file, checksum, trạng thái và lỗi xử lý.'),
 ('Exam, ExamVersion','Một đề có nhiều phiên bản; phiên bản đã dùng giữ nguyên để bảo toàn lịch sử.'),
 ('Section, Question, Option, AnswerKey','Phần thi nếu có, câu hỏi, lựa chọn, đáp án và cấu hình chấm. AnswerKey chỉ server truy cập.'),
 ('Attempt, AttemptAnswer','Gắn phiên bản đề, chủ sở hữu, thời điểm bắt đầu/hạn nộp, trạng thái, câu trả lời và kết quả.')
],[2.05,4.45])
h('Nhóm API dự kiến')
p('Đường dẫn là đề xuất để thiết kế contract, chưa có API chạy thực tế.')
table(['API','Mục đích'],[
 ('GET /exams; GET /exams/{id}','Tìm/lọc đề đã xuất bản và xem thông tin.'),
 ('POST /attempts','Tạo lượt làm có phiên bản đề và hạn nộp.'),
 ('GET /attempts/{id}; PUT /attempts/{id}/answers','Đọc trạng thái và lưu lựa chọn khi còn hiệu lực.'),
 ('POST /attempts/{id}/submit','Nộp và chấm trong giao dịch, xử lý nộp lặp.'),
 ('GET /attempts/{id}/result','Trả kết quả chỉ sau khi nộp/đóng lượt và đúng quyền.'),
 ('GET /me/attempts; GET /me/stats','Lịch sử và thống kê của tài khoản đang đăng nhập.')
],[3.0,3.5])
p('Phiên khách dùng token khó đoán qua cookie an toàn; không cấp quyền chỉ bằng ID lượt làm. Server kiểm tra thời gian, câu hỏi/lựa chọn thuộc đề, quyền sở hữu và trạng thái. Khi bật tự lưu, cần xử lý cập nhật đến muộn và nộp đồng thời bằng giao dịch.')
p('Kiểm thử cốt lõi: khách làm bài trọn luồng; không lộ đáp án trước nộp; nộp lặp; hết giờ khi đóng tab; không xem chéo tài khoản; đề lỗi bị chặn; thay phiên bản không làm đổi kết quả cũ.')

page(); h('8. Cấu trúc dự án và triển khai')
table(['Đường dẫn','Nội dung'],[
 ('apps/web, apps/api, apps/worker','Giao diện, API và pipeline đề thi.'),
 ('contracts/schemas, contracts/examples','Schema dữ liệu và mẫu tự tạo/được phép.'),
 ('data/raw, extracted, normalized','Dữ liệu cục bộ, không đưa dữ liệu chạy thật vào Git.'),
 ('tests/unit, integration, e2e','Kiểm thử logic, thành phần và luồng người dùng.'),
 ('docs, scripts, infra','Thiết kế, công cụ hỗ trợ, cấu hình triển khai.'),
 ('.agent/skills, .codex/prompts','Bảy skill dự án và prompt tác vụ, định tuyến qua AGENTS.md.')
],[3.0,3.5])
h('Thứ tự triển khai')
p('1. Duyệt thiết kế và công nghệ. 2. Làm lát cắt khách với đề mẫu tự tạo. 3. Hoàn thiện pipeline PDF text và duyệt một đề thực tế được phép. 4. Thêm đăng nhập, lịch sử, thống kê. 5. Kiểm tra vận hành, backup và triển khai. Luyện tập theo phần, OCR và các dạng câu khác mở rộng sau.')
h('Git và CI')
p('Giữ git-flow.md nguyên bản, áp dụng các điều chỉnh cho website trong docs/engineering/git-workflow.md. Thay đổi qua feature/bugfix → develop; release/hotfix theo quy ước đã đề xuất. Chưa commit/push trước khi chủ dự án duyệt.')
p('Payload bảo vệ main/master đã có trong infra/github/release-branch-ruleset.json nhưng chưa bật trên GitHub do thiếu phiên quản trị đăng nhập trong browser. Chưa có CI thực tế, không khai báo check bắt buộc giả. Skill CI và PR labels mới là hướng dẫn, chưa cài workflow hoặc tự gán nhãn PR.')
h('9. Các quyết định cần chốt')
bullet('Chọn công nghệ, môn/năm và nguồn đề ưu tiên; xác nhận phạm vi một đáp án đúng trong MVP.')
bullet('Chọn phương thức đăng nhập, thời hạn giữ dữ liệu khách, có tiếp tục bài sau tải lại và chính sách tự lưu.')
bullet('Chọn nền tảng/ngân sách vận hành; reviewer cho PR; thời điểm mở rộng luyện tập theo phần và OCR.')
p('Tình trạng: tài liệu đề xuất và bộ khung dự án; chưa có ứng dụng chạy được. Các phần tham khảo Study4 chỉ phản ánh giao diện công khai quan sát ngày 14/12/2026.')

target=OUT/'TestTap-Thiet-ke-he-thong.docx'
doc.save(target)
print(target)
