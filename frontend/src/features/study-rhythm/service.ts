import { ApiError } from '../../lib/api'
import { fetchStudyRhythm } from './api'
import type { StudyRhythmData } from './types'

const key = (value: unknown): value is string => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value)
const count = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value) && value >= 0

export async function loadStudyRhythm(year: number | undefined, signal: AbortSignal): Promise<StudyRhythmData> {
  const data = await fetchStudyRhythm(year, signal)
  const summary = data?.summary
  if (data?.source !== 'server' || !key(data.today) || !Number.isInteger(data.year)
    || !Array.isArray(data.availableYears) || !data.availableYears.length || !data.availableYears.every(Number.isInteger)
    || !summary || ![summary.learned, summary.streak, summary.best].every(count)
    || !key(summary.weekStart) || !Array.isArray(summary.weekDays) || summary.weekDays.length !== 7 || !summary.weekDays.every(key)
    || !Array.isArray(data.days) || !data.days.every(day => key(day.date) && Array.isArray(day.activities)
      && day.activities.every(item => typeof item.id === 'string' && typeof item.title === 'string' && count(item.activeSeconds)
        && ['completed', 'in-progress', 'ended'].includes(item.status) && typeof item.validCompletion === 'boolean'))) {
    throw new ApiError('Nhịp học tạm thời chưa khả dụng. Vui lòng thử lại sau.', 502)
  }
  if (year === undefined) {
    // Current spans two calendar years. Both requests remain scoped to /me.
    const previous = await loadStudyRhythm(Number(data.today.slice(0, 4)) - 1, signal)
    const days = new Map(previous.days.map(day => [day.date, day]))
    for (const day of data.days) days.set(day.date, day)
    return { ...data, days: [...days.values()].sort((a, b) => a.date.localeCompare(b.date)) }
  }
  return data
}
