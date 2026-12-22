import type { StudyDay } from './types'

export const dateKey = (now: Date) => new Date(now.getTime() + 7 * 3600_000).toISOString().slice(0, 10)
export const shiftDay = (key: string, amount: number) => new Date(Date.parse(`${key}T00:00:00Z`) + amount * 86400_000).toISOString().slice(0, 10)
export const weekday = (key: string) => (new Date(`${key}T00:00:00Z`).getUTCDay() + 6) % 7
export const secondsFor = (day?: StudyDay) => day?.activities.reduce((sum, item) => sum + item.activeSeconds, 0) ?? 0
export const completedFor = (day?: StudyDay) => day?.activities.filter(item => item.status === 'completed' && item.validCompletion).length ?? 0
export const heatLevel = (seconds: number) => seconds <= 0 ? 0 : seconds < 900 ? 1 : seconds < 1800 ? 2 : seconds < 3600 ? 3 : 4
export const minutesLabel = (seconds: number) => seconds > 0 && seconds < 60 ? '<1 phút' : `${Math.floor(seconds / 60).toLocaleString('vi-VN')} phút`
export function calendarDays(start: string, end: string) {
  const days: string[] = []
  for (let date = start; date <= end; date = shiftDay(date, 1)) days.push(date)
  return days
}
export function calendarRange(today: string, period: string) {
  if (period !== 'current') return { start: `${period}-01-01`, end: `${period}-12-31` }
  const year = Number(today.slice(0, 4)) - 1
  const month = Number(today.slice(5, 7))
  const day = Math.min(Number(today.slice(8, 10)), new Date(Date.UTC(year, month, 0)).getUTCDate())
  return { start: `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`, end: today }
}

export function calendarMonths(start: string, end: string) {
  const groups: { month: string; dates: string[] }[] = []
  for (const date of calendarDays(start, end)) {
    const month = date.slice(0, 7)
    if (groups.at(-1)?.month !== month) groups.push({ month, dates: [] })
    groups.at(-1)!.dates.push(date)
  }
  return groups
}
export function summarize(days: StudyDay[], today: string) {
  const valid = new Set(days.filter(day => day.date <= today && completedFor(day) > 0).map(day => day.date))
  const weekStart = shiftDay(today, -weekday(today))
  let streak = 0, best = 0, run = 0, previous = ''
  for (const date of [...valid].sort()) {
    run = previous && shiftDay(previous, 1) === date ? run + 1 : 1
    best = Math.max(best, run); previous = date
  }
  for (let date = valid.has(today) ? today : shiftDay(today, -1); valid.has(date); date = shiftDay(date, -1)) streak++
  return { weekStart, weekDays: calendarDays(weekStart, shiftDay(weekStart, 6)), learned: [...valid].filter(date => date >= weekStart && date <= today).length, streak, best }
}
