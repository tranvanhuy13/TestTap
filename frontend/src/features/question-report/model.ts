export const QUESTION_REPORT_MAX_DETAIL = 500

export type QuestionReportReason =
  | 'wrong_answer'
  | 'typo_or_formula'
  | 'unclear_explanation'
  | 'broken_image'
  | 'other'

export type QuestionReportStatus = 'open' | 'resolved' | 'dismissed'

export interface QuestionReportReasonOption {
  id: QuestionReportReason
  label: string
  description: string
}

export const QUESTION_REPORT_REASONS: readonly QuestionReportReasonOption[] = [
  {
    id: 'wrong_answer',
    label: 'Đáp án chưa chính xác',
    description: 'Đáp án công bố khác với đáp án đúng của câu hỏi',
  },
  {
    id: 'typo_or_formula',
    label: 'Lỗi chính tả hoặc công thức',
    description: 'Sai ký tự, mất dấu hoặc công thức Toán/Lý/Hóa hiển thị lỗi',
  },
  {
    id: 'unclear_explanation',
    label: 'Lời giải chưa rõ ràng',
    description: 'Giải thích thiếu bước, khó hiểu hoặc chưa khớp câu hỏi',
  },
  {
    id: 'broken_image',
    label: 'Hình ảnh / biểu đồ bị lỗi',
    description: 'Hình minh họa không tải được, bị mờ hoặc sai nội dung',
  },
  {
    id: 'other',
    label: 'Lỗi khác',
    description: 'Vấn đề khác về câu hỏi hoặc các phương án trả lời',
  },
] as const

const REASON_SET = new Set<string>(QUESTION_REPORT_REASONS.map(option => option.id))

export function isValidReportReason(value: unknown): value is QuestionReportReason {
  return typeof value === 'string' && REASON_SET.has(value)
}

export function cleanReportDetail(value: string): string | null {
  const trimmed = value.trim()
  return trimmed.length > 0 ? trimmed.slice(0, QUESTION_REPORT_MAX_DETAIL) : null
}

export function validateReportDetail(
  value: string,
): { ok: true; value: string | null } | { ok: false; error: string } {
  const trimmed = value.trim()
  if (trimmed.length > QUESTION_REPORT_MAX_DETAIL) {
    return {
      ok: false,
      error: `Ghi chú chi tiết không được vượt quá ${QUESTION_REPORT_MAX_DETAIL} ký tự.`,
    }
  }
  return { ok: true, value: trimmed.length > 0 ? trimmed : null }
}

export type ReportedByAttempt = Record<string, string[]>

export function isQuestionReported(
  state: ReportedByAttempt,
  attemptId: string,
  questionId: string,
): boolean {
  const list = state[attemptId]
  return Array.isArray(list) && list.includes(questionId)
}

export function markQuestionReported(
  state: ReportedByAttempt,
  attemptId: string,
  questionId: string,
): ReportedByAttempt {
  const existing = state[attemptId] ?? []
  if (existing.includes(questionId)) return state
  return {
    ...state,
    [attemptId]: [...existing, questionId],
  }
}

export function formatReportModalTitle(questionNumber: number): string {
  return `Báo lỗi câu ${questionNumber}`
}
