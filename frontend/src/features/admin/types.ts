import type { Result } from '../../types'

export interface Member {
  id: string; name: string; email: string; role: 'admin' | 'user'
  status: 'active' | 'locked'; joinedAt: string | null; lastActiveAt: string | null
  completedCount: number; averageScore: number | null; bestScore: number | null
}
export interface AdminAttempt {
  id: string; user: Pick<Member, 'id' | 'name' | 'email'>
  exam: { id: string; title: string; subject: string; version: number }
  status: 'in_progress' | 'submitted' | 'expired'
  startedAt: string; submittedAt: string | null; elapsedSeconds: number | null
  score: number | null; correct: number | null; incorrect: number | null; unanswered: number | null
}
export interface AuditEntry {
  id: string; actor: { id: string; name: string }; target: { id: string; name: string }
  action: 'lock_user' | 'unlock_user'; reason: string; createdAt: string
}
export interface Page<T> { items: T[]; total: number; offset: number; limit: number }
export interface MembersPage extends Page<Member> {
  summary: { total: number; active: number; withoutAttempts: number; locked: number }
}
export interface AttemptsPage extends Page<AdminAttempt> {
  summary: { total: number; completed: number; averageScore: number | null; inProgress: number }
}
export interface MemberDetail { member: Member; recentAttempts: AdminAttempt[] }
export interface AttemptDetail { attempt: AdminAttempt; result: Result | null }
export interface AdminFeedbackItem {
  id: string
  attemptId: string | null
  examTitle: string
  rating: number
  criteriaComments: Record<string, string>
  comment: string | null
  email: string | null
  user: Pick<Member, 'id' | 'name' | 'email'> | null
  isGuest: boolean
  createdAt: string
}
export interface FeedbackPage extends Page<AdminFeedbackItem> {
  summary: { total: number; averageRating: number | null; withEmail: number; lowRating: number }
}
