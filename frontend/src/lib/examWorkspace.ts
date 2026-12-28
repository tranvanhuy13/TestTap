const MARKED_STORAGE_PREFIX = 'testtap:marked:'

function storageKey(attemptId: string): string {
  return `${MARKED_STORAGE_PREFIX}${attemptId}`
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

export function saveMarkedQuestions(attemptId: string, marked: string[], storage: Pick<Storage, 'setItem' | 'removeItem'> | undefined = typeof window !== 'undefined' ? window.localStorage : undefined): void {
  if (!attemptId || !storage) return
  try {
    if (!marked.length) storage.removeItem(storageKey(attemptId))
    else storage.setItem(storageKey(attemptId), JSON.stringify([...new Set(marked)]))
  } catch {
    // Ignore storage quota / private mode failures.
  }
}

export function clearMarkedQuestions(attemptId: string, storage: Pick<Storage, 'removeItem'> | undefined = typeof window !== 'undefined' ? window.localStorage : undefined): void {
  if (!attemptId || !storage) return
  try {
    storage.removeItem(storageKey(attemptId))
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
