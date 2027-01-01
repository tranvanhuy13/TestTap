// Original, development-only questions. This file must never be imported from src/.
const choices = ['A', 'B', 'C', 'D']
function question(id, stem, options, correct, explanation, evidence, extra = {}) {
  return {
    id,
    stem,
    options: options.map((item, index) => (
      typeof item === 'string'
        ? { id: choices[index], text: item }
        : { id: choices[index], ...item }
    )),
    correctOption: choices[correct],
    explanation,
    evidence,
    alternatives: Object.fromEntries(options.flatMap((item, index) => {
      if (index === correct) return []
      const label = typeof item === 'string' ? item : item.text
      return [[choices[index], `“${label}” không phù hợp: ${explanation}`]]
    })),
    ...extra,
  }
}

function svgDataUrl(svg) {
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`
}

const cubicGraphSvg = `<svg xmlns="http://www.w3.org/2000/svg" width="440" height="280" viewBox="0 0 440 280"><rect width="440" height="280" fill="#ffffff"/><g stroke="#e2e8f0" stroke-width="1"><line x1="80" y1="20" x2="80" y2="250"/><line x1="150" y1="20" x2="150" y2="250"/><line x1="290" y1="20" x2="290" y2="250"/><line x1="360" y1="20" x2="360" y2="250"/><line x1="40" y1="70" x2="400" y2="70"/><line x1="40" y1="210" x2="400" y2="210"/></g><line x1="40" y1="140" x2="400" y2="140" stroke="#334155" stroke-width="2"/><line x1="220" y1="20" x2="220" y2="260" stroke="#334155" stroke-width="2"/><path d="M98 250 C130 95, 165 55, 185 70 C205 85, 235 195, 255 210 C275 225, 310 185, 342 30" fill="none" stroke="#1d4ed8" stroke-width="3.5" stroke-linecap="round"/><circle cx="185" cy="70" r="4.5" fill="#1d4ed8"/><circle cx="255" cy="210" r="4.5" fill="#1d4ed8"/><text x="394" y="132" font-family="system-ui,sans-serif" font-size="14" fill="#334155">x</text><text x="228" y="34" font-family="system-ui,sans-serif" font-size="14" fill="#334155">y</text><text x="204" y="158" font-family="system-ui,sans-serif" font-size="13" fill="#475569">O</text><text x="168" y="60" font-family="system-ui,sans-serif" font-size="12" fill="#1d4ed8">(-1; 2)</text><text x="262" y="220" font-family="system-ui,sans-serif" font-size="12" fill="#1d4ed8">(1; -2)</text></svg>`

const rlcCircuitSvg = `<svg xmlns="http://www.w3.org/2000/svg" width="460" height="200" viewBox="0 0 460 200"><rect width="460" height="200" fill="#ffffff"/><g fill="none" stroke="#6d28d9" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><line x1="30" y1="100" x2="88" y2="100"/><rect x="88" y="82" width="70" height="36" rx="4" fill="#f5f3ff"/><line x1="158" y1="100" x2="200" y2="100"/><path d="M200 100 C206 72, 220 72, 226 100 C232 72, 246 72, 252 100 C258 72, 272 72, 278 100"/><line x1="278" y1="100" x2="328" y2="100"/><line x1="328" y1="74" x2="328" y2="126"/><line x1="348" y1="74" x2="348" y2="126"/><line x1="348" y1="100" x2="430" y2="100"/></g><circle cx="30" cy="100" r="4.5" fill="#6d28d9"/><circle cx="430" cy="100" r="4.5" fill="#6d28d9"/><text x="22" y="85" font-family="system-ui,sans-serif" font-size="14" font-weight="700" fill="#4c1d95">A</text><text x="424" y="85" font-family="system-ui,sans-serif" font-size="14" font-weight="700" fill="#4c1d95">B</text><text x="116" y="105" font-family="system-ui,sans-serif" font-size="15" font-weight="700" fill="#4c1d95">R</text><text x="234" y="62" font-family="system-ui,sans-serif" font-size="15" font-weight="700" fill="#4c1d95">L</text><text x="333" y="62" font-family="system-ui,sans-serif" font-size="15" font-weight="700" fill="#4c1d95">C</text></svg>`

const esterStructureSvg = `<svg xmlns="http://www.w3.org/2000/svg" width="440" height="200" viewBox="0 0 440 200"><rect width="440" height="200" fill="#ffffff"/><g stroke="#9d174d" stroke-width="2.5" stroke-linecap="round"><line x1="92" y1="112" x2="152" y2="112"/><line x1="168" y1="96" x2="168" y2="54"/><line x1="176" y1="96" x2="176" y2="54"/><line x1="190" y1="112" x2="246" y2="112"/><line x1="274" y1="112" x2="328" y2="112"/></g><text x="34" y="118" font-family="system-ui,sans-serif" font-size="18" font-weight="700" fill="#831843">CH₃</text><text x="162" y="118" font-family="system-ui,sans-serif" font-size="18" font-weight="700" fill="#831843">C</text><text x="164" y="46" font-family="system-ui,sans-serif" font-size="18" font-weight="700" fill="#9d174d">O</text><text x="252" y="118" font-family="system-ui,sans-serif" font-size="18" font-weight="700" fill="#9d174d">O</text><text x="334" y="118" font-family="system-ui,sans-serif" font-size="18" font-weight="700" fill="#831843">C₂H₅</text></svg>`

const schoolPassage = 'Lan visits the school library every Friday. She borrows two books and returns them the following week.\n\nThe library opens at eight in the morning and closes at five in the afternoon. Students can read quietly, borrow books or work together in a study room.\n\nLan enjoys reading stories about science. She usually writes down one new idea after finishing a book. She says this small habit helps her remember what she has read.'
const school = [
  ['When does Lan visit the library?', ['Every Monday', 'Every Friday', 'Every Sunday', 'Every day'], 1, 'Đoạn đọc nêu trực tiếp lịch đến thư viện là mỗi thứ Sáu, không phải ngày khác hoặc mỗi ngày.', 'Lan visits the school library every Friday.'],
  ['How many books does she borrow?', ['One', 'Three', 'Two', 'Four'], 2, '“Two books” nghĩa là hai cuốn sách; các số lượng khác không được nêu.', 'She borrows two books.'],
  ['When does Lan return the books?', ['The same day', 'The following week', 'The following month', 'Never'], 1, '“The following week” chỉ tuần tiếp theo, không phải cùng ngày hay tháng tiếp theo.', 'She borrows two books and returns them the following week.'],
  ['What time does the library open?', ['7 a.m.', '9 a.m.', '5 p.m.', '8 a.m.'], 3, '“Eight in the morning” tương ứng 8 a.m. Thời điểm 5 p.m. là giờ đóng cửa.', 'The library opens at eight in the morning.'],
  ['What time does the library close?', ['5 p.m.', '5 a.m.', '8 p.m.', '8 a.m.'], 0, '“Five in the afternoon” nghĩa là 5 giờ chiều, tương ứng 5 p.m.', 'The library ... closes at five in the afternoon.'],
  ['Where can students work together?', ['In a kitchen', 'In a study room', 'In a shop', 'On a bus'], 1, 'Không gian làm việc cùng nhau được nêu là phòng học nhóm; ba địa điểm khác không có trong bài.', 'Students can ... work together in a study room.'],
  ['What does Lan enjoy reading about?', ['Cooking', 'Sports', 'Science', 'Fashion'], 2, 'Từ “science” chỉ khoa học. Bài không đề cập sở thích về ba chủ đề còn lại.', 'Lan enjoys reading stories about science.'],
  ['What does she write down?', ['Every sentence', 'A shopping list', 'The whole book', 'One new idea'], 3, 'Lan ghi một ý tưởng mới, không chép toàn bộ câu hay cuốn sách và không viết danh sách mua sắm.', 'She usually writes down one new idea.'],
  ['When does she write down an idea?', ['Before opening a book', 'After finishing a book', 'Before school every day', 'Only on Sundays'], 1, 'Cụm “after finishing” nói hành động xảy ra sau khi đọc xong sách.', 'She usually writes down one new idea after finishing a book.'],
  ['Why does Lan keep this habit?', ['To remember what she reads', 'To earn money', 'To close the library', 'To buy books'], 0, 'Thói quen giúp Lan ghi nhớ nội dung đã đọc; bài không nêu mục đích kiếm tiền hay mua sách.', 'This small habit helps her remember what she has read.'],
].map((row, index) => question(`q${index + 1}`, ...row))

const grammar = [
  ['Lan ___ to school every day.', ['go', 'goes', 'going', 'gone'], 1, 'Chủ ngữ Lan là ngôi thứ ba số ít. Với thói quen ở hiện tại đơn, động từ go thêm -es thành goes.', 'Lan + goes; every day diễn tả thói quen.'],
  ['They have lived here ___ 2020.', ['for', 'at', 'since', 'during'], 2, 'Since đi với mốc thời gian 2020; for đi với khoảng thời gian. At và during không thể hiện quan hệ từ mốc đến hiện tại trong cấu trúc này.', 'have lived + since + mốc thời gian'],
  ['There ___ two books on the desk.', ['is', 'am', 'be', 'are'], 3, 'Two books là danh từ số nhiều nên dùng there are; is dùng cho số ít và am đi với I.', 'there are + danh từ số nhiều'],
  ['She is interested in ___ science.', ['learn', 'learning', 'learned', 'learns'], 1, 'Sau giới từ in, động từ dùng dạng V-ing. Learning phù hợp; các dạng còn lại không đóng vai trò danh động từ ở đây.', 'interested in + V-ing'],
  ['This bag is ___ than that one.', ['heavy', 'heaviest', 'heavier', 'more heavier'], 2, 'Than yêu cầu dạng so sánh hơn. Heavy đổi y thành i rồi thêm -er. Không dùng thêm more trước heavier.', 'heavy → heavier than'],
  ['We will stay at home if it ___.', ['rains', 'will rain', 'rained', 'raining'], 0, 'Ở câu điều kiện loại một, mệnh đề if dùng hiện tại đơn; chủ ngữ it dùng rains.', 'if + hiện tại đơn, will + động từ nguyên mẫu'],
  ['Could you help ___ with this exercise?', ['I', 'my', 'mine', 'me'], 3, 'Sau help cần đại từ tân ngữ me. I là chủ ngữ, my là tính từ sở hữu và mine là đại từ sở hữu.', 'help + tân ngữ'],
  ['I bought ___ umbrella yesterday.', ['a', 'an', 'the a', 'many'], 1, 'Umbrella bắt đầu bằng nguyên âm trong phát âm và là danh từ đếm được số ít chưa xác định, nên dùng an.', 'an umbrella'],
].map((row, index) => question(`q${index + 1}`, ...row))

const habitsPassage = 'Minh walks to school with his sister every morning. The journey takes fifteen minutes. They carry reusable water bottles and avoid buying plastic ones.\n\nAfter dinner, Minh spends twenty minutes reviewing his English notes. He keeps his phone in another room to avoid distractions. At the weekend, he reads a short story and writes a summary in his own words.'
const habits = [
  ['Who walks to school with Minh?', ['His teacher', 'His sister', 'His father', 'Nobody'], 1, 'Bài nêu người đi cùng là chị/em gái của Minh.', 'Minh walks to school with his sister.'],
  ['How long is the walk?', ['Five minutes', 'Ten minutes', 'Fifteen minutes', 'Twenty minutes'], 2, 'Thời gian di chuyển là mười lăm phút; hai mươi phút là thời gian ôn Tiếng Anh.', 'The journey takes fifteen minutes.'],
  ['What kind of bottle do they carry?', ['A reusable bottle', 'A new plastic bottle daily', 'A glass of milk', 'No bottle'], 0, 'Reusable mô tả chai có thể tái sử dụng; các lựa chọn khác không khớp.', 'They carry reusable water bottles.'],
  ['Why does Minh keep his phone in another room?', ['To charge it', 'To share it', 'To hide his notes', 'To avoid distractions'], 3, 'Mục đích được nêu trực tiếp là tránh phân tâm.', 'He keeps his phone in another room to avoid distractions.'],
  ['What does he write at the weekend?', ['A shopping list', 'A summary', 'A message to his teacher', 'A timetable'], 1, 'Minh viết bản tóm tắt câu chuyện bằng lời của mình.', 'He ... writes a summary in his own words.'],
].map((row, index) => question(`q${index + 1}`, ...row))

const greenPassage = 'Our school started a small garden in March. Students grow vegetables behind the library. Each class looks after the plants one day a week.\n\nThe garden uses rainwater collected in a tank. Teachers use it to explain how plants grow. When vegetables are ready, the school kitchen uses them to prepare lunch. Students say the project makes them more interested in science and healthy food.'
const green = [
  ['When did the garden project start?', ['In March', 'In June', 'In August', 'In January'], 0, 'Thời điểm bắt đầu là tháng Ba, tương ứng March.', 'Our school started a small garden in March.'],
  ['Where is the garden?', ['In the kitchen', 'Behind the library', 'Outside the city', 'On a roof'], 1, 'Bài nêu vườn nằm phía sau thư viện.', 'Students grow vegetables behind the library.'],
  ['What water is used in the garden?', ['Sea water', 'Bottled water', 'Rainwater', 'Hot water'], 2, 'Vườn sử dụng nước mưa được thu vào bồn.', 'The garden uses rainwater collected in a tank.'],
  ['What does the kitchen use the vegetables for?', ['Making lunch', 'Selling books', 'Watering plants', 'Decorating a bus'], 0, 'Rau được dùng để chuẩn bị bữa trưa; ba lựa chọn khác không có căn cứ.', 'The school kitchen uses them to prepare lunch.'],
  ['What are students more interested in?', ['Driving', 'Shopping', 'Video games', 'Science and healthy food'], 3, 'Dự án làm học sinh hứng thú hơn với khoa học và thực phẩm tốt cho sức khỏe.', 'The project makes them more interested in science and healthy food.'],
].map((row, index) => question(`q${index + 1}`, ...row))

const mathQuestions = [
  question(
    'q1',
    'Cho hàm số bậc ba \\(y = f(x) = x^3 - 3x\\) có đồ thị như hình vẽ bên dưới. Giá trị cực tiểu của hàm số đã cho bằng bao nhiêu?',
    ['\\(-2\\)', '\\(2\\)', '\\(-1\\)', '\\(1\\)'],
    0,
    'Từ đồ thị và đạo hàm \\(f\'(x) = 3x^2 - 3 = 0 \\Leftrightarrow x = \\pm 1\\), hàm số đạt cực tiểu tại \\(x = 1\\) với giá trị cực tiểu \\(y_{\\text{CT}} = -2\\).',
    'Đạo hàm \\(f\'(x) = 3(x^2 - 1)\\), đổi dấu từ âm sang dương qua \\(x = 1\\).',
    {
      assets: [{
        id: 'math-cubic-graph',
        kind: 'graph',
        mime: 'image/svg+xml',
        url: svgDataUrl(cubicGraphSvg),
        width: 440,
        height: 280,
        alt: 'Đồ thị hàm số y = x^3 - 3x có cực đại (-1; 2) và cực tiểu (1; -2)',
        caption: 'Hình 1. Đồ thị hàm số y = x³ − 3x',
      }],
    },
  ),
  question(
    'q2',
    'Tính tích phân \\[I = \\int_{0}^{1} (3x^2 + 2x)\\,dx\\]',
    ['\\(I = 1\\)', '\\(I = 2\\)', '\\(I = 3\\)', '\\(I = 4\\)'],
    1,
    'Nguyên hàm của \\(3x^2 + 2x\\) là \\(x^3 + x^2\\). Thay cận từ \\(0\\) đến \\(1\\) ta được \\(I = (1^3 + 1^2) - 0 = 2\\).',
    'Công thức Newton–Leibniz: \\(\\int_{a}^{b} f(x)\\,dx = F(b) - F(a)\\).',
  ),
  question(
    'q3',
    'Tập nghiệm của phương trình \\(\\log_2(x - 1) = 3\\) là:',
    ['\\(S = \\{7\\}\\)', '\\(S = \\{8\\}\\)', '\\(S = \\{9\\}\\)', '\\(S = \\{10\\}\\)'],
    2,
    'Điều kiện \\(x > 1\\). Phương trình tương đương \\(x - 1 = 2^3 = 8 \\Leftrightarrow x = 9\\) (thỏa mãn).',
    'Định nghĩa logarit: \\(\\log_a b = c \\Leftrightarrow b = a^c\\) với \\(a > 0, a \\neq 1, b > 0\\).',
  ),
  question(
    'q4',
    'Trong không gian \\(Oxyz\\), cho mặt cầu \\((S): (x - 1)^2 + (y + 2)^2 + (z - 3)^2 = 16\\). Tâm \\(I\\) và bán kính \\(R\\) của \\((S)\\) là:',
    ['\\(I(1; -2; 3),\\ R = 4\\)', '\\(I(-1; 2; -3),\\ R = 4\\)', '\\(I(1; -2; 3),\\ R = 16\\)', '\\(I(-1; 2; -3),\\ R = 16\\)'],
    0,
    'So sánh với dạng chuẩn \\((x - a)^2 + (y - b)^2 + (z - c)^2 = R^2\\) suy ra \\(I(1; -2; 3)\\) và \\(R = \\sqrt{16} = 4\\).',
    'Phương trình chính tắc mặt cầu tâm \\(I(a; b; c)\\), bán kính \\(R\\).',
  ),
]

const physicsQuestions = [
  question(
    'q1',
    'Đặt điện áp xoay chiều \\(u = 100\\sqrt{2}\\cos(100\\pi t)\\text{ (V)}\\) vào hai đầu đoạn mạch \\(RLC\\) mắc nối tiếp như hình vẽ với \\(R = 30\\,\\Omega\\), \\(Z_L = 70\\,\\Omega\\), \\(Z_C = 30\\,\\Omega\\). Tổng trở \\(Z\\) của đoạn mạch bằng:',
    ['\\(40\\,\\Omega\\)', '\\(50\\,\\Omega\\)', '\\(70\\,\\Omega\\)', '\\(100\\,\\Omega\\)'],
    1,
    'Áp dụng công thức tổng trở mạch nối tiếp \\(Z = \\sqrt{R^2 + (Z_L - Z_C)^2} = \\sqrt{30^2 + (70 - 30)^2} = \\sqrt{900 + 1600} = 50\\,\\Omega\\).',
    'Tổng trở mạch điện xoay chiều \\(RLC\\) nối tiếp: \\(Z = \\sqrt{R^2 + (Z_L - Z_C)^2}\\).',
    {
      assets: [{
        id: 'physics-rlc-circuit',
        kind: 'circuit',
        mime: 'image/svg+xml',
        url: svgDataUrl(rlcCircuitSvg),
        width: 460,
        height: 200,
        alt: 'Sơ đồ đoạn mạch điện xoay chiều AB gồm điện trở R, cuộn cảm thuần L và tụ điện C mắc nối tiếp',
        caption: 'Hình 1. Đoạn mạch RLC mắc nối tiếp',
      }],
    },
  ),
  question(
    'q2',
    'Một con lắc lò xo dao động điều hòa với phương trình \\(x = 4\\cos(5\\pi t + \\frac{\\pi}{3})\\text{ (cm)}\\). Chu kỳ dao động \\(T\\) của con lắc là:',
    ['\\(0{,}2\\text{ s}\\)', '\\(0{,}4\\text{ s}\\)', '\\(0{,}5\\text{ s}\\)', '\\(2{,}5\\text{ s}\\)'],
    1,
    'Từ phương trình ta có tần số góc \\(\\omega = 5\\pi\\text{ rad/s}\\). Do đó \\(T = \\frac{2\\pi}{\\omega} = \\frac{2\\pi}{5\\pi} = 0{,}4\\text{ s}\\).',
    'Liên hệ chu kỳ và tần số góc: \\(T = \\frac{2\\pi}{\\omega}\\).',
  ),
  question(
    'q3',
    'Trong chân không, một bức xạ điện từ có bước sóng \\(\\lambda = 0{,}6\\,\\mu\\text{m}\\). Năng lượng của mỗi photon ứng với bức xạ này xấp xỉ bằng bao nhiêu? (Lấy \\(h = 6{,}625\\cdot 10^{-34}\\text{ J}\\cdot\\text{s}\\), \\(c = 3\\cdot 10^8\\text{ m/s}\\))',
    ['\\(3{,}31\\cdot 10^{-19}\\text{ J}\\)', '\\(1{,}99\\cdot 10^{-19}\\text{ J}\\)', '\\(3{,}31\\cdot 10^{-25}\\text{ J}\\)', '\\(6{,}63\\cdot 10^{-19}\\text{ J}\\)'],
    0,
    'Áp dụng \\(\\varepsilon = \\frac{hc}{\\lambda} = \\frac{6{,}625\\cdot 10^{-34} \\cdot 3\\cdot 10^8}{0{,}6\\cdot 10^{-6}} = 3{,}3125\\cdot 10^{-19}\\text{ J}\\).',
    'Công thức lượng tử năng lượng Planck: \\(\\varepsilon = \\frac{hc}{\\lambda}\\).',
  ),
]

const chemistryQuestions = [
  question(
    'q1',
    'Cho công thức cấu tạo của hợp chất hữu cơ \\(X\\) như hình vẽ. Tên gọi đúng của \\(X\\) là:',
    ['Metyl axetat', 'Etyl axetat', 'Etyl fomat', 'Metyl propionat'],
    1,
    'Hợp chất có công thức \\(\\ce{CH3COOC2H5}\\), gồm gốc ancol etyl (\\(\\ce{-C2H5}\\)) và gốc axit axetat (\\(\\ce{CH3COO-}\\)) nên tên gọi là etyl axetat.',
    'Danh pháp este \\(\\ce{RCOOR\'}\\): Tên gốc \\(\\ce{R\'}\\) + tên gốc axit \\(\\ce{RCOO-}\\) (đuôi -at).',
    {
      assets: [{
        id: 'chem-ethyl-acetate',
        kind: 'structure',
        mime: 'image/svg+xml',
        url: svgDataUrl(esterStructureSvg),
        width: 440,
        height: 200,
        alt: 'Công thức cấu tạo thu gọn của este CH3-C(=O)-O-C2H5',
        caption: 'Hình 1. Công thức cấu tạo chất X',
      }],
    },
  ),
  question(
    'q2',
    'Cho \\(5{,}6\\text{ g}\\) kim loại \\(\\ce{Fe}\\) tác dụng hoàn toàn với dung dịch \\(\\ce{H2SO4}\\) loãng dư theo phản ứng \\[\\ce{Fe + H2SO4 -> FeSO4 + H2 ^}\\] Thể tích khí \\(\\ce{H2}\\) thu được ở điều kiện tiêu chuẩn (22,4 L/mol) là:',
    ['\\(1{,}12\\text{ lít}\\)', '\\(2{,}24\\text{ lít}\\)', '\\(3{,}36\\text{ lít}\\)', '\\(4{,}48\\text{ lít}\\)'],
    1,
    'Số mol \\(n_{\\ce{Fe}} = \\frac{5{,}6}{56} = 0{,}1\\text{ mol}\\). Theo phương trình, \\(n_{\\ce{H2}} = n_{\\ce{Fe}} = 0{,}1\\text{ mol} \\Rightarrow V = 0{,}1 \\times 22{,}4 = 2{,}24\\text{ lít}\\).',
    'Nguyên tử khối \\(\\ce{Fe} = 56\\); tỉ lệ mol \\(\\ce{Fe} : \\ce{H2} = 1 : 1\\).',
  ),
  question(
    'q3',
    'Dung dịch chất nào sau đây làm quỳ tím chuyển sang màu xanh?',
    ['\\(\\ce{HCl}\\)', '\\(\\ce{NaCl}\\)', '\\(\\ce{CH3NH2}\\)', '\\(\\ce{CH3COOH}\\)'],
    2,
    'Metylamin (\\(\\ce{CH3NH2}\\)) có tính bazơ mạnh hơn amoniac nên dung dịch làm quỳ tím chuyển sang màu xanh.',
    'Amin no đơn chức mạch hở tan trong nước tạo môi trường bazơ (\\(\\text{pH} > 7\\)).',
  ),
]

const definitions = [
  { id: 'school-library', title: 'Reading: A day at school', subject: 'english', category: 'reading', examFormat: 'quick_drill', topics: ['reading'], description: 'Tìm thông tin, hiểu ngữ cảnh qua một ngày ở thư viện.', minutes: 15, passage: schoolPassage, questions: school, contentFormat: 'plain' },
  { id: 'everyday-grammar', title: 'Grammar: Everyday English', subject: 'english', category: 'grammar', examFormat: 'quick_drill', topics: ['grammar'], description: 'Ôn các cấu trúc quen thuộc trong câu Tiếng Anh hằng ngày.', minutes: 10, passage: 'Chọn từ hoặc cụm từ phù hợp để hoàn thành mỗi câu. Chú ý chủ ngữ, thời gian và cấu trúc của câu.', questions: grammar, contentFormat: 'plain' },
  { id: 'math-calculus-pre2025', title: 'Toán THPT (Trắc nghiệm): Giải tích & Hình Oxyz', subject: 'math', category: 'calculus', examFormat: 'topic_practice', topics: ['calculus', 'geometry'], description: 'Luyện tập trắc nghiệm A–D gồm đồ thị hàm số, tích phân, logarit và hình học Oxyz.', minutes: 20, passage: '', questions: mathQuestions, contentFormat: 'rich_v1' },
  { id: 'physics-rlc-pre2025', title: 'Vật lý THPT (Trắc nghiệm): Điện xoay chiều & Dao động', subject: 'physics', category: 'electricity', examFormat: 'topic_practice', topics: ['electricity', 'mechanics', 'optics'], description: 'Ôn tập mạch điện RLC nối tiếp, dao động điều hòa và lượng tử ánh sáng kèm bảng hằng số.', minutes: 15, passage: '', questions: physicsQuestions, contentFormat: 'rich_v1', referenceSheet: { title: 'Bảng hằng số Vật lý', content: 'Hằng số Planck: \\(h = 6{,}625\\cdot 10^{-34}\\text{ J}\\cdot\\text{s}\\); tốc độ ánh sáng trong chân không: \\(c = 3\\cdot 10^8\\text{ m/s}\\); gia tốc trọng trường chuẩn: \\(g = 9{,}8\\text{ m/s}^2\\).' } },
  { id: 'chemistry-organic-pre2025', title: 'Hóa học THPT (Trắc nghiệm): Este, Kim loại & Amin', subject: 'chemistry', category: 'organic', examFormat: 'topic_practice', topics: ['organic', 'inorganic'], description: 'Luyện tập công thức cấu tạo este, phản ứng kim loại với axit và tính chất amin.', minutes: 15, passage: '', questions: chemistryQuestions, contentFormat: 'rich_v1', referenceSheet: { title: 'Bảng nguyên tử khối', content: 'Cho biết nguyên tử khối của các nguyên tố: \\(\\ce{H}=1;\\ \\ce{C}=12;\\ \\ce{N}=14;\\ \\ce{O}=16;\\ \\ce{Na}=23;\\ \\ce{S}=32;\\ \\ce{Cl}=35{,}5;\\ \\ce{Fe}=56;\\ \\ce{Cu}=64\\).' } },
  { id: 'daily-habits', title: 'Reading: Small daily habits', subject: 'english', category: 'reading', examFormat: 'quick_drill', topics: ['reading'], description: 'Đọc về những thói quen nhỏ và tìm chi tiết quan trọng.', minutes: 10, passage: habitsPassage, questions: habits, contentFormat: 'plain' },
  { id: 'school-vocabulary', title: 'Vocabulary: School life', subject: 'english', category: 'vocabulary', examFormat: 'quick_drill', topics: ['vocabulary'], description: 'Ôn từ vựng trong ngữ cảnh thư viện và trường học.', minutes: 10, passage: schoolPassage, questions: school.slice(3, 9).map((q, i) => ({ ...q, id: `q${i + 1}` })), contentFormat: 'plain' },
  { id: 'greener-school', title: 'Reading: A greener school', subject: 'english', category: 'reading', examFormat: 'quick_drill', topics: ['reading'], description: 'Tìm hiểu dự án khu vườn nhỏ trong trường.', minutes: 10, passage: greenPassage, questions: green, contentFormat: 'plain' },
  { id: 'words-in-context', title: 'Grammar: Words in context', subject: 'english', category: 'grammar', examFormat: 'quick_drill', topics: ['grammar'], description: 'Luyện cấu trúc câu và nhận biết vai trò của từ.', minutes: 10, passage: 'Hoàn thành các câu Tiếng Anh. Đây là bài mẫu luyện cấu trúc, không phải đề thi chính thức.', questions: grammar.slice(2).map((q, i) => ({ ...q, id: `q${i + 1}` })), contentFormat: 'plain' },
]

export const exams = definitions.map(item => ({
  id: item.id,
  title: item.title,
  subject: item.subject,
  category: item.category,
  examFormat: item.examFormat,
  topics: item.topics,
  contentFormat: item.contentFormat,
  referenceSheet: item.referenceSheet ?? null,
  description: item.description,
  durationSeconds: item.minutes * 60,
  questionCount: item.questions.length,
  source: 'Bài minh họa tự biên soạn',
  passage: item.passage,
  questions: item.questions,
  hasReferenceSheet: Boolean(item.referenceSheet),
  hasFigures: item.questions.some(q => Boolean(q.assets?.length) || q.options.some(o => Boolean(o.asset))),
}))

export function publicExam(exam) {
  const {
    id, title, subject, category, examFormat, topics, contentFormat,
    description, durationSeconds, questionCount, source, hasReferenceSheet, hasFigures,
  } = exam
  return {
    id, title, subject: subject ?? 'english', category, examFormat, topics, contentFormat,
    description, durationSeconds, questionCount, source, version: 1,
    hasReferenceSheet: Boolean(hasReferenceSheet),
    hasFigures: Boolean(hasFigures),
  }
}

export function publicQuestions(exam) {
  return exam.questions.map(({ id, stem, options, assets, passage, passageTitle, passageKind, passageAssets, formatting }) => ({
    id, stem, options,
    ...(assets ? { assets } : {}),
    ...(passage !== undefined ? { passage } : {}),
    ...(passageTitle ? { passageTitle } : {}),
    ...(passageKind ? { passageKind } : {}),
    ...(passageAssets ? { passageAssets } : {}),
    ...(formatting ? { formatting } : {}),
  }))
}
