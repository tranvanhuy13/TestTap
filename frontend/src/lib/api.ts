import type { Attempt, Exam, Result } from '../types'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init, headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!response.ok) {
    const error = await response.json().catch(() => ({})) as { message?: string }
    throw new Error(error.message ?? 'Không thể kết nối. Hãy thử lại.')
  }
  return response.json() as Promise<T>
}

export const api = {
  exams: (signal?: AbortSignal) => request<Exam[]>('/exams', { signal }),
  exam: (id: string, signal?: AbortSignal) => request<Exam>(`/exams/${id}`, { signal }),
  start: (id: string) => request<Attempt>('/attempts', { method: 'POST', body: JSON.stringify({ examId: id }) }),
  attempt: (id: string, signal?: AbortSignal) => request<Attempt>(`/attempts/${id}`, { signal }),
  answer: (id: string, questionId: string, optionId: string) => request<{ saved: boolean }>(`/attempts/${id}/answers`, { method: 'PUT', body: JSON.stringify({ questionId, optionId }) }),
  submit: (id: string) => request<Result>(`/attempts/${id}/submit`, { method: 'POST' }),
  result: (id: string, signal?: AbortSignal) => request<Result>(`/attempts/${id}/result`, { signal }),
}

export function timeLabel(seconds: number) {
  return `${String(Math.floor(Math.max(0, seconds) / 60)).padStart(2, '0')}:${String(Math.max(0, seconds) % 60).padStart(2, '0')}`
}

export function categoryLabel(category: string) {
  return ({ reading: 'Đọc hiểu', grammar: 'Ngữ pháp', vocabulary: 'Từ vựng' } as Record<string, string>)[category] ?? category
}
