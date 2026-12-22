import { calendarDays, shiftDay } from './model'
import type { StudyRhythmData } from './types'

export function createFixture(today: string, empty: boolean): StudyRhythmData {
  return { source: 'mock', today, days: empty ? [] : calendarDays(`${Number(today.slice(0, 4)) - 1}-01-01`, today).map((date, index) => ({
    date,
    activities: date === today ? [
      { id: `demo-${date}-1`, title: 'Đọc hiểu · Bài minh họa', activeSeconds: 1200, status: 'completed' as const, validCompletion: true },
      { id: `demo-${date}-2`, title: 'Ngữ pháp · Bài minh họa', activeSeconds: 900, status: 'in-progress' as const, validCompletion: false },
    ] : date === shiftDay(today, -1) || index % 5 === 0 ? [
      { id: `demo-${date}`, title: 'Từ vựng · Bài minh họa', activeSeconds: 1500, status: 'in-progress' as const, validCompletion: false },
    ] : index % 3 === 0 ? [] : [
      { id: `demo-${date}`, title: 'Luyện tập · Bài minh họa', activeSeconds: [30, 600, 1200, 2400, 4200][index % 5], status: 'completed' as const, validCompletion: true },
    ],
  })) }
}
