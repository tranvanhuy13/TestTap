import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { RotateCcw } from 'lucide-react'
import { retryWrongFromAttempt } from './api'
import { retryWrongButtonLabel } from './model'
import './wrong-questions.css'

export function RetryWrongButton({ attemptId, wrongCount }: { attemptId: string; wrongCount: number }) {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  if (wrongCount <= 0) return null

  async function handleRetry() {
    if (loading) return
    setLoading(true)
    setError('')
    try {
      const attempt = await retryWrongFromAttempt(attemptId)
      navigate(`/attempts/${encodeURIComponent(attempt.id)}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Không thể tạo bài ôn câu sai.')
      setLoading(false)
    }
  }

  return (
    <span className="wrong-retry-action">
      <button
        type="button"
        className="button wrong-retry-button"
        disabled={loading}
        onClick={() => { void handleRetry() }}
      >
        <RotateCcw size={16} aria-hidden="true" />
        {loading ? 'Đang tạo bài ôn…' : retryWrongButtonLabel(wrongCount)}
      </button>
      {error ? <span className="wrong-retry-error" role="alert">{error}</span> : null}
    </span>
  )
}
