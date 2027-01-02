import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { BookMarked, ChevronDown, ChevronUp, RotateCcw } from 'lucide-react'
import { categoryLabel } from '../../lib/api'
import { subjectLabel, subjectTheme } from '../../lib/subjects'
import { MathContent } from '../../components/MathContent'
import { fetchWrongQuestions, retryWrongByExam } from './api'
import {
  retryWrongButtonLabel,
  timesMissedLabel,
  toggleExpandedExam,
  truncateStem,
  wrongNotebookSummary,
  wrongReasonLabel,
  type WrongQuestionsResponse,
} from './model'
import './wrong-questions.css'

function formatSubmittedAt(date: string): string {
  const parsed = new Date(date)
  if (Number.isNaN(parsed.getTime())) return ''
  return new Intl.DateTimeFormat('vi-VN', {
    dateStyle: 'short',
    timeStyle: 'short',
    timeZone: 'Asia/Ho_Chi_Minh',
  }).format(parsed)
}

export function WrongQuestionsSection({ subject }: { subject: string }) {
  const navigate = useNavigate()
  const [data, setData] = useState<WrongQuestionsResponse | null>(null)
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set())
  const [retryingExamId, setRetryingExamId] = useState<string | null>(null)
  const [retryErrors, setRetryErrors] = useState<Record<string, string>>({})

  useEffect(() => {
    const controller = new AbortController()
    fetchWrongQuestions(subject, controller.signal).then(result => {
      if (!controller.signal.aborted) setData(result)
    })
    return () => controller.abort()
  }, [subject])

  if (!data || data.items.length === 0) return null

  async function handleRetryExam(examId: string) {
    if (retryingExamId) return
    setRetryingExamId(examId)
    setRetryErrors(prev => ({ ...prev, [examId]: '' }))
    try {
      const attempt = await retryWrongByExam(examId)
      navigate(`/attempts/${encodeURIComponent(attempt.id)}`)
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Không thể tạo lượt ôn câu sai.'
      setRetryErrors(prev => ({ ...prev, [examId]: message }))
      setRetryingExamId(null)
    }
  }

  return (
    <section className="wrong-notebook" aria-labelledby="wrong-notebook-title">
      <div className="wrong-notebook-header">
        <div className="wrong-notebook-title-group">
          <span className="wrong-notebook-icon" aria-hidden="true">
            <BookMarked size={20} />
          </span>
          <div>
            <h2 id="wrong-notebook-title">Sổ tay câu hay sai</h2>
            <p className="wrong-notebook-subtitle">
              Tổng hợp câu sai và câu bỏ trống ở lượt gần nhất. Làm đúng ở lượt sau sẽ tự động gỡ khỏi sổ tay.
            </p>
          </div>
        </div>
        <span className="wrong-notebook-summary">{wrongNotebookSummary(data)}</span>
      </div>

      <ul className="wrong-notebook-list">
        {data.items.map(item => {
          const isOpen = expanded.has(item.examId)
          const isRetrying = retryingExamId === item.examId
          const errorMessage = retryErrors[item.examId]
          const submittedLabel = formatSubmittedAt(item.lastSubmittedAt)
          const listId = `wrong-notebook-questions-${item.examId}`
          const contentFormat = item.contentFormat ?? 'plain'

          return (
            <li key={item.examId} className="wrong-notebook-card">
              <div className="wrong-notebook-card-top">
                <div className="wrong-notebook-card-info">
                  <div className="wrong-notebook-tags">
                    <span className="tag subject-tag" data-subject={subjectTheme(item.subject)}>
                      {subjectLabel(item.subject)}
                    </span>
                    {item.category ? (
                      <span className="wrong-notebook-category">{categoryLabel(item.category)}</span>
                    ) : null}
                    <span className="wrong-notebook-count-pill">{item.wrongCount} câu cần ôn</span>
                  </div>
                  <Link className="wrong-notebook-card-title" to={`/results/${encodeURIComponent(item.lastAttemptId)}`}>
                    {item.examTitle}
                  </Link>
                  {submittedLabel ? (
                    <p className="wrong-notebook-meta">Cập nhật gần nhất: {submittedLabel} (UTC+7)</p>
                  ) : null}
                </div>

                <div className="wrong-notebook-card-actions">
                  <button
                    type="button"
                    className="button wrong-retry-button"
                    disabled={!item.canRetry || retryingExamId !== null}
                    title={item.canRetry ? undefined : 'Đề thi này đã được gỡ khỏi thư viện.'}
                    onClick={() => { void handleRetryExam(item.examId) }}
                  >
                    <RotateCcw size={15} aria-hidden="true" />
                    {isRetrying
                      ? 'Đang tạo bài ôn…'
                      : item.canRetry
                        ? retryWrongButtonLabel(item.wrongCount)
                        : 'Đề đã gỡ'}
                  </button>
                  <button
                    type="button"
                    className="button button-secondary wrong-notebook-toggle"
                    aria-expanded={isOpen}
                    aria-controls={listId}
                    onClick={() => setExpanded(prev => toggleExpandedExam(prev, item.examId))}
                  >
                    {isOpen ? 'Thu gọn' : `Xem ${item.wrongCount} câu`}
                    {isOpen ? <ChevronUp size={15} aria-hidden="true" /> : <ChevronDown size={15} aria-hidden="true" />}
                  </button>
                </div>
              </div>

              {errorMessage ? (
                <p className="inline-error wrong-notebook-card-error" role="alert">{errorMessage}</p>
              ) : null}

              {isOpen ? (
                <ol id={listId} className="wrong-notebook-questions">
                  {item.questions.map((question, index) => (
                    <li key={question.questionId} className="wrong-notebook-question">
                      <div className="wrong-notebook-question-body">
                        <span className="wrong-notebook-question-index">#{index + 1}</span>
                        <span className="wrong-notebook-question-stem">
                          <MathContent text={truncateStem(question.stem)} contentFormat={contentFormat} />
                        </span>
                      </div>
                      <div className="wrong-notebook-question-badges">
                        <span className="wrong-badge wrong-badge-missed">
                          {timesMissedLabel(question.timesMissed)}
                        </span>
                        <span
                          className={`wrong-badge ${question.wasUnanswered ? 'wrong-badge-blank' : 'wrong-badge-wrong'}`}
                        >
                          {wrongReasonLabel(question.wasUnanswered)}
                        </span>
                      </div>
                    </li>
                  ))}
                </ol>
              ) : null}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
