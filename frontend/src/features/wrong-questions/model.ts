import type { ContentFormat } from '../../types'

export interface WrongQuestionItem {
  questionId: string
  stem: string
  timesMissed: number
  wasUnanswered: boolean
}

export interface WrongQuestionExamGroup {
  examId: string
  examTitle: string
  subject: string
  category: string
  contentFormat?: ContentFormat
  wrongCount: number
  lastAttemptId: string
  lastSubmittedAt: string
  canRetry: boolean
  questions: WrongQuestionItem[]
}

export interface WrongQuestionsResponse {
  totalWrongQuestions: number
  totalExams: number
  availableSubjects: string[]
  items: WrongQuestionExamGroup[]
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isNonNegativeInt(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0
}

export function isWrongQuestionItem(value: unknown): value is WrongQuestionItem {
  if (!isRecord(value)) return false
  return (
    typeof value.questionId === 'string' &&
    value.questionId.length > 0 &&
    typeof value.stem === 'string' &&
    isNonNegativeInt(value.timesMissed) &&
    value.timesMissed >= 1 &&
    typeof value.wasUnanswered === 'boolean'
  )
}

export function isWrongQuestionExamGroup(value: unknown): value is WrongQuestionExamGroup {
  if (!isRecord(value)) return false
  if (
    value.contentFormat !== undefined &&
    value.contentFormat !== 'plain' &&
    value.contentFormat !== 'rich_v1'
  ) {
    return false
  }
  return (
    typeof value.examId === 'string' &&
    value.examId.length > 0 &&
    typeof value.examTitle === 'string' &&
    typeof value.subject === 'string' &&
    typeof value.category === 'string' &&
    isNonNegativeInt(value.wrongCount) &&
    typeof value.lastAttemptId === 'string' &&
    typeof value.lastSubmittedAt === 'string' &&
    typeof value.canRetry === 'boolean' &&
    Array.isArray(value.questions) &&
    value.questions.every(isWrongQuestionItem)
  )
}

export function isWrongQuestionsResponse(value: unknown): value is WrongQuestionsResponse {
  if (!isRecord(value)) return false
  return (
    isNonNegativeInt(value.totalWrongQuestions) &&
    isNonNegativeInt(value.totalExams) &&
    Array.isArray(value.availableSubjects) &&
    value.availableSubjects.every(subject => typeof subject === 'string') &&
    Array.isArray(value.items) &&
    value.items.every(isWrongQuestionExamGroup)
  )
}

export function retryWrongButtonLabel(wrongCount: number): string {
  if (!Number.isFinite(wrongCount) || wrongCount <= 0) return ''
  return `Làm lại ${Math.floor(wrongCount)} câu sai`
}

export function wrongReasonLabel(wasUnanswered: boolean): string {
  return wasUnanswered ? 'Bỏ trống' : 'Làm sai'
}

export function timesMissedLabel(timesMissed: number): string {
  const count = Math.max(1, Math.floor(timesMissed))
  return `Sai ${count} lần`
}

export function wrongNotebookSummary(data: Pick<WrongQuestionsResponse, 'totalWrongQuestions' | 'totalExams'>): string {
  return `${data.totalWrongQuestions} câu cần ôn · ${data.totalExams} đề`
}

export function truncateStem(stem: string, maxLength = 180): string {
  const normalized = stem.replace(/\s+/g, ' ').trim()
  if (normalized.length <= maxLength) return normalized
  return `${normalized.slice(0, Math.max(1, maxLength - 1)).trimEnd()}…`
}

export function toggleExpandedExam(expanded: ReadonlySet<string>, examId: string): Set<string> {
  const next = new Set(expanded)
  if (next.has(examId)) next.delete(examId)
  else next.add(examId)
  return next
}
