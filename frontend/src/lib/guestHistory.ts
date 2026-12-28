import type { Result } from '../types'

const GUEST_HISTORY_KEY = 'testtap:guest-history'
const MAX_GUEST_ITEMS = 10

export interface GuestHistoryItem {
  id: string
  examId: string
  examTitle: string
  correct: number
  total: number
  score?: number
  submittedAt: string
}

function defaultStorage(): Pick<Storage, 'getItem' | 'setItem' | 'removeItem'> | undefined {
  return typeof window !== 'undefined' ? window.localStorage : undefined
}

export function loadGuestHistory(storage: Pick<Storage, 'getItem'> | undefined = defaultStorage()): GuestHistoryItem[] {
  if (!storage) return []
  try {
    const raw = storage.getItem(GUEST_HISTORY_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return parsed.filter((item): item is GuestHistoryItem => (
      typeof item === 'object' && item !== null
      && typeof item.id === 'string' && item.id.length > 0
      && typeof item.examId === 'string'
      && typeof item.examTitle === 'string'
      && typeof item.correct === 'number'
      && typeof item.total === 'number'
      && typeof item.submittedAt === 'string'
    )).slice(0, MAX_GUEST_ITEMS)
  } catch {
    return []
  }
}

export function recordGuestResult(
  result: Pick<Result, 'id' | 'accountOwned' | 'correct' | 'questions' | 'score' | 'submittedAt'> & { exam: Pick<Result['exam'], 'id' | 'title'> },
  storage: Pick<Storage, 'getItem' | 'setItem'> | undefined = defaultStorage(),
): GuestHistoryItem[] {
  if (!storage || result.accountOwned) return loadGuestHistory(storage)
  const entry: GuestHistoryItem = {
    id: result.id,
    examId: result.exam.id,
    examTitle: result.exam.title,
    correct: result.correct,
    total: result.questions.length,
    ...(result.score !== undefined ? { score: result.score } : {}),
    submittedAt: result.submittedAt,
  }
  const next = [entry, ...loadGuestHistory(storage).filter(item => item.id !== entry.id)].slice(0, MAX_GUEST_ITEMS)
  try {
    storage.setItem(GUEST_HISTORY_KEY, JSON.stringify(next))
  } catch {
    // Ignore storage quota / private mode errors.
  }
  return next
}

export function clearGuestHistory(storage: Pick<Storage, 'removeItem'> | undefined = defaultStorage()): void {
  if (!storage) return
  try {
    storage.removeItem(GUEST_HISTORY_KEY)
  } catch {
    // Ignore storage errors.
  }
}
