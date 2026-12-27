import { useEffect, useState, type KeyboardEvent } from 'react'
import { AlertCircle, Check, CheckCircle2, Star } from 'lucide-react'
import { api } from '../lib/api'
import {
  CONTINUE_INTENT_OPTIONS,
  FEEDBACK_MAX_COMMENT,
  FEEDBACK_MAX_TAGS,
  STAR_LABELS,
  filterTagsForRating,
  isLocallyCooledDown,
  recordLocalCooldown,
  tagOptionsForRating,
  toggleTagSelection,
} from '../lib/feedback'
import type { FeedbackContinueIntent, FeedbackPrompt } from '../types'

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
  const [selectedTags, setSelectedTags] = useState<string[]>([])
  const [continueIntent, setContinueIntent] = useState<FeedbackContinueIntent | null>(null)
  const [comment, setComment] = useState('')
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

  if (!prompt?.eligible || hidden) return null

  const isLowRating = rating > 0 && rating <= 3
  const expanded = rating > 0
  const tags = expanded ? tagOptionsForRating(rating) : []
  const promptVersion = prompt.promptVersion || 'v1'

  function selectStar(value: number) {
    if (phase === 'submitting') return
    setRating(value)
    setSelectedTags(prev => filterTagsForRating(value, prev))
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
      // Even if network fails, hide card for the current view so it never blocks reviewing answers.
    } finally {
      setDismissing(false)
      setHidden(true)
    }
  }

  async function handleSubmit() {
    if (rating < 1 || rating > 5 || phase === 'submitting') return
    setPhase('submitting')
    setError(null)
    try {
      const response = await api.submitFeedback({
        attemptId,
        rating,
        selectedTags,
        continueIntent,
        comment: comment.trim() || null,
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
      <section className="feedback-card feedback-card-submitted" aria-live="polite" aria-label="Cảm ơn đánh giá">
        <div className="feedback-submitted-body">
          <CheckCircle2 size={24} className="feedback-submitted-icon" aria-hidden="true" />
          <div>
            <h2>Cảm ơn bạn đã góp ý cho TestTap!</h2>
            <p>Đánh giá của bạn giúp đội ngũ cải thiện đề thi và lời giải. Hệ thống sẽ không hiển thị lại mục này trong 30 ngày tới (và ít nhất 5 lượt nộp bài mới).</p>
          </div>
        </div>
        <button type="button" className="button button-secondary" onClick={() => setHidden(true)}>Đóng</button>
      </section>
    )
  }

  return (
    <section
      className={`feedback-card${expanded ? ' is-expanded' : ' is-initial'}${isLowRating ? ' is-low-rating' : ''}`}
      aria-labelledby="feedback-card-title"
    >
      <div className="feedback-card-head">
        <div>
          <p className="eyebrow feedback-eyebrow">
            {isLowRating
              ? 'GÓP Ý CẢI THIỆN — NHÁNH 1–3 SAO'
              : prompt.reason === 'first_submission_eligible'
                ? 'LẦN NỘP BÀI ĐẦU TIÊN TRÊN TESTTAP'
                : 'GÓP Ý NHANH SAU KHI NỘP BÀI'}
          </p>
          <h2 id="feedback-card-title">
            {isLowRating
              ? 'Rất tiếc vì trải nghiệm chưa như mong đợi'
              : 'Trải nghiệm làm bài vừa rồi của bạn thế nào?'}
          </h2>
          <p className="muted feedback-subtitle">
            {expanded
              ? isLowRating
                ? 'Chọn nhanh vấn đề bạn gặp phải để TestTap ưu tiên sửa — hoàn toàn không cần đăng nhập.'
                : 'Chỉ mất khoảng 10 giây — chọn sao và các mục có sẵn, không bắt buộc gõ nhận xét.'
              : 'Chọn từ 1 đến 5 sao để mở nhanh câu hỏi góp ý (không cản xem đáp án bên dưới).'}
          </p>
        </div>
        {!expanded ? (
          <div className="feedback-initial-actions">
            <div className="feedback-stars" role="radiogroup" aria-label="Đánh giá từ 1 đến 5 sao">
              {[1, 2, 3, 4, 5].map(value => (
                <button
                  key={value}
                  type="button"
                  role="radio"
                  aria-checked={rating === value}
                  aria-label={`${value} sao — ${STAR_LABELS[value]}`}
                  className={`feedback-star${value <= rating ? ' is-active' : ''}`}
                  onClick={() => selectStar(value)}
                  onKeyDown={event => onStarKeyDown(event, value)}
                >
                  <Star size={20} fill={value <= rating ? 'currentColor' : 'none'} aria-hidden="true" />
                </button>
              ))}
            </div>
            <button type="button" className="button button-secondary" disabled={dismissing} onClick={handleDismiss}>
              Để lần sau
            </button>
          </div>
        ) : (
          <button type="button" className="button button-ghost feedback-dismiss-top" disabled={dismissing || phase === 'submitting'} onClick={handleDismiss}>
            Để lần sau
          </button>
        )}
      </div>

      {expanded ? (
        <div className="feedback-expanded-body">
          {error ? (
            <div className="feedback-error" role="alert">
              <AlertCircle size={18} aria-hidden="true" />
              <div>
                <strong>Chưa thể gửi đánh giá lúc này</strong>
                <p>{error} Lựa chọn sao và góp ý của bạn vẫn được giữ nguyên.</p>
              </div>
            </div>
          ) : null}

          <div className="feedback-rating-row">
            <div className="feedback-stars" role="radiogroup" aria-label="Đánh giá từ 1 đến 5 sao">
              {[1, 2, 3, 4, 5].map(value => (
                <button
                  key={value}
                  type="button"
                  role="radio"
                  aria-checked={rating === value}
                  aria-label={`${value} sao — ${STAR_LABELS[value]}`}
                  disabled={phase === 'submitting'}
                  className={`feedback-star${value <= rating ? ' is-active' : ''}`}
                  onClick={() => selectStar(value)}
                  onKeyDown={event => onStarKeyDown(event, value)}
                >
                  <Star size={20} fill={value <= rating ? 'currentColor' : 'none'} aria-hidden="true" />
                </button>
              ))}
            </div>
            <span className="feedback-rating-badge">{rating} / 5 sao · {STAR_LABELS[rating]}</span>
          </div>

          <fieldset className="feedback-group" disabled={phase === 'submitting'}>
            <legend>
              {isLowRating
                ? `1. Bạn gặp khó khăn ở điểm nào? (Chọn tối đa ${FEEDBACK_MAX_TAGS} mục — tùy chọn)`
                : `1. Điểm nào bạn hài lòng nhất? (Chọn tối đa ${FEEDBACK_MAX_TAGS} mục — tùy chọn)`}
            </legend>
            <div className="feedback-chips">
              {tags.map(tag => {
                const active = selectedTags.includes(tag.id)
                const atLimit = !active && selectedTags.length >= FEEDBACK_MAX_TAGS
                return (
                  <button
                    key={tag.id}
                    type="button"
                    aria-pressed={active}
                    disabled={phase === 'submitting' || atLimit}
                    className={`feedback-chip${active ? ' is-selected' : ''}${isLowRating ? ' is-amber' : ''}`}
                    onClick={() => setSelectedTags(prev => toggleTagSelection(prev, tag.id, FEEDBACK_MAX_TAGS))}
                  >
                    {active ? <Check size={14} aria-hidden="true" /> : null}
                    <span>{tag.label}</span>
                  </button>
                )
              })}
            </div>
          </fieldset>

          <fieldset className="feedback-group" disabled={phase === 'submitting'}>
            <legend>2. Bạn có muốn tiếp tục luyện tập trên TestTap không? (Tùy chọn)</legend>
            <div className="feedback-radios" role="radiogroup" aria-label="Mức độ muốn tiếp tục luyện tập">
              {CONTINUE_INTENT_OPTIONS.map(option => {
                const active = continueIntent === option.id
                return (
                  <label key={option.id} className={`feedback-radio${active ? ' is-selected' : ''}`}>
                    <input
                      type="radio"
                      name={`continue-intent-${attemptId}`}
                      value={option.id}
                      checked={active}
                      onChange={() => setContinueIntent(option.id)}
                    />
                    <span>{option.label}</span>
                  </label>
                )
              })}
            </div>
          </fieldset>

          <div className="feedback-comment-row">
            <div className="feedback-comment-field">
              <div className="feedback-comment-label">
                <label htmlFor={`feedback-comment-${attemptId}`}>
                  {isLowRating
                    ? 'Mô tả thêm (không bắt buộc — ví dụ số câu bị lỗi)'
                    : 'Nhận xét bổ sung (không bắt buộc)'}
                </label>
                <span className="muted">{comment.length} / {FEEDBACK_MAX_COMMENT} ký tự</span>
              </div>
              <input
                id={`feedback-comment-${attemptId}`}
                type="text"
                maxLength={FEEDBACK_MAX_COMMENT}
                disabled={phase === 'submitting'}
                value={comment}
                onChange={event => setComment(event.target.value)}
                placeholder="Góp ý thêm nếu muốn (không nhập thông tin cá nhân)…"
              />
            </div>
            <div className="feedback-submit-actions">
              <button
                type="button"
                className="button button-primary"
                disabled={phase === 'submitting' || rating < 1}
                onClick={handleSubmit}
              >
                {phase === 'submitting' ? 'Đang gửi đánh giá…' : error ? 'Thử gửi lại' : 'Gửi đánh giá'}
              </button>
              <button
                type="button"
                className="button button-secondary"
                disabled={phase === 'submitting' || dismissing}
                onClick={handleDismiss}
              >
                Bỏ qua
              </button>
            </div>
          </div>

          <p className="muted feedback-footnote">
            Không lưu thông tin cá nhân nhạy cảm · Sau khi gửi, hệ thống tạm ẩn lời mời đánh giá trong 30 ngày (và ít nhất 5 lượt nộp bài mới).
          </p>
        </div>
      ) : null}
    </section>
  )
}
