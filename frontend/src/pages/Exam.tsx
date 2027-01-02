import { useCallback, useEffect, useRef, useState } from 'react'
import type { MouseEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, ArrowRight, Bookmark, BookOpen, CheckCircle2, Clock3, LayoutList, RotateCcw, Strikethrough } from 'lucide-react'
import { api, timeLabel } from '../lib/api'
import { optionLabel, practiceLabel } from '../lib/practice'
import { subjectLabel, subjectTheme } from '../lib/subjects'
import { formatExamSource } from '../lib/library'
import { loadMarkedQuestions, saveMarkedQuestions, submitConfirmSummary } from '../lib/examWorkspace'
import { useResource } from '../lib/useResource'
import { ErrorState, Loading, Modal } from '../components/UI'
import { FigureGallery, MathContent, OptionFigure } from '../components/MathContent'
import type { Attempt } from '../types'
import { useActiveStudy } from '../features/study-rhythm/useActiveStudy'
import { useOptimisticAnswers } from '../features/exam-ux/useOptimisticAnswers'
import {
  clearEliminatedOptions,
  isOptionEliminated,
  loadEliminatedOptions,
  saveEliminatedOptions,
  toggleEliminatedOption,
  uneliminateOption,
} from '../features/exam-ux/eliminated'
import type { EliminatedMap } from '../features/exam-ux/eliminated'
import { ExamOverviewDrawer } from '../features/exam-ux/ExamOverviewDrawer'
import '../features/exam-ux/exam-ux.css'

