import { ApiError, request } from '../../lib/api'
import { isOngoing, isPopular, isRecent } from './model'
import type { OngoingAttempt, PopularExams, PopularPeriod, RecentExam } from './types'

const unavailable = 'Mục này đang được chuẩn bị. Bạn vẫn có thể chọn đề ở thư viện bên dưới.'
function valid(condition: boolean): asserts condition {
  if (!condition) throw new ApiError('Dữ liệu chưa khả dụng. Vui lòng thử lại sau.', 502)
}
async function discoveryRequest(path: string, signal: AbortSignal) {
  try { return await request<unknown>(path, { signal }) }
  catch (error) {
    if (error instanceof ApiError && [404, 405, 501].includes(error.status)) throw new ApiError(unavailable, error.status)
    throw error
  }
}
export async function loadPopular(period: PopularPeriod, signal: AbortSignal): Promise<PopularExams> {
  const data = await discoveryRequest(`/exams/popular?period=${period}`, signal)
  valid(isPopular(data, period))
  const result = data as PopularExams
  return result
}
export async function loadRecent(signal: AbortSignal): Promise<RecentExam[]> {
  const data = await discoveryRequest('/me/recent-exams?limit=20', signal)
  valid(isRecent(data))
  return (data as { items: RecentExam[] }).items
}
export async function loadOngoing(signal: AbortSignal): Promise<{ items: OngoingAttempt[]; serverNow: string }> {
  const data = await discoveryRequest('/me/in-progress-attempts?limit=20', signal)
  valid(isOngoing(data))
  return data as unknown as { items: OngoingAttempt[]; serverNow: string }
}
export const recordRecent = (examId: string, signal: AbortSignal) => request(`/me/recent-exams/${encodeURIComponent(examId)}`, { method: 'POST', signal })
