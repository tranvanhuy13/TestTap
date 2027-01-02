import type { Choice, Practice } from '../types'

export const optionLabel = (index: number) => String.fromCharCode(65 + index)

const OPTION_REF_PATTERN = /(?<![\p{L}\p{N}_])(phương án|đáp án|lựa chọn)\s+([A-D])\b/giu

export function remapOptionReferences(text: string, options: Choice[]): string {
  if (!text || !options.length) return text
  const mapping = new Map<string, string>()
  let changed = false
  options.forEach((option, index) => {
    const displayed = optionLabel(index)
    mapping.set(option.id.toUpperCase(), displayed)
    if (option.id.toUpperCase() !== displayed) changed = true
  })
  if (!changed) return text
  return text.replace(OPTION_REF_PATTERN, (match, prefix: string, letter: string) => {
    const mapped = mapping.get(letter)
    return mapped ? `${prefix} ${mapped}` : match
  })
}

export function practiceLabel(practice: Practice | undefined, questionCount: number) {
  if (practice?.mode === 'quick') {
    return `Luyện nhanh · ${practice.durationSeconds / 60} phút · ${practice.selectedQuestionCount}/${practice.originalQuestionCount} câu`
  }
  if (practice?.mode === 'retry_wrong') {
    const minutes = Math.max(1, Math.round(practice.durationSeconds / 60))
    return `Ôn câu sai · ${minutes} phút · ${practice.selectedQuestionCount}/${practice.originalQuestionCount} câu`
  }
  return `Nguyên đề · ${questionCount} câu`
}
