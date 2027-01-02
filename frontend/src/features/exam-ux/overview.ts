export type OverviewFilter = 'all' | 'unanswered' | 'marked' | 'answered'

export interface OverviewQuestionInput {
  id: string
  stem: string
  options: { id: string }[]
  assets?: unknown[]
}

export interface OverviewItem {
  index: number
  numberLabel: string
  questionId: string
  stemPreview: string
  answered: boolean
  chosenOptionId: string | null
  chosenLabel: string | null
  marked: boolean
  current: boolean
  hasFigures: boolean
}

export interface OverviewSummary {
  total: number
  answered: number
  unanswered: number
  marked: number
}

function optionLetter(index: number): string {
  return String.fromCharCode(65 + index)
}

export function formatStemPreview(stem: string, maxLength = 120): string {
  const cleaned = stem
    .replace(/\$\$([\s\S]*?)\$\$/g, ' $1 ')
    .replace(/(?<!\\)\$([^$\n]+?)\$/g, '$1')
    .replace(/\\(?:left|right)\b/g, '')
    .replace(/\s+/g, ' ')
    .trim()
  if (!cleaned) return 'Câu hỏi (xem chi tiết)'
  if (cleaned.length <= maxLength) return cleaned
  const slice = cleaned.slice(0, Math.max(1, maxLength - 1))
  const lastSpace = slice.lastIndexOf(' ')
  const trimmed = lastSpace > Math.floor(maxLength * 0.6) ? slice.slice(0, lastSpace) : slice
  return `${trimmed.replace(/[,;:\s]+$/, '')}…`
}

export function buildOverviewItems(
  questions: OverviewQuestionInput[],
  answers: Record<string, string>,
  marked: string[],
  currentIndex: number,
): OverviewItem[] {
  const markedSet = new Set(marked)
  return questions.map((question, index) => {
    const chosenOptionId = answers[question.id] ?? null
    const chosenIndex = chosenOptionId ? question.options.findIndex(opt => opt.id === chosenOptionId) : -1
    const chosenLabel = chosenIndex >= 0 ? optionLetter(chosenIndex) : chosenOptionId
    return {
      index,
      numberLabel: String(index + 1).padStart(2, '0'),
      questionId: question.id,
      stemPreview: formatStemPreview(question.stem),
      answered: chosenOptionId !== null,
      chosenOptionId,
      chosenLabel,
      marked: markedSet.has(question.id),
      current: index === currentIndex,
      hasFigures: Boolean(question.assets && question.assets.length > 0),
    }
  })
}

export function filterOverviewItems(items: OverviewItem[], filter: OverviewFilter): OverviewItem[] {
  if (filter === 'all') return items
  if (filter === 'unanswered') return items.filter(item => !item.answered)
  if (filter === 'marked') return items.filter(item => item.marked)
  return items.filter(item => item.answered)
}

export function summarizeOverview(items: OverviewItem[]): OverviewSummary {
  let answered = 0
  let marked = 0
  for (const item of items) {
    if (item.answered) answered += 1
    if (item.marked) marked += 1
  }
  return {
    total: items.length,
    answered,
    unanswered: items.length - answered,
    marked,
  }
}
