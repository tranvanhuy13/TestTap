const MARKED_STORAGE_PREFIX = 'testtap:marked:'
const MARKED_INDEX_KEY = 'testtap:marked:index'
export const MAX_MARKED_ATTEMPTS = 30

type MarkedWriteStorage = Pick<Storage, 'setItem' | 'removeItem'> & Partial<Pick<Storage, 'getItem'>>
type MarkedClearStorage = Pick<Storage, 'removeItem'> & Partial<Pick<Storage, 'getItem' | 'setItem'>>

function storageKey(attemptId: string): string {
  return `${MARKED_STORAGE_PREFIX}${attemptId}`
}

function readMarkedIndex(storage: Partial<Pick<Storage, 'getItem'>>): string[] {
  if (typeof storage.getItem !== 'function') return []
  try {
    const raw = storage.getItem(MARKED_INDEX_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return [...new Set(parsed.filter((item): item is string => typeof item === 'string' && item.length > 0))]
  } catch {
    return []
  }
}

function writeMarkedIndex(
  index: string[],
  storage: Partial<Pick<Storage, 'setItem' | 'removeItem'>>,
): void {
  if (index.length === 0) {
    storage.removeItem?.(MARKED_INDEX_KEY)
  } else {
    storage.setItem?.(MARKED_INDEX_KEY, JSON.stringify(index))
  }
}

export function loadMarkedQuestions(attemptId: string, storage: Pick<Storage, 'getItem'> | undefined = typeof window !== 'undefined' ? window.localStorage : undefined): string[] {
  if (!attemptId || !storage) return []
  try {
    const raw = storage.getItem(storageKey(attemptId))
    if (!raw) return []
    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return [...new Set(parsed.filter((item): item is string => typeof item === 'string' && item.length > 0))]
  } catch {
    return []
  }
}

export function saveMarkedQuestions(
  attemptId: string,
  marked: string[],
  storage: MarkedWriteStorage | undefined = typeof window !== 'undefined' ? window.localStorage : undefined,
  maxAttempts = MAX_MARKED_ATTEMPTS,
): void {
  if (!attemptId || !storage) return
  try {
    const unique = [...new Set(marked.filter((item): item is string => typeof item === 'string' && item.length > 0))]
    if (!unique.length) {
      storage.removeItem(storageKey(attemptId))
      if (typeof storage.getItem === 'function') {
        writeMarkedIndex(readMarkedIndex(storage).filter(id => id !== attemptId), storage)
      }
      return
    }
    storage.setItem(storageKey(attemptId), JSON.stringify(unique))
    if (typeof storage.getItem === 'function') {
      const limit = Math.max(1, maxAttempts)
      const nextIndex = [attemptId, ...readMarkedIndex(storage).filter(id => id !== attemptId)]
      const kept = nextIndex.slice(0, limit)
      for (const evicted of nextIndex.slice(limit)) {
        storage.removeItem(storageKey(evicted))
      }
      writeMarkedIndex(kept, storage)
    }
  } catch {
    // Ignore storage quota / private mode failures.
  }
}

export function clearMarkedQuestions(attemptId: string, storage: MarkedClearStorage | undefined = typeof window !== 'undefined' ? window.localStorage : undefined): void {
  if (!attemptId || !storage) return
  try {
    storage.removeItem(storageKey(attemptId))
    if (typeof storage.getItem === 'function') {
      writeMarkedIndex(readMarkedIndex(storage).filter(id => id !== attemptId), storage)
    }
  } catch {
    // Ignore storage failures.
  }
}

export function submitConfirmSummary(blankCount: number, markedCount: number): { title: string; description: string } {
  if (blankCount > 0 && markedCount > 0) {
    return {
      title: `Bạn còn ${blankCount} câu chưa trả lời và ${markedCount} câu đã đánh dấu`,
      description: 'Câu chưa trả lời sẽ không có điểm. Bạn có thể quay lại kiểm tra các câu đã đánh dấu hoặc nộp để xem lời giải.',
    }
  }
  if (blankCount > 0) {
    return {
      title: `Bạn còn ${blankCount} câu chưa trả lời`,
      description: 'Câu chưa trả lời sẽ không có điểm. Bạn có thể quay lại làm tiếp hoặc nộp để xem lời giải.',
    }
  }
  if (markedCount > 0) {
    return {
      title: `Bạn còn ${markedCount} câu đã đánh dấu xem lại`,
      description: 'Bạn đã trả lời tất cả câu hỏi. Bạn có thể xem lại các câu đã đánh dấu hoặc nộp bài ngay.',
    }
  }
  return {
    title: 'Bạn đã sẵn sàng nộp bài?',
    description: 'Sau khi nộp, bạn có thể xem điểm và lời giải chi tiết cho từng câu.',
  }
}
