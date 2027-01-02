import { request } from '../../lib/api.ts'
import type { QuestionReportReason, QuestionReportStatus } from './model.ts'

export interface QuestionReportPayload {
  attemptId: string
  questionId: string
  questionNumber?: number
  reason: QuestionReportReason
  detail?: string | null
}

export interface QuestionReportResponse {
  id: string
  saved: boolean
  alreadyReported: boolean
  status: QuestionReportStatus
}

export function submitQuestionReport(payload: QuestionReportPayload): Promise<QuestionReportResponse> {
  return request<QuestionReportResponse>('/question-reports', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}
