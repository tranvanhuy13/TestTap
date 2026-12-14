import { useEffect, useState } from 'react'

export function useResource<T>(loader: (signal: AbortSignal) => Promise<T>) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setData(null)
    setError('')
    loader(controller.signal).then(value => {
      if (!controller.signal.aborted) setData(value)
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) setError(error instanceof Error ? error.message : 'Có lỗi xảy ra.')
    })
    return () => controller.abort()
  }, [loader, revision])
  return { data, error, retry: () => setRevision(value => value + 1) }
}
