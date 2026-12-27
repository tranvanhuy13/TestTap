import type { Practice } from '../types'

export const optionLabel = (index: number) => String.fromCharCode(65 + index)

export function practiceLabel(practice: Practice | undefined, questionCount: number) {
  if (practice?.mode === 'quick') {
    return `Luyện nhanh · ${practice.durationSeconds / 60} phút · ${practice.selectedQuestionCount}/${practice.originalQuestionCount} câu`
  }
  return `Nguyên đề · ${questionCount} câu`
}
