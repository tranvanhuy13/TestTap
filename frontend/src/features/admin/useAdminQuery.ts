import { useEffect, useState } from 'react'

interface Snapshot<T> { key: string; data: T | null; error: unknown }
export function useAdminQuery<T>(key: string, load: (signal: AbortSignal) => Promise<T>) {
  const [snapshot, setSnapshot] = useState<Snapshot<T>>({ key, data: null, error: null })
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setSnapshot({ key, data: null, error: null })
    load(controller.signal).then(data => {
      if (!controller.signal.aborted) setSnapshot({ key, data, error: null })
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setSnapshot({ key, data: null, error })
    })
    return () => controller.abort()
  }, [key, load, revision])
  const current = snapshot.key === key ? snapshot : { data: null, error: null }
  return { ...current, retry: () => setRevision(n => n + 1) }
}
