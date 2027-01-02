const ELIMINATED_STORAGE_PREFIX = 'testtap:eliminated:'

export type EliminatedMap = Record<string, string[]>

function storageKey(attemptId: string): string {
  return `${ELIMINATED_STORAGE_PREFIX}${attemptId}`
}

function defaultStorage(): Pick<Storage, 'getItem' | 'setItem' | 'removeItem'> | undefined {
  return typeof window !== 'undefined' ? window.localStorage : undefined
}

export function loadEliminatedOptions(
  attemptId: string,
  storage: Pick<Storage, 'getItem'> | undefined = defaultStorage(),
): EliminatedMap {
  if (!attemptId || !storage) return {}
  try {
    const raw = storage.getItem(storageKey(attemptId))
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {}
    const result: EliminatedMap = {}
    for (const [questionId, value] of Object.entries(parsed)) {
      if (!questionId || !Array.isArray(value)) continue
      const options = [...new Set(value.filter((item): item is string => typeof item === 'string' && item.length > 0))]
      if (options.length > 0) result[questionId] = options
    }
    return result
  } catch {
    return {}
  }
}

export function saveEliminatedOptions(
  attemptId: string,
  eliminated: EliminatedMap,
  storage: Pick<Storage, 'setItem' | 'removeItem'> | undefined = defaultStorage(),
): void {
  if (!attemptId || !storage) return
  try {
    const cleaned: EliminatedMap = {}
    for (const [questionId, options] of Object.entries(eliminated)) {
      if (!questionId || !Array.isArray(options)) continue
      const unique = [...new Set(options.filter(option => typeof option === 'string' && option.length > 0))]
      if (unique.length > 0) cleaned[questionId] = unique
    }
    if (Object.keys(cleaned).length === 0) {
      storage.removeItem(storageKey(attemptId))
    } else {
      storage.setItem(storageKey(attemptId), JSON.stringify(cleaned))
    }
  } catch {
    // Ignore storage quota / private mode failures.
  }
}

export function clearEliminatedOptions(
  attemptId: string,
  storage: Pick<Storage, 'removeItem'> | undefined = defaultStorage(),
): void {
  if (!attemptId || !storage) return
  try {
    storage.removeItem(storageKey(attemptId))
  } catch {
    // Ignore storage failures.
  }
}

export function isOptionEliminated(eliminated: EliminatedMap, questionId: string, optionId: string): boolean {
  const list = eliminated[questionId]
  return Array.isArray(list) && list.includes(optionId)
}

export function toggleEliminatedOption(
  eliminated: EliminatedMap,
  questionId: string,
  optionId: string,
): EliminatedMap {
  if (!questionId || !optionId) return eliminated
  const current = eliminated[questionId] ?? []
  if (current.includes(optionId)) {
    const nextList = current.filter(id => id !== optionId)
    if (nextList.length === 0) {
      const next = { ...eliminated }
      delete next[questionId]
      return next
    }
    return { ...eliminated, [questionId]: nextList }
  }
  return { ...eliminated, [questionId]: [...current, optionId] }
}

export function uneliminateOption(
  eliminated: EliminatedMap,
  questionId: string,
  optionId: string,
): EliminatedMap {
  const current = eliminated[questionId]
  if (!current || !current.includes(optionId)) return eliminated
  const nextList = current.filter(id => id !== optionId)
  if (nextList.length === 0) {
    const next = { ...eliminated }
    delete next[questionId]
    return next
  }
  return { ...eliminated, [questionId]: nextList }
}
