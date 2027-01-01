import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, ArrowRight, Bookmark, BookOpen, CheckCircle2, Clock3 } from 'lucide-react'
import { api, ApiError, timeLabel } from '../lib/api'
import { optionLabel, practiceLabel } from '../lib/practice'
import { subjectLabel, subjectTheme } from '../lib/subjects'
import { formatExamSource } from '../lib/library'
import { clearMarkedQuestions, loadMarkedQuestions, saveMarkedQuestions, submitConfirmSummary } from '../lib/examWorkspace'
import { useResource } from '../lib/useResource'
import { ErrorState, Loading, Modal } from '../components/UI'
import { FigureGallery, MathContent, OptionFigure } from '../components/MathContent'
import type { Attempt } from '../types'
import { useActiveStudy } from '../features/study-rhythm/useActiveStudy'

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
  const [answers, setAnswers] = useState(initial.answers), [index, setIndex] = useState(0)
  const [marked, setMarked] = useState<string[]>(() => loadMarkedQuestions(initial.id))
  const [saving, setSaving] = useState(false), [saveError, setSaveError] = useState(''), [submitting, setSubmitting] = useState(false), [submitError, setSubmitError] = useState(''), [confirming, setConfirming] = useState(false)
  const [expired, setExpired] = useState(false), [showReference, setShowReference] = useState(false)
  const submitLock = useRef(false)
  const requestVersion = useRef(0)
  const pendingSave = useRef<Promise<unknown> | null>(null)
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
  useEffect(() => { saveMarkedQuestions(initial.id, marked) }, [initial.id, marked])
  useEffect(() => { if (initial.submitted) navigate(`/results/${initial.id}`, { replace: true }) }, [initial.id, initial.submitted, navigate])
  const submit = useCallback(async () => {
    if (submitLock.current) return
    submitLock.current = true; setSubmitting(true); setSubmitError(''); setConfirming(false)
    try { await pendingSave.current; await flushStudy.current(); await api.submit(initial.id); clearMarkedQuestions(initial.id); navigate(`/results/${initial.id}`, { replace: true }) }
    catch (error) { setSubmitError((error as Error).message); submitLock.current = false; setSubmitting(false) }
  }, [initial.id, navigate])
  const expire = useCallback(() => { setExpired(true); void submit() }, [submit])
  const answer = useCallback(async (optionId: string) => {
    if (pendingSave.current || submitLock.current || expired) return
    const version = ++requestVersion.current
    setSaving(true); setSaveError('')
    try {
      const savingRequest = api.answer(initial.id, question.id, optionId)
      // Submission waits for the in-flight save, including when the timer expires.
      pendingSave.current = savingRequest.catch(() => undefined)
      await savingRequest
      if (version === requestVersion.current) setAnswers(current => ({ ...current, [question.id]: optionId }))
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) navigate(`/results/${initial.id}`, { replace: true })
      else setSaveError(`${(error as Error).message} Lựa chọn mới chưa được lưu; hãy kiểm tra kết nối rồi chọn lại.`)
    }
    finally { pendingSave.current = null; if (version === requestVersion.current) setSaving(false) }
  }, [expired, initial.id, navigate, question.id])
  const toggleMark = useCallback(() => {
    setMarked(current => current.includes(question.id) ? current.filter(id => id !== question.id) : [...current, question.id])
  }, [question.id])
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (confirming || expired || submitting || event.ctrlKey || event.metaKey || event.altKey) return
      const target = event.target as HTMLElement | null
      if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT' || target.isContentEditable)) return
      if (event.key === 'ArrowLeft' && index > 0 && !saving) { event.preventDefault(); setIndex(v => v - 1); return }
      if (event.key === 'ArrowRight' && index < initial.questions.length - 1 && !saving) { event.preventDefault(); setIndex(v => v + 1); return }
      if (event.key.toLowerCase() === 'f') { event.preventDefault(); toggleMark(); return }
      const optionIndex = ['1', '2', '3', '4'].indexOf(event.key)
      const letterIndex = ['a', 'b', 'c', 'd'].indexOf(event.key.toLowerCase())
      const picked = optionIndex >= 0 ? optionIndex : letterIndex
      if (picked >= 0 && picked < question.options.length && !saving) {
        event.preventDefault()
        void answer(question.options[picked].id)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [answer, confirming, expired, index, initial.questions.length, question.options, saving, submitting, toggleMark])
  return <>
    <Link className="back-link" to="/"><ArrowLeft size={16} />Thư viện đề</Link>
    <div className="exam-page-heading">
      <div>
        <div className="card-tags exam-heading-tags">
          <span className="tag subject-tag">{subjectLabel(initial.exam.subject)}</span>
          <span className="tag">{practiceLabel(initial.practice, initial.questions.length)}</span>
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
        <fieldset className="answer-options" disabled={saving || submitting || expired}>
          <legend className="sr-only">Lựa chọn câu {index + 1}</legend>
          {question.options.map((option, optionIndex) => (
            <label key={option.id} className={`answer-option${answers[question.id] === option.id ? ' is-selected' : ''}`}>
              <input type="radio" name={question.id} value={option.id} checked={answers[question.id] === option.id} onChange={() => void answer(option.id)} />
              <span className="option-letter">{optionLabel(optionIndex)}</span>
              <span className="option-body">
                <span className="option-text"><MathContent text={option.text} contentFormat={contentFormat} wholeWords={false} underlines={question.formatting?.option_underlines?.[option.id]} /></span>
                <OptionFigure asset={option.asset} />
              </span>
              {answers[question.id] === option.id ? <CheckCircle2 size={18} className="option-check" aria-hidden="true" /> : null}
            </label>
          ))}
        </fieldset>
        <button className={`mark-button${marked.includes(question.id) ? ' is-marked' : ''}`} onClick={toggleMark} aria-pressed={marked.includes(question.id)}><Bookmark size={16} />{marked.includes(question.id) ? 'Bỏ đánh dấu' : 'Đánh dấu xem lại'}</button>
        <div className="question-navigation"><button className="button button-secondary" disabled={index === 0 || saving} onClick={() => setIndex(value => value - 1)}><ArrowLeft size={16} />Câu trước</button><button className="button button-primary" disabled={index === initial.questions.length - 1 || saving} onClick={() => setIndex(value => value + 1)}>Câu tiếp<ArrowRight size={16} /></button></div>
        {saveError ? <p className="inline-error" role="alert">{saveError}</p> : <p className="save-status" role="status"><CheckCircle2 size={14} />{saving ? 'Đang lưu lựa chọn…' : answered ? 'Các lựa chọn đã được lưu.' : 'Lựa chọn được lưu khi bạn chọn đáp án.'}</p>}
        {submitError ? <div className="notice notice-error" role="alert"><p>{submitError}</p><button className="button button-secondary" onClick={() => void submit()}>Kiểm tra / nộp lại</button></div> : null}
        <div className="question-help"><h3>Một chút tập trung, một bước tiến.</h3><p>Bạn có thể đổi đáp án trước khi nộp. Phím tắt: A–D hoặc 1–4 chọn đáp án, ←/→ chuyển câu, F đánh dấu xem lại.</p>{initial.accountOwned ? <p role="status">{study.status} Tạm dừng sau 60 giây không tương tác hoặc khi rời tab.</p> : null}{!hasPassage && sourceLabel ? <p className="source-footnote">{sourceLabel}</p> : null}</div>
      </section>
      <aside className="exam-controls" aria-label="Thời gian và điều hướng câu"><div className="timer-label"><Clock3 size={15} />THỜI GIAN CÒN LẠI</div><Clock endsAt={initial.endsAt} serverNow={initial.serverNow} onExpire={expire} /><div className="completion-label"><strong>{answered}/{initial.questions.length}</strong> câu đã trả lời</div><progress aria-label="Tiến độ trả lời" value={answered} max={initial.questions.length} />
        <div className="question-grid" aria-label="Chọn câu hỏi">{initial.questions.map((q, i) => <button key={q.id} className={`${answers[q.id] ? 'answered ' : ''}${index === i ? 'current ' : ''}${marked.includes(q.id) ? 'marked' : ''}`} aria-current={index === i ? 'step' : undefined} aria-label={`Câu ${i + 1}, ${answers[q.id] ? 'đã trả lời' : 'chưa làm'}${marked.includes(q.id) ? ', đã đánh dấu' : ''}`} disabled={saving} onClick={() => setIndex(i)}>{String(i + 1).padStart(2, '0')}</button>)}</div>
        <div className="grid-legend"><span><i className="legend-square answered" />Đã trả lời</span><span><i className="legend-square current" />Đang xem</span><span><i className="legend-square marked" />Đánh dấu</span></div>
        <button className="button button-primary full-width" disabled={saving || submitting} onClick={() => expired ? void submit() : setConfirming(true)}>{submitting ? 'Đang lấy kết quả…' : expired ? 'Xem kết quả hết giờ' : 'Nộp bài'}<ArrowRight size={17} /></button><p className="control-note">Thời gian được kiểm tra tại máy chủ. Khi hết giờ, chỉ các lựa chọn đã lưu được chấm.</p>
      </aside>
    </div>
    {confirming ? <Modal title={confirmCopy.title} onClose={() => setConfirming(false)}><p className="muted">{confirmCopy.description}</p><div className="modal-actions"><button className="button button-secondary" onClick={() => setConfirming(false)}>Làm tiếp</button><button className="button button-primary" onClick={() => void submit()}>Nộp bài ngay</button></div></Modal> : null}
  </>
}
function BookLabel() { return <span className="pane-label-line" aria-hidden="true" /> }
