import { useEffect, useState, type KeyboardEvent } from 'react'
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

  const isOpen = Boolean(prompt?.eligible) && !hidden

  useEffect(() => {
    if (!isOpen || typeof document === 'undefined') return
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = previousOverflow
    }
  }, [isOpen])

  if (!isOpen) return null

  const promptVersion = prompt?.promptVersion || 'v2'
  const emailValid = isValidOptionalEmail(email)
  const canSubmit = rating >= 1 && emailValid && phase !== 'submitting' && !dismissing
  const previewStar = hoveredStar || rating

  function selectStar(value: number) {
    if (phase === 'submitting') return
    setRating(value)
    setError(null)
  }

  function onStarKeyDown(event: KeyboardEvent<HTMLButtonElement>, value: number) {
    if (event.key === 'ArrowRight' || event.key === 'ArrowUp') {
      event.preventDefault()
      selectStar(Math.min(5, value + 1))
    } else if (event.key === 'ArrowLeft' || event.key === 'ArrowDown') {
      event.preventDefault()
      selectStar(Math.max(1, value - 1))
    } else if (event.key === 'Home') {
      event.preventDefault()
      selectStar(1)
    } else if (event.key === 'End') {
      event.preventDefault()
      selectStar(5)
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
      // Even if network fails, close modal so it never blocks reviewing answers.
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

  return (
    <div className="feedback-modal-backdrop" role="presentation">
      <div
        className={`feedback-modal${phase === 'submitted' ? ' is-submitted' : ''}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby="feedback-modal-title"
      >
        {phase === 'submitted' ? (
          <div className="feedback-modal-submitted" aria-live="polite">
            <div className="feedback-submitted-icon-wrap" aria-hidden="true">
              <CheckCircle2 size={32} />
            </div>
            <h2 id="feedback-modal-title">Cảm ơn bạn đã đánh giá!</h2>
            <p className="muted">
              Phản hồi của bạn đã được gửi tới đội ngũ quản trị TestTap để cải thiện đề thi và trải nghiệm làm bài.
            </p>
            <button type="button" className="button button-primary" onClick={() => setHidden(true)}>
              Xem kết quả bài làm
            </button>
          </div>
        ) : (
          <>
            <div className="feedback-modal-header">
              <p className="eyebrow">ĐÁNH GIÁ NHANH SAU KHI LÀM BÀI</p>
              <h2 id="feedback-modal-title">Trải nghiệm bài thi vừa rồi của bạn thế nào?</h2>
              <p className="muted">Chọn từ 1 đến 5 sao và góp ý thêm theo từng tiêu chí nếu muốn.</p>
            </div>

            {error ? (
              <div className="feedback-error" role="alert">
                <AlertCircle size={18} aria-hidden="true" />
                <span>{error}</span>
              </div>
            ) : null}

            <div className="feedback-overall-rating">
              <div
                className="feedback-stars feedback-stars-lg"
                role="radiogroup"
                aria-label="Đánh giá chung từ 1 đến 5 sao"
                onMouseLeave={() => setHoveredStar(0)}
              >
                {[1, 2, 3, 4, 5].map(value => {
                  const active = value <= previewStar
                  return (
                    <button
                      key={value}
                      type="button"
                      role="radio"
                      aria-checked={rating === value}
                      aria-label={`${value} sao — ${STAR_LABELS[value]}`}
                      disabled={phase === 'submitting'}
                      className={`feedback-star feedback-star-lg${active ? ' is-active' : ''}`}
                      onMouseEnter={() => setHoveredStar(value)}
                      onClick={() => selectStar(value)}
                      onKeyDown={event => onStarKeyDown(event, value)}
                    >
                      <Star size={24} fill={active ? 'currentColor' : 'none'} aria-hidden="true" />
                    </button>
                  )
                })}
              </div>
              <span className="feedback-overall-caption">
                {rating > 0 ? `${rating}/5 sao · ${STAR_LABELS[rating]}` : 'Chọn số sao để đánh giá'}
              </span>
            </div>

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
                <span>Email liên hệ <span className="feedback-optional-tag">(không bắt buộc)</span></span>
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

            <div className="feedback-modal-footer">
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
          </>
        )}
      </div>
    </div>
  )
}
