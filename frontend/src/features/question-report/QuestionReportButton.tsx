import { useEffect, useState, type FormEvent } from 'react'
import { AlertCircle, CheckCircle2, Flag } from 'lucide-react'
import { Modal } from '../../components/UI'
import { submitQuestionReport } from './api'
import {
  QUESTION_REPORT_MAX_DETAIL,
  QUESTION_REPORT_REASONS,
  formatReportModalTitle,
  isQuestionReported,
  markQuestionReported,
  validateReportDetail,
  type QuestionReportReason,
  type ReportedByAttempt,
} from './model'
import './question-report.css'

// Keep reported questions across filter toggles (e.g. empty filter) within the SPA session.
let sessionReportedByAttempt: ReportedByAttempt = {}

interface Props {
  attemptId: string
  questionId: string
  questionNumber: number
}

export function QuestionReportButton({ attemptId, questionId, questionNumber }: Props) {
  const [reportedByAttempt, setReportedByAttempt] = useState<ReportedByAttempt>(
    () => ({ ...sessionReportedByAttempt }),
  )
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState<QuestionReportReason | ''>('')
  const [detail, setDetail] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setOpen(false)
    setReason('')
    setDetail('')
    setError(null)
  }, [attemptId, questionId])

  const reported = isQuestionReported(reportedByAttempt, attemptId, questionId)

  function openModal() {
    setReason('')
    setDetail('')
    setError(null)
    setOpen(true)
  }

  function closeModal() {
    if (submitting) return
    setOpen(false)
    setError(null)
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    if (!reason || submitting) return
    const checked = validateReportDetail(detail)
    if (!checked.ok) {
      setError(checked.error)
      return
    }
    setSubmitting(true)
    setError(null)
    try {
      await submitQuestionReport({
        attemptId,
        questionId,
        questionNumber,
        reason,
        detail: checked.value,
      })
      sessionReportedByAttempt = markQuestionReported(
        sessionReportedByAttempt,
        attemptId,
        questionId,
      )
      setReportedByAttempt(prev => markQuestionReported(prev, attemptId, questionId))
      setOpen(false)
      setReason('')
      setDetail('')
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Chưa thể gửi báo lỗi lúc này. Vui lòng thử lại.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  const detailTooLong = detail.trim().length > QUESTION_REPORT_MAX_DETAIL

  return (
    <div className="question-report-row">
      {reported ? (
        <span className="question-report-badge" role="status">
          <CheckCircle2 size={14} aria-hidden="true" />
          Đã báo lỗi
        </span>
      ) : (
        <button
          type="button"
          className="question-report-trigger"
          onClick={openModal}
          aria-label={`Báo lỗi câu ${questionNumber}`}
        >
          <Flag size={14} aria-hidden="true" />
          <span>Báo lỗi câu hỏi</span>
        </button>
      )}

      {open ? (
        <Modal title={formatReportModalTitle(questionNumber)} onClose={closeModal}>
          <p className="question-report-intro">
            Báo cho đội ngũ TestTap nếu bạn phát hiện sai sót về đáp án, công thức, hình ảnh hoặc lời giải.
          </p>

          <form className="question-report-form" onSubmit={handleSubmit}>
            {error ? (
              <div className="feedback-error" role="alert">
                <AlertCircle size={16} aria-hidden="true" />
                <span>{error}</span>
              </div>
            ) : null}

            <fieldset className="question-report-reasons" disabled={submitting}>
              <legend>Chọn loại lỗi gặp phải</legend>
              <div className="question-report-options">
                {QUESTION_REPORT_REASONS.map(option => {
                  const selected = reason === option.id
                  return (
                    <label
                      key={option.id}
                      className={`question-report-option${selected ? ' is-selected' : ''}`}
                    >
                      <input
                        type="radio"
                        name={`question-report-reason-${attemptId}-${questionId}`}
                        value={option.id}
                        checked={selected}
                        onChange={() => {
                          setReason(option.id)
                          if (error) setError(null)
                        }}
                      />
                      <span className="question-report-option-copy">
                        <strong>{option.label}</strong>
                        <small>{option.description}</small>
                      </span>
                    </label>
                  )
                })}
              </div>
            </fieldset>

            <div className="question-report-detail">
              <div className="question-report-detail-head">
                <label htmlFor={`question-report-detail-${attemptId}-${questionId}`}>
                  Ghi chú thêm <span className="feedback-optional-tag">(không bắt buộc)</span>
                </label>
                <span className="question-report-counter">
                  {detail.length}/{QUESTION_REPORT_MAX_DETAIL}
                </span>
              </div>
              <textarea
                id={`question-report-detail-${attemptId}-${questionId}`}
                maxLength={QUESTION_REPORT_MAX_DETAIL}
                rows={3}
                disabled={submitting}
                value={detail}
                onChange={event => {
                  setDetail(event.target.value)
                  if (error) setError(null)
                }}
                placeholder="Mô tả ngắn vị trí lỗi hoặc đáp án bạn cho là đúng…"
              />
            </div>

            <div className="modal-actions question-report-modal-actions">
              <button
                type="button"
                className="button button-secondary"
                disabled={submitting}
                onClick={closeModal}
              >
                Hủy
              </button>
              <button
                type="submit"
                className="button button-primary"
                disabled={!reason || submitting || detailTooLong}
              >
                {submitting ? 'Đang gửi…' : 'Gửi báo lỗi'}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  )
}
