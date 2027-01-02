import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  BookOpenCheck,
  CheckCircle2,
  Clock3,
  ExternalLink,
  RotateCcw,
  ShieldCheck,
  XCircle,
} from 'lucide-react'
import { optionLabel, remapOptionReferences } from '../../lib/practice'
import { subjectLabel, subjectTheme } from '../../lib/subjects'
import { formatExamSource } from '../../lib/library'
import { useResource } from '../../lib/useResource'
import { EmptyState, ErrorState, Loading } from '../../components/UI'
import { FigureGallery, MathContent, OptionFigure } from '../../components/MathContent'
import type { ContentFormat } from '../../types'
import { checkStudyQuestion, createStudySession, getStudySession } from './api'
import {
  acceptedOptionIds,
  applyCheckResult,
  buildStudyEvidenceHref,
  computeStudySummary,
  findNextUncheckedIndex,
  formatStudySummaryLine,
  resolveStudyShortcut,
  studyAccuracyPercent,
  studyOptionState,
  studyQuestionState,
} from './helpers'
import type { StudyCheckReveal, StudySession } from './types'
import './study-mode.css'

const EVIDENCE_URL_PATTERN = /(https?:\/\/[^\s<>]+)/g

function renderEvidence(text: string, questionIndex: number, contentFormat: ContentFormat) {
  return text.split(EVIDENCE_URL_PATTERN).map((part, index) => {
    if (!/^https?:\/\//i.test(part)) {
      return <MathContent key={index} text={part} contentFormat={contentFormat} />
    }
    const trimmed = part.replace(/[.,;:!?)\]]+$/, '')
    const trailing = part.slice(trimmed.length)
    const href = buildStudyEvidenceHref(trimmed, text, questionIndex)
    return (
      <span key={index}>
        <a
          className="evidence-link"
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          title="Mở nguồn căn cứ và đi tới vị trí liên quan"
        >
          <span className="evidence-link-text">{trimmed}</span>
          <ExternalLink className="evidence-link-icon" size={14} aria-hidden="true" />
        </a>
        {trailing}
      </span>
    )
  })
}

export function StudyModePage({ id }: { id: string }) {
  const loader = useCallback((signal: AbortSignal) => getStudySession(id, signal), [id])
  const { data, error, retry } = useResource(loader)
  const theme = data ? subjectTheme(data.exam.subject) : undefined
  return (
    <main id="main" className="page-container exam-page study-page" data-subject={theme}>
      {error ? (
        <ErrorState message={error} retry={retry} />
      ) : !data ? (
        <Loading message="Đang mở chế độ luyện từng câu…" />
      ) : !data.questions.length ? (
        <EmptyState
          title="Đề luyện chưa có câu hỏi"
          description="Quay lại thư viện để chọn đề khác."
          action={
            <Link className="button button-primary" to="/">
              Về thư viện đề
              <ArrowRight size={16} aria-hidden="true" />
            </Link>
          }
        />
      ) : (
        <StudyWorkspace key={data.id} initial={data} />
      )}
    </main>
  )
}

