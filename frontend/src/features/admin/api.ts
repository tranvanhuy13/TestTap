import { ApiError, request } from '../../lib/api.ts'
import type { AttemptDetail, AttemptsPage, AuditEntry, FeedbackPage, Member, MemberDetail, MembersPage, Page } from './types'
import type { ReviewedQuestion } from '../../types'

const segment = encodeURIComponent
const unavailable = () => new ApiError('Dữ liệu quản trị chưa đúng định dạng. Vui lòng thử lại sau.', 502)
const count = (n: unknown) => typeof n === 'number' && Number.isSafeInteger(n) && n >= 0
const score = (n: unknown) => n === null || typeof n === 'number' && Number.isFinite(n) && n >= 0 && n <= 10
function reviewedQuestion(q: ReviewedQuestion): boolean {
  return !!q && typeof q.id === 'string' && typeof q.stem === 'string' && typeof q.explanation === 'string'
    && typeof q.correctOption === 'string' && (q.chosenOption === null || typeof q.chosenOption === 'string')
    && Array.isArray(q.options) && q.options.every(o => o && typeof o.id === 'string' && typeof o.text === 'string')
}
function member(data: Member): Member {
  if (!data || !['active', 'locked'].includes(data.status) || !['admin', 'user'].includes(data.role) || ![data.id, data.name, data.email].every(v => typeof v === 'string') || !(data.joinedAt === null || typeof data.joinedAt === 'string') || !count(data.completedCount) || !score(data.averageScore) || !score(data.bestScore)) throw unavailable()
  return data
}
function attempt(data: AttemptDetail['attempt']): AttemptDetail['attempt'] {
  if (!data || !['in_progress', 'submitted', 'expired'].includes(data.status) || !data.user || !data.exam || ![data.id, data.user.id, data.user.name, data.user.email, data.exam.title].every(v => typeof v === 'string') || !score(data.score) || data.status === 'in_progress' && data.score !== null) throw unavailable()
  return data
}
function paged<T extends Page<unknown>>(data: T): T {
  if (!data || !Array.isArray(data.items) || !count(data.total) || !count(data.offset) || !count(data.limit) || data.limit < 1) {
    throw unavailable()
  }
  return data
}
const read = <T>(path: string, signal: AbortSignal) => request<T>(path, { signal, cache: 'no-store' })

export const adminApi = {
  members: (query: string, signal: AbortSignal) => read<MembersPage>(`/admin/users?${query}`, signal).then(paged).then(data => {
    if (!data.summary || ![data.summary.total, data.summary.active, data.summary.withoutAttempts, data.summary.locked].every(count)) throw unavailable()
    data.items.forEach(member); return data
  }),
  member: (id: string, signal: AbortSignal) => read<MemberDetail>(`/admin/users/${segment(id)}`, signal).then(data => {
    member(data.member); if (data.member.id !== id || !Array.isArray(data.recentAttempts)) throw unavailable(); data.recentAttempts.forEach(a => { attempt(a); if (a.user.id !== id) throw unavailable() }); return data
  }),
  attempts: (query: string, signal: AbortSignal) => read<AttemptsPage>(`/admin/attempts?${query}`, signal).then(paged).then(data => {
    if (!data.summary || ![data.summary.total, data.summary.completed, data.summary.inProgress].every(count) || !score(data.summary.averageScore)) throw unavailable()
    data.items.forEach(attempt); return data
  }),
  attempt: (id: string, signal: AbortSignal) => read<AttemptDetail>(`/admin/attempts/${segment(id)}`, signal).then(data => {
    attempt(data.attempt)
    if (data.attempt.id !== id) throw unavailable()
    if (data.attempt.status === 'in_progress' && data.result !== null) throw unavailable()
    if (data.result && (data.result.id !== data.attempt.id || ![data.result.correct, data.result.incorrect, data.result.unanswered].every(count) || typeof data.result.passage !== 'string' || !Array.isArray(data.result.questions) || !data.result.questions.every(reviewedQuestion))) throw unavailable()
    return data
  }),
  audit: (query: string, signal: AbortSignal) => read<Page<AuditEntry>>(`/admin/audit?${query}`, signal).then(paged).then(data => {
    if (!data.items.every(e => e && ['lock_user', 'unlock_user'].includes(e.action) && e.actor && e.target && [e.id, e.actor.name, e.target.name, e.target.id, e.createdAt, e.reason].every(v => typeof v === 'string'))) throw unavailable()
    return data
  }),
  feedback: (query: string, signal: AbortSignal) => read<FeedbackPage>(`/admin/feedback?${query}`, signal).then(paged).then(data => {
    if (!data.summary || ![data.summary.total, data.summary.withEmail, data.summary.lowRating].every(count)) throw unavailable()
    return data
  }),
  status: (member: Member, reason: string, signal: AbortSignal) => request<{ member: Member }>(`/admin/users/${segment(member.id)}/status`, {
    method: 'PATCH', signal, body: JSON.stringify({ status: member.status === 'locked' ? 'active' : 'locked', reason, expectedStatus: member.status }),
  }),
}
