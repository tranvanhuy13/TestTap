import { request } from '../../lib/api'
import type { CreateStudySessionPayload, StudyCheckResponse, StudySession } from './types'

export function createStudySession(payload: CreateStudySessionPayload): Promise<StudySession> {
  return request<StudySession>('/study-sessions', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function getStudySession(id: string, signal?: AbortSignal): Promise<StudySession> {
  return request<StudySession>(`/study-sessions/${encodeURIComponent(id)}`, { signal })
}

export function checkStudyQuestion(
  id: string,
  questionId: string,
  optionId: string,
): Promise<StudyCheckResponse> {
  return request<StudyCheckResponse>(`/study-sessions/${encodeURIComponent(id)}/check`, {
    method: 'POST',
    body: JSON.stringify({ questionId, optionId }),
  })
}
