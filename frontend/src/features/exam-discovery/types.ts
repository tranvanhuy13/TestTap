import type { Exam, Practice } from '../../types'

export type PopularPeriod = 'day' | 'week' | 'all'
export interface PopularExams {
  period: PopularPeriod
  timezone: 'Asia/Ho_Chi_Minh'
  periodStart: string | null
  periodEnd: string | null
  generatedAt: string
  items: { exam: Exam; attemptCount: number }[]
}
export interface RecentExam { exam: Exam; lastViewedAt: string }
export interface OngoingAttempt {
  practice?: Practice
  id: string; exam: Exam; answeredCount: number; questionCount: number; endsAt: string
}
