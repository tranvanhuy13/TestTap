import { createContext, useContext, useState } from 'react'
import type { ReactNode } from 'react'
import type { Result } from '../types'

const key = 'testtap:demo-history:v1'
const HistoryContext = createContext<{ saved: Result[]; save: (result: Result) => void; clear: () => void } | null>(null)
function readHistory(): Result[] {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(key) ?? '[]')
    if (!Array.isArray(value)) return []
    return value.filter((item): item is Result => Boolean(item && typeof item.id === 'string' && typeof item.exam?.title === 'string' && Array.isArray(item.questions) && item.questions.length > 0 && typeof item.passage === 'string' && Number.isFinite(item.correct) && Number.isFinite(item.elapsedSeconds) && typeof item.submittedAt === 'string')).slice(0, 30)
  } catch { return [] }
}
export function HistoryProvider({ children }: { children: ReactNode }) {
  const [saved, setSaved] = useState(readHistory)
  function save(result: Result) {
    const next = [result, ...saved.filter(item => item.id !== result.id)].slice(0, 30)
    localStorage.setItem(key, JSON.stringify(next))
    setSaved(next)
  }
  function clear() { localStorage.removeItem(key); setSaved([]) }
  return <HistoryContext.Provider value={{ saved, save, clear }}>{children}</HistoryContext.Provider>
}
export function useHistory() {
  const value = useContext(HistoryContext)
  if (!value) throw new Error('Missing HistoryProvider')
  return value
}