function StudyWorkspace({ initial }: { initial: StudySession }) {
  const navigate = useNavigate()
  const [index, setIndex] = useState(0)
  const [checks, setChecks] = useState<Record<string, StudyCheckReveal>>(initial.checks)
  const [checkingOption, setCheckingOption] = useState<{ questionId: string; optionId: string } | null>(null)
  const [checkError, setCheckError] = useState('')
  const [restarting, setRestarting] = useState(false)
  const [restartError, setRestartError] = useState('')
  const [showReference, setShowReference] = useState(false)
  const inFlightQuestions = useRef<Set<string>>(new Set())
  const restartLock = useRef(false)

  const question = initial.questions[index]
  const reveal = checks[question.id]
  const summary = computeStudySummary(initial.questions.length, checks)
  const isComplete = summary.total > 0 && summary.remaining === 0
  const isCheckingCurrent = checkingOption?.questionId === question.id
  const contentFormat = initial.contentFormat ?? initial.exam.contentFormat ?? 'plain'
  const passageText = (question.passage ?? initial.passage ?? '').trim()
  const hasPassage = Boolean(passageText || (question.passageAssets && question.passageAssets.length > 0))
  const sourceLabel = formatExamSource(initial.exam.source)
  const currentState = studyQuestionState(question.id, checks)
  const nextUnchecked = findNextUncheckedIndex(initial.questions, checks, index)

  const handleCheck = useCallback(
    async (optionId: string) => {
      const qid = question.id
      if (checks[qid] || inFlightQuestions.current.has(qid)) return
      inFlightQuestions.current.add(qid)
      setCheckingOption({ questionId: qid, optionId })
      setCheckError('')
      try {
        const result = await checkStudyQuestion(initial.id, qid, optionId)
        setChecks(prev => applyCheckResult(initial.questions.length, prev, result).checks)
      } catch (failure) {
        setCheckError(`${(failure as Error).message} Vui lòng thử chọn lại.`)
      } finally {
        inFlightQuestions.current.delete(qid)
        setCheckingOption(prev => (prev?.questionId === qid ? null : prev))
      }
    },
    [checks, initial.id, initial.questions.length, question.id],
  )

  const handleRestart = useCallback(async () => {
    if (restartLock.current) return
    restartLock.current = true
    setRestarting(true)
    setRestartError('')
    try {
      const next = await createStudySession({
        examId: initial.exam.id,
        shuffleQuestions: initial.shuffleQuestions,
        shuffleOptions: initial.shuffleOptions,
      })
      navigate(`/study/${next.id}`)
    } catch (failure) {
      setRestartError((failure as Error).message)
      restartLock.current = false
      setRestarting(false)
    }
  }, [initial.exam.id, initial.shuffleOptions, initial.shuffleQuestions, navigate])

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey) return
      const target = event.target as HTMLElement | null
      if (
        target &&
        (target.tagName === 'INPUT' ||
          target.tagName === 'TEXTAREA' ||
          target.tagName === 'SELECT' ||
          target.isContentEditable)
      ) {
        return
      }
      const action = resolveStudyShortcut(
        event.key,
        question.options.length,
        index,
        initial.questions.length,
        Boolean(reveal) || isCheckingCurrent,
      )
      if (!action) return
      event.preventDefault()
      if (action.type === 'navigate') {
        setCheckError('')
        setIndex(action.index)
      } else {
        void handleCheck(question.options[action.optionIndex].id)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [handleCheck, index, initial.questions.length, isCheckingCurrent, question.options, reveal])

  const acceptedIds = reveal ? acceptedOptionIds(reveal) : []
  const displayedCorrectLetters = reveal
    ? question.options
        .flatMap((option, optionIndex) => (acceptedIds.includes(option.id) ? [optionLabel(optionIndex)] : []))
        .join(' / ')
    : ''

  return (
    <>
      <Link className="back-link" to={`/exams/${encodeURIComponent(initial.exam.id)}`}>
        <ArrowLeft size={16} aria-hidden="true" />
        Quay lại chi tiết đề
      </Link>

      <div className="exam-page-heading">
        <div>
          <div className="card-tags exam-heading-tags">
            <span className="tag subject-tag">{subjectLabel(initial.exam.subject)}</span>
            <span className="tag study-mode-badge">
              <BookOpenCheck size={13} aria-hidden="true" />
              Luyện chấm ngay · Không bấm giờ
            </span>
            {initial.shuffleQuestions ? <span className="tag study-shuffle-badge">Trộn câu</span> : null}
            {initial.shuffleOptions ? <span className="tag study-shuffle-badge">Đảo đáp án</span> : null}
          </div>
          <h1>{initial.exam.title}</h1>
        </div>
        <div className="exam-heading-actions">
          {initial.referenceSheet ? (
            <button
              type="button"
              className={`button button-secondary reference-toggle${showReference ? ' is-open' : ''}`}
              aria-expanded={showReference}
              onClick={() => setShowReference(value => !value)}
            >
              <BookOpen size={15} aria-hidden="true" />
              {showReference ? 'Ẩn bảng tra cứu' : initial.referenceSheet.title}
            </button>
          ) : null}
        </div>
      </div>

      {initial.referenceSheet && showReference ? (
        <section className="reference-drawer" aria-label={initial.referenceSheet.title}>
          <div className="reference-drawer-head">
            <h2>{initial.referenceSheet.title}</h2>
            <button type="button" className="reset-filters" onClick={() => setShowReference(false)}>
              Đóng
            </button>
          </div>
          <div className="reference-drawer-body">
            {initial.referenceSheet.content.split('\n\n').map((part, i) => (
              <p key={i}>
                <MathContent text={part} contentFormat={contentFormat} />
              </p>
            ))}
          </div>
        </section>
      ) : null}

      <section className="study-summary-bar" aria-label="Tiến độ luyện từng câu" aria-live="polite">
        <div className="study-summary-text">
          <span className="study-summary-line">{formatStudySummaryLine(summary)}</span>
          <div className="study-summary-pills">
            <span className="study-pill study-pill-correct">
              <CheckCircle2 size={13} aria-hidden="true" />
              Đúng {summary.correct}
            </span>
            <span className="study-pill study-pill-incorrect">
              <XCircle size={13} aria-hidden="true" />
              Sai {summary.incorrect}
            </span>
            <span className="study-pill study-pill-remaining">Còn lại {summary.remaining}</span>
          </div>
        </div>
        <span className="study-isolation-note">
          <ShieldCheck size={14} aria-hidden="true" />
          Không tính vào thống kê thi thử
        </span>
      </section>

      {isComplete ? (
        <section className="study-completion-banner" aria-label="Hoàn thành phiên luyện từng câu">
          <div className="study-completion-copy">
            <span className="study-completion-kicker">
              <CheckCircle2 size={14} aria-hidden="true" />
              Hoàn thành toàn bộ câu hỏi
            </span>
            <h2>
              Bạn đã chấm xong {summary.total}/{summary.total} câu — đúng {summary.correct} câu (
              {studyAccuracyPercent(summary)}%)
            </h2>
            <p>
              Phiên luyện từng câu không tính vào lịch sử điểm hay chuỗi ngày học. Bạn có thể ôn lại từng lời giải bên
              dưới, luyện lại từ đầu hoặc chuyển sang làm bài bấm giờ.
            </p>
          </div>
          <div className="study-completion-actions">
            <button
              type="button"
              className="button button-secondary"
              disabled={restarting}
              onClick={() => void handleRestart()}
            >
              <RotateCcw size={15} aria-hidden="true" />
              {restarting ? 'Đang tạo phiên mới…' : 'Luyện lại từ đầu'}
            </button>
            <Link className="button button-primary" to={`/exams/${encodeURIComponent(initial.exam.id)}`}>
              <Clock3 size={15} aria-hidden="true" />
              Thử sức bấm giờ
            </Link>
          </div>
        </section>
      ) : null}

      {restartError ? (
        <p className="inline-error" role="alert">
          {restartError}
        </p>
      ) : null}

      <div className={`exam-workspace${hasPassage ? '' : ' exam-workspace-compact'}`}>
        {hasPassage ? (
          <section className="reading-pane" aria-labelledby="study-passage-heading">
            <div className="pane-label">
              <span className="pane-label-line" aria-hidden="true" />
              {question.passageKind === 'experiment' ? 'NGỮ CẢNH THÍ NGHIỆM' : 'ĐOẠN ĐỌC & NGỮ CẢNH'}
            </div>
            <h2 id="study-passage-heading">
              {question.passageTitle ||
                (initial.exam.category === 'reading' || initial.exam.category === 'vocabulary'
                  ? initial.exam.title.replace(/^[^:]+: /, '')
                  : 'Ngữ cảnh câu hỏi')}
            </h2>
            {passageText
              .split('\n\n')
              .filter(Boolean)
              .map((part, i) => (
                <p key={i}>
                  <MathContent text={part} contentFormat={contentFormat} />
                </p>
              ))}
            <FigureGallery assets={question.passageAssets} />
            {sourceLabel ? <p className="source-footnote">{sourceLabel}</p> : null}
          </section>
        ) : null}

        <section className="question-pane" aria-labelledby="study-question-heading">
          <div className="question-topline">
            <span>
              Câu {index + 1} / {initial.questions.length}
            </span>
            <span
              className={`study-topline-badge ${
                currentState === 'correct'
                  ? 'is-correct'
                  : currentState === 'incorrect'
                    ? 'is-incorrect'
                    : 'is-unchecked'
              }`}
            >
              {currentState === 'correct'
                ? 'Đã chấm · Đúng'
                : currentState === 'incorrect'
                  ? 'Đã chấm · Chưa đúng'
                  : 'Chưa kiểm tra'}
            </span>
          </div>

          <h2 id="study-question-heading">
            <MathContent
              text={question.stem}
              contentFormat={contentFormat}
              underlines={question.formatting?.stem_underlines}
            />
          </h2>
          <FigureGallery assets={question.assets} />

          {reveal ? (
            <div className={`study-verdict ${reveal.isCorrect ? 'is-correct' : 'is-incorrect'}`} role="status">
              {reveal.isCorrect ? (
                <>
                  <CheckCircle2 size={17} aria-hidden="true" />
                  Chính xác! Bạn đã chọn đúng đáp án {displayedCorrectLetters}.
                </>
              ) : (
                <>
                  <XCircle size={17} aria-hidden="true" />
                  Chưa đúng. Đáp án đúng là {displayedCorrectLetters} — cùng xem lời giải bên dưới nhé.
                </>
              )}
            </div>
          ) : (
            <p className="question-instruction">
              {isCheckingCurrent ? 'Đang chấm câu hỏi trên máy chủ…' : 'Chọn một đáp án để chấm ngay và xem lời giải.'}
            </p>
          )}

          <div className="answer-options" role="group" aria-label={`Lựa chọn câu ${index + 1}`}>
            {question.options.map((option, optionIndex) => {
              const state = studyOptionState(option.id, reveal)
              const isChosen = reveal?.chosenOption === option.id
              const isPendingThis = isCheckingCurrent && checkingOption?.optionId === option.id
              const stateClass =
                state === 'correct'
                  ? ' is-correct'
                  : state === 'incorrect'
                    ? ' is-incorrect'
                    : state === 'neutral'
                      ? ' is-neutral'
                      : isPendingThis
                        ? ' is-checking'
                        : ''
              return (
                <button
                  key={option.id}
                  type="button"
                  className={`answer-option study-option${stateClass}`}
                  disabled={Boolean(reveal) || isCheckingCurrent}
                  aria-pressed={isChosen || isPendingThis}
                  onClick={() => void handleCheck(option.id)}
                >
                  <span className="option-letter">{optionLabel(optionIndex)}</span>
                  <span className="option-body">
                    <span className="option-text">
                      <MathContent
                        text={option.text}
                        contentFormat={contentFormat}
                        wholeWords={false}
                        underlines={question.formatting?.option_underlines?.[option.id]}
                      />
                    </span>
                    <OptionFigure asset={option.asset} />
                  </span>
                  {state === 'correct' ? (
                    <span className="study-option-badge">
                      <CheckCircle2 size={16} aria-hidden="true" />
                      {isChosen ? 'Bạn chọn · Đúng' : 'Đáp án đúng'}
                    </span>
                  ) : state === 'incorrect' ? (
                    <span className="study-option-badge">
                      <XCircle size={16} aria-hidden="true" />
                      Bạn chọn
                    </span>
                  ) : null}
                </button>
              )
            })}
          </div>

          {checkError ? (
            <p className="inline-error" role="alert" style={{ marginTop: 14 }}>
              {checkError}
            </p>
          ) : null}

          {reveal ? (
            <section className="study-explanation-panel" aria-labelledby="study-explanation-title">
              <h3 id="study-explanation-title">Hiểu vì sao đáp án đúng</h3>
              <div className="correct-explanation">
                <span className="explanation-kicker">ĐÁP ÁN {displayedCorrectLetters}</span>
                <p>
                  <MathContent
                    text={remapOptionReferences(reveal.explanation, question.options)}
                    contentFormat={contentFormat}
                  />
                </p>
              </div>
              <h4>Căn cứ &amp; cấu trúc cần nhớ</h4>
              <blockquote key={question.id}>{renderEvidence(reveal.evidence, index, contentFormat)}</blockquote>
              <h4>Vì sao lựa chọn khác chưa phù hợp</h4>
              <div className="alternatives">
                {question.options
                  .filter(o => !acceptedIds.includes(o.id))
                  .map(o => {
                    const idx = question.options.findIndex(opt => opt.id === o.id)
                    const altText = reveal.alternatives[o.id]
                      ? remapOptionReferences(reveal.alternatives[o.id], question.options)
                      : 'Chưa có phân tích riêng cho lựa chọn này.'
                    return (
                      <p key={o.id}>
                        <strong>{optionLabel(idx)}.</strong>{' '}
                        <MathContent text={altText} contentFormat={contentFormat} />
                      </p>
                    )
                  })}
              </div>
            </section>
          ) : null}

          <div className="question-navigation">
            <button
              type="button"
              className="button button-secondary"
              disabled={index === 0}
              onClick={() => {
                setCheckError('')
                setIndex(value => value - 1)
              }}
            >
              <ArrowLeft size={16} aria-hidden="true" />
              Câu trước
            </button>
            {reveal && nextUnchecked >= 0 && nextUnchecked !== index + 1 && index === initial.questions.length - 1 ? (
              <button
                type="button"
                className="button button-primary"
                onClick={() => {
                  setCheckError('')
                  setIndex(nextUnchecked)
                }}
              >
                Tới câu chưa chấm ({nextUnchecked + 1})
                <ArrowRight size={16} aria-hidden="true" />
              </button>
            ) : (
              <button
                type="button"
                className="button button-primary"
                disabled={index === initial.questions.length - 1}
                onClick={() => {
                  setCheckError('')
                  setIndex(value => value + 1)
                }}
              >
                Câu tiếp
                <ArrowRight size={16} aria-hidden="true" />
              </button>
            )}
          </div>

          <div className="question-help">
            <h3>Học chậm rãi, chắc từng ý.</h3>
            <p>
              Đáp án chỉ được mở từng câu ngay khi bạn chọn. Phím tắt: A–D hoặc 1–4 để chọn và chấm ngay, ←/→ để chuyển
              câu.
            </p>
            {!hasPassage && sourceLabel ? <p className="source-footnote">{sourceLabel}</p> : null}
          </div>
        </section>

        <aside className="exam-controls" aria-label="Tiến độ và điều hướng câu luyện">
          <div className="study-controls-head">
            <BookOpenCheck size={15} aria-hidden="true" />
            LUYỆN TỪNG CÂU · KHÔNG BẤM GIỜ
          </div>

          <div className="study-controls-stats">
            <div className="study-stat-box is-correct">
              <strong>{summary.correct}</strong>
              <span>Đúng</span>
            </div>
            <div className="study-stat-box is-incorrect">
              <strong>{summary.incorrect}</strong>
              <span>Sai</span>
            </div>
            <div className="study-stat-box is-remaining">
              <strong>{summary.remaining}</strong>
              <span>Còn lại</span>
            </div>
          </div>

          <div className="completion-label">
            <strong>
              {summary.checked}/{summary.total}
            </strong>{' '}
            câu đã kiểm tra
          </div>
          <progress aria-label="Tiến độ kiểm tra từng câu" value={summary.checked} max={summary.total} />

          <div className="question-grid study-grid" aria-label="Chọn câu hỏi">
            {initial.questions.map((q, i) => {
              const state = studyQuestionState(q.id, checks)
              const stateClass =
                state === 'correct' ? 'study-correct ' : state === 'incorrect' ? 'study-incorrect ' : ''
              const statusText = state === 'correct' ? 'đúng' : state === 'incorrect' ? 'sai' : 'chưa kiểm tra'
              return (
                <button
                  key={q.id}
                  type="button"
                  className={`${stateClass}${index === i ? 'current' : ''}`}
                  aria-current={index === i ? 'step' : undefined}
                  aria-label={`Câu ${i + 1}, ${statusText}`}
                  onClick={() => {
                    setCheckError('')
                    setIndex(i)
                  }}
                >
                  {String(i + 1).padStart(2, '0')}
                </button>
              )
            })}
          </div>

          <div className="grid-legend">
            <span>
              <i className="legend-square study-correct" />
              Đúng
            </span>
            <span>
              <i className="legend-square study-incorrect" />
              Sai
            </span>
            <span>
              <i className="legend-square study-unchecked" />
              Chưa chấm
            </span>
            <span>
              <i className="legend-square current" />
              Đang xem
            </span>
          </div>

          <div className="study-sidebar-actions">
            <button
              type="button"
              className="button button-secondary full-width"
              disabled={restarting}
              onClick={() => void handleRestart()}
            >
              <RotateCcw size={15} aria-hidden="true" />
              {restarting ? 'Đang tạo phiên mới…' : 'Luyện lại từ đầu'}
            </button>
            <Link className="button button-primary full-width" to={`/exams/${encodeURIComponent(initial.exam.id)}`}>
              <Clock3 size={15} aria-hidden="true" />
              Thử sức bấm giờ
            </Link>
          </div>
          <p className="control-note">
            Đáp án được chấm từng câu trên máy chủ. Chế độ này không bấm giờ và tách biệt khỏi thống kê thi thử.
          </p>
        </aside>
      </div>
    </>
  )
}