function Clock({ endsAt, serverNow, onExpire }: { endsAt: string; serverNow?: string; onExpire: () => void }) {
  const [baseline] = useState(() => ({ remaining: Date.parse(endsAt) - (serverNow ? Date.parse(serverNow) : Date.now()), tick: performance.now() }))
  const [remaining, setRemaining] = useState(() => Math.max(0, Math.ceil(baseline.remaining / 1000)))
  const expired = useRef(false)
  useEffect(() => {
    function tick() {
      const value = Math.max(0, Math.ceil((baseline.remaining - (performance.now() - baseline.tick)) / 1000))
      setRemaining(value)
      if (value === 0 && !expired.current) { expired.current = true; onExpire() }
    }
    tick()
    const id = window.setInterval(tick, 1000)
    return () => window.clearInterval(id)
  }, [baseline, onExpire])
  return <strong className={`timer${remaining <= 60 ? ' timer-warning' : ''}`} aria-label={`${remaining} giây còn lại`}>{timeLabel(remaining)}</strong>
}
export function ExamPage({ id }: { id: string }) {
  const loader = useCallback((signal: AbortSignal) => api.attempt(id, signal), [id])
  const { data, error, retry } = useResource(loader)
  const theme = data ? subjectTheme(data.exam.subject) : undefined
  return <main id="main" className="page-container exam-page" data-subject={theme}>{error ? <ErrorState message={error} retry={retry} /> : !data ? <Loading message="Đang mở không gian làm bài…" /> : <ExamWorkspace key={data.id} initial={data} />}</main>
}
function ExamWorkspace({ initial }: { initial: Attempt }) {
  const navigate = useNavigate()
  const [index, setIndex] = useState(0)
  const [marked, setMarked] = useState<string[]>(() => loadMarkedQuestions(initial.id))
  const [eliminated, setEliminated] = useState<EliminatedMap>(() => loadEliminatedOptions(initial.id))
  const [submitting, setSubmitting] = useState(false), [submitted, setSubmitted] = useState(initial.submitted), [submitError, setSubmitError] = useState(''), [confirming, setConfirming] = useState(false)
  const [leaveConfirming, setLeaveConfirming] = useState(false), [showOverview, setShowOverview] = useState(false)
  const [expired, setExpired] = useState(false), [showReference, setShowReference] = useState(false)
  const submitLock = useRef(false)
  const leavingRef = useRef(false)
  const handleConflict = useCallback(() => {
    submitLock.current = true
    setSubmitted(true)
    clearEliminatedOptions(initial.id)
    navigate(`/results/${initial.id}`, { replace: true })
  }, [initial.id, navigate])
  const { answers, saving, failedCount, saveError, select, retryFailed, flushForSubmit } = useOptimisticAnswers({
    attemptId: initial.id,
    initialAnswers: initial.answers,
    onConflict: handleConflict,
  })
  const study = useActiveStudy(initial.id, initial.accountOwned === true && !initial.submitted)
  const flushStudy = useRef(study.flush)
  flushStudy.current = study.flush
  const question = initial.questions[index]
  const contentFormat = initial.contentFormat ?? initial.exam.contentFormat ?? 'plain'
  const passageText = (question.passage ?? initial.passage ?? '').trim()
  const hasPassage = Boolean(passageText || (question.passageAssets && question.passageAssets.length > 0))
  const answered = Object.keys(answers).length
  const blank = initial.questions.length - answered
  const confirmCopy = submitConfirmSummary(blank, marked.length)
  const sourceLabel = formatExamSource(initial.exam.source)
  const guardActive = !initial.submitted && !submitted && !submitting && !expired
  useEffect(() => { saveMarkedQuestions(initial.id, marked) }, [initial.id, marked])
  useEffect(() => { saveEliminatedOptions(initial.id, eliminated) }, [initial.id, eliminated])
  useEffect(() => { if (initial.submitted) navigate(`/results/${initial.id}`, { replace: true }) }, [initial.id, initial.submitted, navigate])
  useEffect(() => {
    if (!guardActive) return
    function onBeforeUnload(event: BeforeUnloadEvent) {
      if (leavingRef.current || submitLock.current) return
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', onBeforeUnload)
    return () => window.removeEventListener('beforeunload', onBeforeUnload)
  }, [guardActive])
  const submit = useCallback(async () => {
    if (submitLock.current) return
    submitLock.current = true
    setSubmitting(true)
    setSubmitError('')
    setConfirming(false)
    setLeaveConfirming(false)
    setShowOverview(false)
    try {
      const flush = await flushForSubmit()
      if (flush.conflict) {
        setSubmitted(true)
        clearEliminatedOptions(initial.id)
        navigate(`/results/${initial.id}`, { replace: true })
        return
      }
      if (!flush.ok) {
        setSubmitError(flush.error || 'Chưa lưu xong các lựa chọn lên máy chủ. Hãy kiểm tra kết nối rồi thử nộp lại.')
        submitLock.current = false
        setSubmitting(false)
        return
      }
      await flushStudy.current()
      await api.submit(initial.id)
      setSubmitted(true)
      clearEliminatedOptions(initial.id)
      navigate(`/results/${initial.id}`, { replace: true })
    } catch (error) {
      setSubmitError((error as Error).message)
      submitLock.current = false
      setSubmitting(false)
    }
  }, [flushForSubmit, initial.id, navigate])
  const expire = useCallback(() => { setExpired(true); void submit() }, [submit])
  const answer = useCallback((optionId: string) => {
    if (submitLock.current || expired) return
    setEliminated(current => uneliminateOption(current, question.id, optionId))
    select(question.id, optionId)
  }, [expired, question.id, select])
  const toggleEliminate = useCallback((optionId: string) => {
    if (submitLock.current || expired) return
    setEliminated(current => toggleEliminatedOption(current, question.id, optionId))
  }, [expired, question.id])
  const toggleMark = useCallback(() => {
    setMarked(current => current.includes(question.id) ? current.filter(id => id !== question.id) : [...current, question.id])
  }, [question.id])
  const handleBackClick = useCallback((event: MouseEvent<HTMLAnchorElement>) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return
    if (!guardActive) return
    event.preventDefault()
    setLeaveConfirming(true)
  }, [guardActive])
  const confirmLeave = useCallback(() => {
    leavingRef.current = true
    setLeaveConfirming(false)
    void flushStudy.current()
    navigate('/')
  }, [navigate])
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (confirming || leaveConfirming || showOverview || expired || submitting || event.ctrlKey || event.metaKey || event.altKey) return
      const target = event.target as HTMLElement | null
      if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT' || target.isContentEditable)) return
      if (event.key === 'ArrowLeft' && index > 0) { event.preventDefault(); setIndex(v => v - 1); return }
      if (event.key === 'ArrowRight' && index < initial.questions.length - 1) { event.preventDefault(); setIndex(v => v + 1); return }
      if (event.key.toLowerCase() === 'f') { event.preventDefault(); toggleMark(); return }
      const optionIndex = ['1', '2', '3', '4'].indexOf(event.key)
      const letterIndex = ['a', 'b', 'c', 'd'].indexOf(event.key.toLowerCase())
      const picked = optionIndex >= 0 ? optionIndex : letterIndex
      if (picked >= 0 && picked < question.options.length) {
        event.preventDefault()
        answer(question.options[picked].id)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [answer, confirming, expired, index, initial.questions.length, leaveConfirming, question.options, showOverview, submitting, toggleMark])
  return <>
    <Link className="back-link" to="/" onClick={handleBackClick}><ArrowLeft size={16} />Thư viện đề</Link>
    <div className="exam-page-heading">
      <div>
        <div className="card-tags exam-heading-tags">
          <span className="tag subject-tag">{subjectLabel(initial.exam.subject)}</span>
          <span className="tag">{practiceLabel(initial.practice, initial.questions.length)}</span>
        </div>
        <h1>{initial.exam.title}</h1>
      </div>
      <div className="exam-heading-actions">
        <button
          type="button"
          className="button button-secondary overview-toggle"
          aria-haspopup="dialog"
          aria-expanded={showOverview}
          onClick={() => setShowOverview(true)}
        >
          <LayoutList size={15} aria-hidden="true" />
          Xem toàn đề
        </button>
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
          <button type="button" className="reset-filters" onClick={() => setShowReference(false)}>Đóng</button>
        </div>
        <div className="reference-drawer-body">
          {initial.referenceSheet.content.split('\n\n').map((part, i) => (
            <p key={i}><MathContent text={part} contentFormat={contentFormat} /></p>
          ))}
        </div>
      </section>
    ) : null}
    <div className={`exam-workspace${hasPassage ? '' : ' exam-workspace-compact'}`}>
      {hasPassage ? (
        <section className="reading-pane" aria-labelledby="passage-heading">
          <div className="pane-label"><BookLabel />{question.passageKind === 'experiment' ? 'NGỮ CẢNH THÍ NGHIỆM' : 'ĐOẠN ĐỌC & NGỮ CẢNH'}</div>
          <h2 id="passage-heading">{question.passageTitle || (initial.exam.category === 'reading' || initial.exam.category === 'vocabulary' ? initial.exam.title.replace(/^[^:]+: /, '') : 'Ngữ cảnh câu hỏi')}</h2>
          {passageText.split('\n\n').filter(Boolean).map((part, i) => (
            <p key={i}><MathContent text={part} contentFormat={contentFormat} /></p>
          ))}
          <FigureGallery assets={question.passageAssets} />
          {sourceLabel ? <p className="source-footnote">{sourceLabel}</p> : null}
        </section>
      ) : null}
      <section className="question-pane" aria-labelledby="question-heading">
        <div className="question-topline"><span>Câu {index + 1} / {initial.questions.length}</span>{marked.includes(question.id) ? <span className="marked-label">Đã đánh dấu</span> : null}</div>
        <h2 id="question-heading"><MathContent text={question.stem} contentFormat={contentFormat} underlines={question.formatting?.stem_underlines} /></h2>
        <FigureGallery assets={question.assets} />
        <p className="question-instruction">Chọn một đáp án đúng.</p>
        <fieldset className="answer-options" disabled={submitting || expired}>
          <legend className="sr-only">Lựa chọn câu {index + 1}</legend>
          {question.options.map((option, optionIndex) => {
            const isSelected = answers[question.id] === option.id
            const isEliminated = isOptionEliminated(eliminated, question.id, option.id)
            const letter = optionLabel(optionIndex)
            return (
              <div
                key={option.id}
                className={`answer-option-row${isEliminated ? ' is-eliminated' : ''}`}
                onContextMenu={event => {
                  if (submitting || expired) return
                  event.preventDefault()
                  toggleEliminate(option.id)
                }}
              >
                <label
                  className={`answer-option${isSelected ? ' is-selected' : ''}${isEliminated ? ' is-eliminated' : ''}`}
                  onClick={() => {
                    if (isEliminated && isSelected) {
                      setEliminated(current => uneliminateOption(current, question.id, option.id))
                    }
                  }}
                >
                  <input type="radio" name={question.id} value={option.id} checked={isSelected} onChange={() => answer(option.id)} />
                  <span className="option-letter">{letter}</span>
                  <span className="option-body">
                    <span className="option-text"><MathContent text={option.text} contentFormat={contentFormat} wholeWords={false} underlines={question.formatting?.option_underlines?.[option.id]} /></span>
                    <OptionFigure asset={option.asset} />
                  </span>
                  {isSelected ? <CheckCircle2 size={18} className="option-check" aria-hidden="true" /> : null}
                </label>
                <button
                  type="button"
                  className={`option-eliminate-btn${isEliminated ? ' is-active' : ''}`}
                  aria-pressed={isEliminated}
                  aria-label={isEliminated ? `Bỏ loại trừ đáp án ${letter}` : `Loại trừ đáp án ${letter}`}
                  title={isEliminated ? 'Bỏ loại trừ (hoặc chuột phải)' : 'Loại trừ đáp án này (hoặc chuột phải)'}
                  onClick={() => toggleEliminate(option.id)}
                >
                  {isEliminated ? <RotateCcw size={14} aria-hidden="true" /> : <Strikethrough size={15} aria-hidden="true" />}
                </button>
              </div>
            )
          })}
        </fieldset>
        <button className={`mark-button${marked.includes(question.id) ? ' is-marked' : ''}`} onClick={toggleMark} aria-pressed={marked.includes(question.id)}><Bookmark size={16} />{marked.includes(question.id) ? 'Bỏ đánh dấu' : 'Đánh dấu xem lại'}</button>
        <div className="question-navigation"><button className="button button-secondary" disabled={index === 0} onClick={() => setIndex(value => value - 1)}><ArrowLeft size={16} />Câu trước</button><button className="button button-primary" disabled={index === initial.questions.length - 1} onClick={() => setIndex(value => value + 1)}>Câu tiếp<ArrowRight size={16} /></button></div>
        {saveError ? (
          <div className="inline-error exam-save-error" role="alert">
            <span>{saveError}</span>
            <button type="button" className="button button-secondary exam-save-retry" disabled={saving || submitting} onClick={() => void retryFailed()}>
              {saving ? 'Đang thử lại…' : 'Thử lưu lại'}
            </button>
          </div>
        ) : (
          <p className="save-status" role="status"><CheckCircle2 size={14} />{saving ? 'Đang lưu lựa chọn…' : answered ? 'Các lựa chọn đã được lưu.' : 'Lựa chọn được lưu khi bạn chọn đáp án.'}</p>
        )}
        {submitError ? <div className="notice notice-error" role="alert"><p>{submitError}</p><button className="button button-secondary" onClick={() => void submit()}>Kiểm tra / nộp lại</button></div> : null}
        <div className="question-help"><h3>Một chút tập trung, một bước tiến.</h3><p>Bạn có thể đổi đáp án trước khi nộp, hoặc chuột phải / bấm nút gạch để loại trừ phương án nhiễu. Phím tắt: A–D hoặc 1–4 chọn đáp án, ←/→ chuyển câu, F đánh dấu xem lại.</p>{initial.accountOwned ? <p role="status">{study.status} Tạm dừng sau 60 giây không tương tác hoặc khi rời tab.</p> : null}{!hasPassage && sourceLabel ? <p className="source-footnote">{sourceLabel}</p> : null}</div>
      </section>
      <aside className="exam-controls" aria-label="Thời gian và điều hướng câu"><div className="timer-label"><Clock3 size={15} />THỜI GIAN CÒN LẠI</div><Clock endsAt={initial.endsAt} serverNow={initial.serverNow} onExpire={expire} /><div className="completion-label"><strong>{answered}/{initial.questions.length}</strong> câu đã trả lời</div><progress aria-label="Tiến độ trả lời" value={answered} max={initial.questions.length} />
        <div className="question-grid" aria-label="Chọn câu hỏi">{initial.questions.map((q, i) => <button key={q.id} className={`${answers[q.id] ? 'answered ' : ''}${index === i ? 'current ' : ''}${marked.includes(q.id) ? 'marked' : ''}`} aria-current={index === i ? 'step' : undefined} aria-label={`Câu ${i + 1}, ${answers[q.id] ? 'đã trả lời' : 'chưa làm'}${marked.includes(q.id) ? ', đã đánh dấu' : ''}`} onClick={() => setIndex(i)}>{String(i + 1).padStart(2, '0')}</button>)}</div>
        <div className="grid-legend"><span><i className="legend-square answered" />Đã trả lời</span><span><i className="legend-square current" />Đang xem</span><span><i className="legend-square marked" />Đánh dấu</span></div>
        <button className="button button-primary full-width" disabled={submitting} onClick={() => expired ? void submit() : setConfirming(true)}>{submitting ? 'Đang lấy kết quả…' : expired ? 'Xem kết quả hết giờ' : 'Nộp bài'}<ArrowRight size={17} /></button><p className="control-note">Thời gian được kiểm tra tại máy chủ. Khi hết giờ, chỉ các lựa chọn đã lưu được chấm.</p>
      </aside>
    </div>
    {confirming ? <Modal title={confirmCopy.title} onClose={() => setConfirming(false)}><p className="muted">{confirmCopy.description}</p><div className="modal-actions"><button className="button button-secondary" onClick={() => setConfirming(false)}>Làm tiếp</button><button className="button button-primary" onClick={() => void submit()}>Nộp bài ngay</button></div></Modal> : null}
    {leaveConfirming ? (
      <Modal title="Rời bài đang làm?" onClose={() => setLeaveConfirming(false)}>
        <p className="muted">Đồng hồ vẫn tiếp tục chạy trên máy chủ khi bạn rời khỏi bài. Các lựa chọn đã lưu sẽ được giữ nguyên nếu bạn quay lại trước khi hết giờ.</p>
        {saving || failedCount > 0 ? (
          <p className="leave-exam-note">
            {saving ? 'Một số lựa chọn đang được gửi lên máy chủ. Nên chờ vài giây trước khi rời đi.' : `Có ${failedCount} lựa chọn chưa lưu được lên máy chủ.`}
          </p>
        ) : null}
        <div className="modal-actions">
          <button type="button" className="button button-secondary" onClick={confirmLeave}>Rời khỏi bài</button>
          <button type="button" className="button button-primary" onClick={() => setLeaveConfirming(false)}>Ở lại làm tiếp</button>
        </div>
      </Modal>
    ) : null}
    <ExamOverviewDrawer
      open={showOverview}
      examTitle={initial.exam.title}
      questions={initial.questions}
      answers={answers}
      marked={marked}
      currentIndex={index}
      onSelect={setIndex}
      onClose={() => setShowOverview(false)}
    />
  </>
}
function BookLabel() { return <span className="pane-label-line" aria-hidden="true" /> }
