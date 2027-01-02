import type { Attempt, Exam, FeedbackDismissResponse, FeedbackPrompt, FeedbackSubmitPayload, FeedbackSubmitResponse, Result, StartOptions, SubjectMeta } from '../types'

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) { super(message); this.name = 'ApiError'; this.status = status }
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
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

const reportUnavailable = 'Báo cáo tạm thời chưa khả dụng. Vui lòng thử lại sau.'

function requireReportSubjects<T extends { availableSubjects: string[] }>(data: T): T {
  // Older APIs accept unknown query parameters but return unfiltered reports.
  if (!Array.isArray(data.availableSubjects) || !data.availableSubjects.every(subject => typeof subject === 'string')) {
    throw new ApiError(reportUnavailable, 502)
  }
  return data
}

export function requireStatistics(data: Statistics): Statistics {
  requireReportSubjects(data)
  if (![data.incorrectCount, data.unansweredCount].every(count => Number.isSafeInteger(count) && count >= 0)) {
    throw new ApiError(reportUnavailable, 502)
  }
  return data
}

export const api = {
  me: (signal?: AbortSignal) => request<{ user: User | null }>('/auth/me', { signal }),
  google: (returnTo: string) => request<{ url: string }>(`/auth/google/start?redirect=false&returnTo=${encodeURIComponent(returnTo)}`),
  logout: () => request<{ signedOut: boolean }>('/auth/logout', { method: 'POST' }),
  history: (offset = 0, signal?: AbortSignal, filters = '') => request<{ items: Result[]; total: number; availableSubjects: string[] }>(`/me/attempts?offset=${offset}&limit=20&${filters}`, { signal }).then(requireReportSubjects),
  statistics: (signal?: AbortSignal, filters = '') => request<Statistics>(`/me/statistics?${filters}`, { signal }).then(requireStatistics),
  subjects: (signal?: AbortSignal) => request<SubjectMeta[]>('/meta/subjects', { signal }),
  exams: (signal?: AbortSignal) => request<Exam[]>('/exams', { signal }),
  exam: (id: string, signal?: AbortSignal) => request<Exam>(`/exams/${id}`, { signal }),
  start: (id: string, options?: StartOptions) => request<Attempt>('/attempts', { method: 'POST', body: JSON.stringify({ examId: id, ...options }) }),
  attempt: (id: string, signal?: AbortSignal) => request<Attempt>(`/attempts/${id}`, { signal }),
  answer: (id: string, questionId: string, optionId: string) => request<{ saved: boolean }>(`/attempts/${id}/answers`, { method: 'PUT', body: JSON.stringify({ questionId, optionId }) }),
  submit: (id: string) => request<Result>(`/attempts/${id}/submit`, { method: 'POST' }),
  result: (id: string, signal?: AbortSignal) => request<Result>(`/attempts/${id}/result`, { signal }),
  feedbackEligibility: (attemptId: string, signal?: AbortSignal) => request<FeedbackPrompt>(`/feedback/eligibility?attemptId=${encodeURIComponent(attemptId)}`, { signal }),
  submitFeedback: (payload: FeedbackSubmitPayload) => request<FeedbackSubmitResponse>('/feedback', { method: 'POST', body: JSON.stringify(payload) }),
  dismissFeedback: (attemptId: string, promptVersion = 'v1') => request<FeedbackDismissResponse>('/feedback/dismiss', { method: 'POST', body: JSON.stringify({ attemptId, promptVersion }) }),
}

export interface User { id: string; name: string; email: string; role: 'admin' | 'user' }
export interface RecommendedExam {
  id: string
  title: string
  subject: string
  category: string
  questionCount: number
  durationSeconds: number
}
export interface CategoryStat {
  subject: string
  category: string
  submittedCount: number
  totalQuestions: number
  correctCount: number
  incorrectCount: number
  unansweredCount: number
  accuracyPercent: number
  averageScore: number
  avgSecondsPerQuestion: number | null
}
export interface WeakArea extends CategoryStat {
  recommendedExams: RecommendedExam[]
}
export interface Statistics {
  submittedCount: number; averageScore: number | null; totalSeconds: number; totalQuestions: number; correctCount: number; incorrectCount: number; unansweredCount: number; availableSubjects: string[]
  avgSecondsPerQuestion?: number | null
  bySubject: { subject: string; submittedCount: number; averageScore: number }[]
  byCategory?: CategoryStat[]
  weakAreas?: WeakArea[]
  recentAttempts: { id: string; title: string; score: number; submittedAt: string }[]
}

export function timeLabel(seconds: number) {
  return `${String(Math.floor(Math.max(0, seconds) / 60)).padStart(2, '0')}:${String(Math.max(0, seconds) % 60).padStart(2, '0')}`
}

export function categoryLabel(category: string) {
  return ({
    reading: 'Đọc hiểu',
    grammar: 'Ngữ pháp',
    vocabulary: 'Từ vựng',
    calculus: 'Giải tích & Hàm số',
    algebra: 'Đại số & Số phức',
    geometry: 'Hình học & Oxyz',
    probability: 'Tổ hợp & Xác suất',
    mechanics: 'Dao động & Sóng cơ',
    electricity: 'Điện xoay chiều & Từ trường',
    optics: 'Sóng ánh sáng & Lượng tử',
    nuclear: 'Vật lý hạt nhân',
    organic: 'Hóa hữu cơ',
    inorganic: 'Hóa vô cơ & Kim loại',
    equilibrium: 'Điện li & Cân bằng',
    electrochemistry: 'Điện hóa & Ăn mòn',
    genetics: 'Di truyền học',
    evolution: 'Tiến hóa & Sinh thái',
    vietnam_history: 'Lịch sử Việt Nam',
    world_history: 'Lịch sử Thế giới',
    physical_geo: 'Địa lý tự nhiên',
    economic_geo: 'Địa lý kinh tế - xã hội',
    general: 'Tổng hợp',
  } as Record<string, string>)[category] ?? category
}
