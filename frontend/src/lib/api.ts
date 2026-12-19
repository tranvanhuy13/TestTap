import type { Attempt, Exam, Result } from '../types'

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); this.name = 'ApiError' }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init, credentials: 'same-origin', headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new Event('testtap:unauthorized'))
    const error = await response.json().catch(() => ({})) as { message?: string }
    throw new ApiError(error.message ?? 'Không thể kết nối. Hãy thử lại.', response.status)
  }
  return response.json() as Promise<T>
}

export const api = {
  me: (signal?: AbortSignal) => request<{ user: User | null }>('/auth/me', { signal }),
  google: (returnTo: string) => request<{ url: string }>(`/auth/google/start?redirect=false&returnTo=${encodeURIComponent(returnTo)}`),
  logout: () => request<{ signedOut: boolean }>('/auth/logout', { method: 'POST' }),
  history: (offset = 0, signal?: AbortSignal, filters = '') => request<{ items: Result[]; total: number; availableSubjects: string[] }>(`/me/attempts?offset=${offset}&limit=20&${filters}`, { signal }),
  statistics: (signal?: AbortSignal, filters = '') => request<Statistics>(`/me/statistics?${filters}`, { signal }),
  exams: (signal?: AbortSignal) => request<Exam[]>('/exams', { signal }),
  exam: (id: string, signal?: AbortSignal) => request<Exam>(`/exams/${id}`, { signal }),
  start: (id: string) => request<Attempt>('/attempts', { method: 'POST', body: JSON.stringify({ examId: id }) }),
  attempt: (id: string, signal?: AbortSignal) => request<Attempt>(`/attempts/${id}`, { signal }),
  answer: (id: string, questionId: string, optionId: string) => request<{ saved: boolean }>(`/attempts/${id}/answers`, { method: 'PUT', body: JSON.stringify({ questionId, optionId }) }),
  submit: (id: string) => request<Result>(`/attempts/${id}/submit`, { method: 'POST' }),
  result: (id: string, signal?: AbortSignal) => request<Result>(`/attempts/${id}/result`, { signal }),
}

export interface User { id: string; name: string; email: string }
export interface Statistics {
  submittedCount: number; averageScore: number | null; totalSeconds: number; totalQuestions: number; correctCount: number; incorrectCount: number; unansweredCount: number; availableSubjects: string[]
  bySubject: { subject: string; submittedCount: number; averageScore: number }[]
  recentAttempts: { id: string; title: string; score: number; submittedAt: string }[]
}

export function timeLabel(seconds: number) {
  return `${String(Math.floor(Math.max(0, seconds) / 60)).padStart(2, '0')}:${String(Math.max(0, seconds) % 60).padStart(2, '0')}`
}

export function categoryLabel(category: string) {
  return ({ reading: 'Đọc hiểu', grammar: 'Ngữ pháp', vocabulary: 'Từ vựng' } as Record<string, string>)[category] ?? category
}
