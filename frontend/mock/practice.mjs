import { randomInt } from 'node:crypto'

const minutes = [10, 15, 20, 30]
const groups = exam => exam.category === 'grammar' ? exam.questions.map(q => [q]) : [exam.questions]
export function practiceOptions(exam) {
  const reachable = new Set([0])
  for (const group of groups(exam)) for (const count of [...reachable]) reachable.add(count + group.length)
  return minutes.filter(value => value * 60 < exam.durationSeconds).map(durationMinutes => {
    const targetQuestionCount = Math.max(1, Math.floor(exam.questions.length * durationMinutes * 60 / exam.durationSeconds))
    const questionCount = Math.max(0, ...[...reachable].filter(count => count <= targetQuestionCount))
    const available = durationMinutes * 60 < exam.durationSeconds && questionCount > 0
    return { durationMinutes, targetQuestionCount, questionCount, available,
      ...(!available ? { reason: durationMinutes * 60 >= exam.durationSeconds ? 'Chọn thời lượng ngắn hơn đề gốc.' : 'Nhóm câu nhỏ nhất cần thời lượng dài hơn.' } : {}) }
  })
}
function shuffled(items) {
  const result = [...items]
  for (let index = result.length - 1; index > 0; index--) {
    const other = randomInt(index + 1)
    ;[result[index], result[other]] = [result[other], result[index]]
  }
  return result
}
export function configure(exam, body) {
  const mode = body.mode ?? 'full'
  if (!['full', 'quick'].includes(mode) || (mode === 'full' && body.durationMinutes !== undefined)
    || ['shuffleQuestions', 'shuffleOptions'].some(key => body[key] !== undefined && typeof body[key] !== 'boolean')) return null
  const option = practiceOptions(exam).find(item => item.durationMinutes === body.durationMinutes)
  if (mode === 'quick' && !option?.available) return null
  const shuffleQuestions = body.shuffleQuestions ?? mode === 'quick'
  const shuffleOptions = body.shuffleOptions ?? mode === 'quick'
  let selected = groups(exam)
  if (mode === 'quick') {
    const possibilities = new Map([[0, []]])
    for (const group of shuffled(selected)) for (const [count, items] of [...possibilities]) {
      if (count + group.length <= option.questionCount && !possibilities.has(count + group.length)) possibilities.set(count + group.length, [...items, group])
    }
    selected = possibilities.get(option.questionCount)
  }
  if (shuffleQuestions) selected = shuffled(selected)
  const questions = selected.flat().map(q => ({ ...q, options: shuffleOptions ? shuffled(q.options) : [...q.options] }))
  return { questions, practice: { mode, durationSeconds: mode === 'quick' ? body.durationMinutes * 60 : exam.durationSeconds,
    originalQuestionCount: exam.questions.length, selectedQuestionCount: questions.length,
    percentage: Math.round(1000 * questions.length / exam.questions.length) / 10, shuffleQuestions, shuffleOptions } }
}
