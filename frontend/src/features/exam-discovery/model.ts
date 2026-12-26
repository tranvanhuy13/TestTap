import type { Exam } from '../../types'

const record = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object' && !Array.isArray(v)
const text = (v: unknown): v is string => typeof v === 'string' && v.length > 0
const date = (v: unknown): v is string => text(v) && Number.isFinite(Date.parse(v))
const count = (v: unknown): v is number => typeof v === 'number' && Number.isSafeInteger(v) && v >= 0
function exam(v: unknown): v is Exam {
  return record(v) && text(v.id) && text(v.title) && text(v.category) && typeof v.description === 'string'
    && count(v.questionCount) && count(v.durationSeconds) && typeof v.source === 'string'
}

export function isPopular(data: unknown, period: string): boolean {
  return record(data) && data.period === period && data.timezone === 'Asia/Ho_Chi_Minh' && date(data.generatedAt)
    && (data.periodStart === null || date(data.periodStart)) && (data.periodEnd === null || date(data.periodEnd))
    && (period === 'all' || (date(data.periodStart) && date(data.periodEnd) && Date.parse(data.periodStart) < Date.parse(data.periodEnd)))
    && Array.isArray(data.items) && data.items.length <= 5 && data.items.every(item => record(item) && exam(item.exam) && count(item.attemptCount) && item.attemptCount > 0)
    && new Set(data.items.map(item => (item as { exam: Exam }).exam.id)).size === data.items.length
}
export function isRecent(data: unknown): boolean {
  return record(data) && Array.isArray(data.items) && data.items.length <= 20
    && data.items.every(item => record(item) && exam(item.exam) && date(item.lastViewedAt))
    && new Set(data.items.map(item => (item as { exam: Exam }).exam.id)).size === data.items.length
}
export function isOngoing(data: unknown): boolean {
  return record(data) && date(data.serverNow) && Array.isArray(data.items) && data.items.length <= 20
    && data.items.every(item => record(item) && text(item.id) && exam(item.exam) && count(item.answeredCount)
      && count(item.questionCount) && item.questionCount > 0 && item.answeredCount <= item.questionCount && date(item.endsAt))
    && new Set(data.items.map(item => (item as { id: string }).id)).size === data.items.length
}
