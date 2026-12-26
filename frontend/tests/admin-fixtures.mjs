// Synthetic data for the loopback QA server only. Never imported by frontend/src.
const names = ['Nguyễn Minh Anh', 'Trần Hoàng Nam', 'Lê Thảo Nguyên', 'Phạm Gia Huy', 'Võ Khánh Linh', 'Đặng Tuấn Kiệt', 'Bùi Ngọc Hà', 'Đỗ Minh Khang', 'Nguyễn Phương Thảo', 'Hoàng Nhật Minh', 'Trương Bảo Châu', 'Quản trị viên mẫu', 'Lý Thanh Trúc', 'Mai Anh Tuấn', 'Dương Hải Yến', 'Vũ Quang Huy', 'Đinh Thu Hà', 'Lâm Quốc Bảo', 'Tạ Minh Châu', 'Cao Thanh Tâm', 'Hồ Ngọc Mai', 'Đào Minh Quân', 'Chu Lan Anh', 'Lưu Đức Phúc']
const iso = day => `2026-12-${String(day).padStart(2, '0')}T08:30:00Z`
export function createAdminFixtures() {
  const members = names.map((name, i) => ({ id: `TV-${String(i + 1).padStart(4, '0')}`, name, email: `thanhvien${i + 1}@example.com`, role: i === 11 ? 'admin' : 'user', status: [5, 18].includes(i) ? 'locked' : 'active', joinedAt: iso(1), lastActiveAt: iso(26 - Math.floor(i / 4)), completedCount: 0, averageScore: null, bestScore: null }))
  const attempts = members.flatMap((user, i) => [3, 17].includes(i) ? [] : [0, 1, 2].map(j => {
    const status = j === 2 && i % 4 === 0 ? 'in_progress' : j === 1 && i % 5 === 0 ? 'expired' : 'submitted'
    const correct = 33 - (i % 7) - j, unanswered = 2, incorrect = 40 - correct - unanswered
    return { id: `BL-${String(i * 3 + j + 1).padStart(4, '0')}`, user: { id: user.id, name: user.name, email: user.email }, exam: { id: `exam-${j + 1}`, title: ['Đề luyện thi THPT 2026 · Đề 01', 'Chuyên đề đọc hiểu · Bài 02', 'Đề luyện thi THPT 2026 · Đề 03'][j], subject: 'Tiếng Anh', version: 1 }, status, startedAt: iso(24 - j), submittedAt: status === 'in_progress' ? null : iso(26 - j), elapsedSeconds: status === 'in_progress' ? null : (32 + j * 5) * 60, score: status === 'in_progress' ? null : correct / 4, correct: status === 'in_progress' ? null : correct, incorrect: status === 'in_progress' ? null : incorrect, unanswered: status === 'in_progress' ? null : unanswered }
  }))
  members.forEach(u => { const done = attempts.filter(a => a.user.id === u.id && a.status !== 'in_progress'); u.completedCount = done.length; u.averageScore = done.length ? done.reduce((s, a) => s + a.score, 0) / done.length : null; u.bestScore = done.length ? Math.max(...done.map(a => a.score)) : null })
  function result(a) {
    if (a.status === 'in_progress') return null
    const questions = Array.from({ length: 40 }, (_, i) => ({ id: `q-${i + 1}`, stem: 'She ___ a student.', options: [{ id: 'A', text: 'is' }, { id: 'B', text: 'are' }, { id: 'C', text: 'am' }, { id: 'D', text: 'be' }], correctOption: 'A', chosenOption: i < a.correct ? 'A' : i < a.correct + a.incorrect ? 'B' : null, explanation: 'Chủ ngữ “She” đi với “is” ở hiện tại đơn.', evidence: 'She is a student.', alternatives: { B: '“are” không đi với “She”.', C: '“am” đi với “I”.', D: 'Cần chia động từ ở hiện tại.' } }))
    return { id: a.id, accountOwned: true, exam: { ...a.exam, category: 'grammar', questionCount: 40, durationSeconds: 3000, description: 'Đề tổng hợp dành riêng cho QA', source: 'Dữ liệu tổng hợp QA' }, questions, passage: 'This is synthetic local QA content.', correct: a.correct, incorrect: a.incorrect, unanswered: a.unanswered, elapsedSeconds: a.elapsedSeconds, submittedAt: a.submittedAt, score: a.score }
  }
  return { members, attempts, audit: [], result }
}
