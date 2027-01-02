import { request } from '../../lib/api.ts'
import type { Attempt } from '../../types'
import { isWrongQuestionsResponse, type WrongQuestionsResponse } from './model.ts'

export function retryWrongFromAttempt(attemptId: string): Promise<Attempt> {
  return request<Attempt>(`/attempts/${encodeURIComponent(attemptId)}/retry-wrong`, {
    method: 'POST',
  })
}

export async function fetchWrongQuestions(
  subject = '',
  signal?: AbortSignal,
): Promise<WrongQuestionsResponse | null> {
  const query = subject ? `?subject=${encodeURIComponent(subject)}` : ''
  try {
    const response = await fetch(`/api/me/wrong-questions${query}`, {
      credentials: 'same-origin',
      signal,
    })
    if (!response.ok) return null
    const data: unknown = await response.json().catch(() => null)
    return isWrongQuestionsResponse(data) ? data : null
  } catch {
    return null
  }
}

export function retryWrongByExam(examId: string): Promise<Attempt> {
  return request<Attempt>('/me/wrong-questions/retry', {
    method: 'POST',
    body: JSON.stringify({ examId }),
  })
}
