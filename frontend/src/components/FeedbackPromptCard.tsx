import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { AlertCircle, CheckCircle2, Mail, Star } from 'lucide-react'
import { api } from '../lib/api'
import {
  FEEDBACK_CRITERIA,
  FEEDBACK_MAX_COMMENT,
  STAR_LABELS,
  cleanCriteriaComments,
  isLocallyCooledDown,
  isValidOptionalEmail,
  recordLocalCooldown,
  type CriteriaComments,
} from '../lib/feedback'
import type { FeedbackPrompt } from '../types'
import '../features/question-report/question-report.css'

function safeStorage() {
  try {
    return typeof window !== 'undefined' ? window.localStorage : null
  } catch {
    return null
  }
}

interface Props {
  attemptId: string
  prompt?: FeedbackPrompt
  accountOwned?: boolean
}

export function FeedbackPromptCard({ attemptId, prompt: initialPrompt, accountOwned = false }: Props) {
  const [prompt, setPrompt] = useState<FeedbackPrompt | null>(initialPrompt ?? null)
  const [hidden, setHidden] = useState(() => !accountOwned && isLocallyCooledDown(safeStorage()))
  const [rating, setRating] = useState<number>(0)
  const [hoveredStar, setHoveredStar] = useState<number>(0)
  const [criteriaComments, setCriteriaComments] = useState<CriteriaComments>({})
  const [email, setEmail] = useState('')
  const [phase, setPhase] = useState<'idle' | 'submitting' | 'submitted'>('idle')
  const [error, setError] = useState<string | null>(null)
  const [dismissing, setDismissing] = useState(false)
  const starRefs = useRef<Array<HTMLButtonElement | null>>([])

  useEffect(() => {
    if (initialPrompt !== undefined || hidden) return
    const controller = new AbortController()
    api.feedbackEligibility(attemptId, controller.signal)
      .then(data => {
        if (!controller.signal.aborted) setPrompt(data)
      })
      .catch(() => {
        // Non-blocking: never interfere with viewing exam scores or explanations.
      })
    return () => controller.abort()
  }, [attemptId, initialPrompt, hidden])

  const isVisible = Boolean(prompt?.eligible) && !hidden

  if (!isVisible) return null

  const promptVersion = prompt?.promptVersion || 'v2'
  const isExpanded = rating > 0
  const isLowRating = rating > 0 && rating <= 3
  const emailValid = isValidOptionalEmail(email)
  const canSubmit = rating >= 1 && emailValid && phase !== 'submitting' && !dismissing
  const previewStar = hoveredStar || rating

  function selectStar(value: number, moveFocus = false) {
    if (phase === 'submitting') return
    setRating(value)
    setError(null)
    if (moveFocus) {
      starRefs.current[value - 1]?.focus()
    }
  }

  function onStarKeyDown(event: KeyboardEvent<HTMLButtonElement>, value: number) {
    if (event.key === 'ArrowRight' || event.key === 'ArrowUp') {
      event.preventDefault()
      selectStar(Math.min(5, value + 1), true)
    } else if (event.key === 'ArrowLeft' || event.key === 'ArrowDown') {
      event.preventDefault()
      selectStar(Math.max(1, value - 1), true)
    } else if (event.key === 'Home') {
      event.preventDefault()
      selectStar(1, true)
    } else if (event.key === 'End') {
      event.preventDefault()
      selectStar(5, true)
    }
  }

  async function handleDismiss() {
    if (dismissing || phase === 'submitting') return
    setDismissing(true)
    setError(null)
    try {
      const response = await api.dismissFeedback(attemptId, promptVersion)
      if (!accountOwned) {
        recordLocalCooldown(safeStorage(), {
          status: 'dismissed',
          nextEligibleAt: response.cooldown.nextEligibleAt,
          dismissCount: response.cooldown.dismissCount,
        })
      }
    } catch {
      // Even if network fails, hide card so it never blocks reviewing answers.
    } finally {
      setDismissing(false)
      setHidden(true)
    }
  }

  async function handleSubmit() {
    if (rating < 1 || phase === 'submitting') return
    if (!isValidOptionalEmail(email)) {
      setError('Địa chỉ email chưa đúng định dạng. Bạn có thể sửa lại hoặc để trống.')
      return
    }
    setPhase('submitting')
    setError(null)
    try {
      const cleanedComments = cleanCriteriaComments(criteriaComments)
      const response = await api.submitFeedback({
        attemptId,
        rating,
        criteriaComments: Object.keys(cleanedComments).length > 0 ? cleanedComments : undefined,
        email: email.trim() || null,
        promptVersion,
      })
      if (!accountOwned) {
        recordLocalCooldown(safeStorage(), {
          status: 'submitted',
          nextEligibleAt: response.cooldown.nextEligibleAt,
        })
      }
      setPhase('submitted')
    } catch (err) {
      setPhase('idle')
      setError(err instanceof Error ? err.message : 'Chưa thể gửi đánh giá lúc này. Vui lòng thử lại.')
    }
  }

  if (phase === 'submitted') {
    return (
      <section
        className="feedback-card feedback-card-submitted is-submitted"
        aria-labelledby="feedback-card-title"
        aria-live="polite"
      >
        <div className="feedback-submitted-body">
          <div className="feedback-submitted-badge-icon" aria-hidden="true">
            <CheckCircle2 size={22} />
          </div>
          <div>
            <h2 id="feedback-card-title">Cảm ơn bạn đã đánh giá!</h2>
            <p className="muted">
              Phản hồi của bạn đã được gửi tới đội ngũ TestTap để cải thiện đề thi và trải nghiệm làm bài.
            </p>
          </div>
        </div>
        <button
          type="button"
          className="button button-secondary feedback-card-dismiss"
          onClick={() => setHidden(true)}
        >
          Ẩn thông báo
        </button>
      </section>
    )
  }

  const cardClass = [
    'feedback-card',
    isExpanded ? 'is-expanded' : 'is-initial',
    isLowRating ? 'is-low-rating' : '',
  ]
    .filter(Boolean)
    .join(' ')

  return (
    <section className={cardClass} aria-labelledby="feedback-card-title">
      <div className="feedback-card-top">
        <div className="feedback-card-copy">
          <p className="eyebrow">ĐÁNH GIÁ NHANH SAU KHI LÀM BÀI</p>
          <h2 id="feedback-card-title">Trải nghiệm bài thi vừa rồi của bạn thế nào?</h2>
          <p className="muted">
            {isExpanded
              ? 'Bạn có thể góp ý thêm theo từng tiêu chí bên dưới hoặc bấm Xác nhận để gửi ngay.'
              : 'Chọn từ 1 đến 5 sao — không làm gián đoạn việc xem điểm và lời giải.'}
          </p>
        </div>

        <div className="feedback-card-controls">
          <div
            className="feedback-stars"
            role="radiogroup"
            aria-label="Đánh giá chung từ 1 đến 5 sao"
            onMouseLeave={() => setHoveredStar(0)}
          >
            {[1, 2, 3, 4, 5].map(value => {
              const active = value <= previewStar
              const tabStop = rating === 0 ? value === 1 : rating === value
              return (
                <button
                  key={value}
                  ref={node => {
                    starRefs.current[value - 1] = node
                  }}
                  type="button"
                  role="radio"
                  tabIndex={tabStop ? 0 : -1}
                  aria-checked={rating === value}
                  aria-label={`${value} sao — ${STAR_LABELS[value]}`}
                  disabled={phase === 'submitting'}
                  className={`feedback-star${active ? ' is-active' : ''}`}
                  onMouseEnter={() => setHoveredStar(value)}
                  onClick={() => selectStar(value)}
                  onKeyDown={event => onStarKeyDown(event, value)}
                >
                  <Star size={20} fill={active ? 'currentColor' : 'none'} aria-hidden="true" />
                </button>
              )
            })}
          </div>

          {isExpanded ? (
            <span className="feedback-card-caption">
              {rating}/5 sao · {STAR_LABELS[rating]}
            </span>
          ) : (
            <button
              type="button"
              className="button button-ghost feedback-card-dismiss"
              disabled={dismissing || phase === 'submitting'}
              onClick={handleDismiss}
            >
              {dismissing ? 'Đang đóng…' : 'Để lần sau'}
            </button>
          )}
        </div>
      </div>

      {isExpanded ? (
        <div className="feedback-card-details">
          {error ? (
            <div className="feedback-error" role="alert">
              <AlertCircle size={18} aria-hidden="true" />
              <span>{error}</span>
            </div>
          ) : null}

          <div className="feedback-criteria-comments">
            {FEEDBACK_CRITERIA.map(criterion => (
              <div key={criterion.id} className="feedback-criterion-field">
                <label htmlFor={`feedback-criterion-${criterion.id}-${attemptId}`}>
                  {criterion.label}
                </label>
                <input
                  id={`feedback-criterion-${criterion.id}-${attemptId}`}
                  type="text"
                  maxLength={FEEDBACK_MAX_COMMENT}
                  disabled={phase === 'submitting'}
                  value={criteriaComments[criterion.id] ?? ''}
                  onChange={event =>
                    setCriteriaComments(prev => ({ ...prev, [criterion.id]: event.target.value }))
                  }
                  placeholder={criterion.placeholder}
                />
              </div>
            ))}
          </div>

          <div className="feedback-email-field">
            <label htmlFor={`feedback-email-${attemptId}`}>
              <Mail size={15} aria-hidden="true" />
              <span>
                Email liên hệ <span className="feedback-optional-tag">(không bắt buộc)</span>
              </span>
            </label>
            <input
              id={`feedback-email-${attemptId}`}
              type="email"
              autoComplete="email"
              disabled={phase === 'submitting'}
              value={email}
              onChange={event => {
                setEmail(event.target.value)
                if (error) setError(null)
              }}
              placeholder="email@example.com — để nhận phản hồi nếu cần"
              aria-invalid={!emailValid}
            />
            {!emailValid ? (
              <p className="feedback-field-error">Địa chỉ email chưa đúng định dạng.</p>
            ) : null}
          </div>

          <div className="feedback-card-actions">
            <button
              type="button"
              className="button button-secondary"
              disabled={dismissing || phase === 'submitting'}
              onClick={handleDismiss}
            >
              {dismissing ? 'Đang đóng…' : 'Để lần sau'}
            </button>
            <button
              type="button"
              className="button button-primary"
              disabled={!canSubmit}
              onClick={handleSubmit}
            >
              {phase === 'submitting' ? 'Đang gửi…' : 'Xác nhận'}
            </button>
          </div>
        </div>
      ) : null}
    </section>
  )
}
