// Original, development-only questions. This file must never be imported from src/.
const choices = ['A', 'B', 'C', 'D']
function question(id, stem, options, correct, explanation, evidence) {
  return {
    id, stem, options: options.map((text, index) => ({ id: choices[index], text })),
    correctOption: choices[correct], explanation, evidence,
    alternatives: Object.fromEntries(options.flatMap((text, index) => index === correct ? [] : [[choices[index], `“${text}” không phù hợp: ${explanation}`]])),
  }
}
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
const definitions = [
  ['school-library', 'Reading: A day at school', 'reading', 'Tìm thông tin, hiểu ngữ cảnh qua một ngày ở thư viện.', 15, schoolPassage, school],
  ['everyday-grammar', 'Grammar: Everyday English', 'grammar', 'Ôn các cấu trúc quen thuộc trong câu Tiếng Anh hằng ngày.', 10, 'Chọn từ hoặc cụm từ phù hợp để hoàn thành mỗi câu. Chú ý chủ ngữ, thời gian và cấu trúc của câu.', grammar],
  ['daily-habits', 'Reading: Small daily habits', 'reading', 'Đọc về những thói quen nhỏ và tìm chi tiết quan trọng.', 10, habitsPassage, habits],
  ['school-vocabulary', 'Vocabulary: School life', 'vocabulary', 'Ôn từ vựng trong ngữ cảnh thư viện và trường học.', 10, schoolPassage, school.slice(3, 9).map((q, i) => ({ ...q, id: `q${i + 1}` }))],
  ['greener-school', 'Reading: A greener school', 'reading', 'Tìm hiểu dự án khu vườn nhỏ trong trường.', 10, greenPassage, green],
  ['words-in-context', 'Grammar: Words in context', 'grammar', 'Luyện cấu trúc câu và nhận biết vai trò của từ.', 10, 'Hoàn thành các câu Tiếng Anh. Đây là bài mẫu luyện cấu trúc, không phải đề thi chính thức.', grammar.slice(2).map((q, i) => ({ ...q, id: `q${i + 1}` }))],
]
export const exams = definitions.map(([id, title, category, description, minutes, passage, questions]) => ({
  id, title, category, description, durationSeconds: minutes * 60,
  questionCount: questions.length, source: 'Bài minh họa tự biên soạn', passage, questions,
}))
export function publicExam(exam) {
  const { id, title, category, description, durationSeconds, questionCount, source } = exam
  return { id, title, category, description, durationSeconds, questionCount, source, version: 1 }
}
export function publicQuestions(exam) {
  return exam.questions.map(({ id, stem, options }) => ({ id, stem, options }))
}
