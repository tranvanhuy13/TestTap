import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, Bookmark, CheckCircle2, ExternalLink } from 'lucide-react'
import { api, timeLabel } from '../lib/api'
import { optionLabel, practiceLabel, remapOptionReferences } from '../lib/practice'
import { subjectLabel, subjectTheme } from '../lib/subjects'
import { formatExamSource } from '../lib/library'
import { loadMarkedQuestions } from '../lib/examWorkspace'
import { recordGuestResult } from '../lib/guestHistory'
import { useResource } from '../lib/useResource'
import { ErrorState, Loading, PageHeading } from '../components/UI'
import { FigureGallery, MathContent, OptionFigure } from '../components/MathContent'
import { FeedbackPromptCard } from '../components/FeedbackPromptCard'
import { QuestionReportButton } from '../features/question-report/QuestionReportButton'
import { RetryWrongButton } from '../features/wrong-questions/RetryWrongButton'
import type { ContentFormat, Result, ReviewedQuestion } from '../types'
import '../features/exam-ux/exam-ux.css'

export function ResultsPage({ id }: { id: string }) {
  const loader = useCallback((signal: AbortSignal) => api.result(id, signal), [id])
  const { data, error, retry } = useResource(loader)
  const theme = data ? subjectTheme(data.exam.subject) : undefined
  return <main id="main" className="page-container results-page" data-subject={theme}>{error ? <ErrorState message={error} retry={retry} /> : !data ? <Loading message="Đang lấy kết quả và lời giải…" /> : <ResultWorkspace key={data.id} result={data} />}</main>
}
const acceptedOptions = (question: ReviewedQuestion) => question.correctOptions ?? [question.correctOption]
const isCorrect = (question: ReviewedQuestion) => question.chosenOption !== null && acceptedOptions(question).includes(question.chosenOption)

function ResultWorkspace({ result }: { result: Result }) {
  const [filter, setFilter] = useState('all'), [questionId, setQuestionId] = useState(result.questions[0].id)
  useEffect(() => { recordGuestResult(result) }, [result])
  const markedIds = useMemo(() => {
    const validIds = new Set(result.questions.map(q => q.id))
    return loadMarkedQuestions(result.id).filter(id => validIds.has(id))
  }, [result.id, result.questions])
  const markedSet = useMemo(() => new Set(markedIds), [markedIds])
  const contentFormat = result.contentFormat ?? result.exam.contentFormat ?? 'plain'
  const visible = result.questions.filter(q => filter === 'all' || filter === 'correct' && isCorrect(q) || filter === 'wrong' && q.chosenOption !== null && !isCorrect(q) || filter === 'blank' && q.chosenOption === null || filter === 'marked' && markedSet.has(q.id))
  const question = visible.find(q => q.id === questionId) ?? visible[0]
  const questionIndex = question ? result.questions.findIndex(q => q.id === question.id) : -1
  const passageText = question ? (question.passage ?? result.passage ?? '').trim() : ''
  const hasPassage = Boolean(passageText || (question?.passageAssets && question.passageAssets.length > 0))
  const sourceLabel = formatExamSource(result.exam.source)
  const reviewFilters = [
    { id: 'all', label: `Tất cả (${result.questions.length})` },
    { id: 'correct', label: `Đúng (${result.correct})` },
    { id: 'wrong', label: `Sai (${result.incorrect})` },
    { id: 'blank', label: `Bỏ trống (${result.unanswered})` },
    ...(markedIds.length > 0 ? [{ id: 'marked', label: `Đã đánh dấu (${markedIds.length})` }] : []),
  ]
  return <>
    <PageHeading eyebrow="THÊM MỘT BƯỚC TIẾN" title="Kết quả và lời giải" description={result.exam.title} action={<div className="card-tags"><span className="tag subject-tag">{subjectLabel(result.exam.subject)}</span><span className="completed-label"><CheckCircle2 size={16} />Đã hoàn thành</span></div>} />
    <p className="practice-result-label">{practiceLabel(result.practice, result.questions.length)}</p>
    <section className="result-summary" aria-label="Tổng kết bài làm"><div className="primary-score"><strong>{result.correct}<span>/{result.questions.length}</span></strong><p>câu trả lời đúng</p>{result.score !== undefined ? <p>Điểm: {result.score.toLocaleString('vi-VN')} / {result.maxScore ?? 10}</p> : null}</div><div className="summary-metric"><strong>{result.incorrect} <span>/</span> {result.unanswered}</strong><p>sai / chưa trả lời</p></div><div className="summary-metric"><strong>{timeLabel(result.elapsedSeconds)}</strong><p>thời gian làm bài</p></div><div className="result-actions"><RetryWrongButton attemptId={result.id} wrongCount={result.incorrect + result.unanswered} />{result.accountOwned ? <Link className="button button-primary" to="/history">Đã lưu vào tài khoản</Link> : <Link className="button button-primary" to="/login?next=%2Fhistory">Đăng nhập để dùng lịch sử</Link>}<Link className="button button-secondary" to={`/exams/${encodeURIComponent(result.exam.id)}`}>Làm lại đề này</Link><Link className="button button-secondary" to="/">Làm bài tiếp<ArrowRight size={16} /></Link></div></section>
    <FeedbackPromptCard attemptId={result.id} prompt={result.feedbackPrompt} accountOwned={Boolean(result.accountOwned)} />
    <div className="review-workspace"><aside className="review-index"><h2>Danh sách câu</h2><div className="review-filters">{reviewFilters.map(item => <button key={item.id} className={filter === item.id ? 'selected' : ''} aria-pressed={filter === item.id} onClick={() => setFilter(item.id)}>{item.label}</button>)}</div><div className="question-grid result-grid">{visible.map(q => <button key={q.id} className={`${isCorrect(q) ? 'correct' : q.chosenOption ? 'incorrect' : 'blank'}${question?.id === q.id ? ' current' : ''}${markedSet.has(q.id) ? ' marked' : ''}`} aria-label={`Câu ${result.questions.findIndex(item => item.id === q.id) + 1}, ${isCorrect(q) ? 'đúng' : q.chosenOption ? 'sai' : 'bỏ trống'}${markedSet.has(q.id) ? ', đã đánh dấu' : ''}`} onClick={() => setQuestionId(q.id)}>{String(result.questions.findIndex(item => item.id === q.id) + 1).padStart(2, '0')}</button>)}</div><p className="review-key">Đúng: xanh · Sai: đỏ<br />Bỏ trống: nền xám{markedIds.length > 0 ? ' · Đánh dấu: chấm vàng' : ''}</p></aside>
    {question ? <><section className="review-question"><div className="review-question-topline"><p className="eyebrow">CÂU {questionIndex + 1} / {result.questions.length}</p>{markedSet.has(question.id) ? <span className="review-marked-badge"><Bookmark size={12} aria-hidden="true" />Đã đánh dấu xem lại</span> : null}</div><h2><MathContent text={question.stem} contentFormat={contentFormat} underlines={question.formatting?.stem_underlines} /></h2><FigureGallery assets={question.assets} /><p className={`answer-status ${isCorrect(question) ? 'positive' : 'negative'}`}>{isCorrect(question) ? 'Bạn đã trả lời đúng' : question.chosenOption ? 'Cùng xem lại câu này nhé' : 'Bạn chưa trả lời câu này'}</p><div className="answer-options">{question.options.map((option, optionIndex) => <div key={option.id} className={`answer-option reviewed${acceptedOptions(question).includes(option.id) ? ' is-correct' : question.chosenOption === option.id ? ' is-incorrect' : ''}`}><span className="option-letter">{optionLabel(optionIndex)}</span><span className="option-body"><span className="option-text"><MathContent text={option.text} contentFormat={contentFormat} wholeWords={false} underlines={question.formatting?.option_underlines?.[option.id]} /></span><OptionFigure asset={option.asset} /></span>{acceptedOptions(question).includes(option.id) ? <span className="answer-tag">Đáp án</span> : question.chosenOption === option.id ? <span className="answer-tag">Bạn chọn</span> : null}</div>)}</div>{hasPassage ? <details className="passage-reference"><summary>Đọc lại ngữ cảnh</summary>{passageText.split('\n\n').filter(Boolean).map((part, i) => <p key={i}><MathContent text={part} contentFormat={contentFormat} /></p>)}<FigureGallery assets={question.passageAssets} /></details> : null}<QuestionReportButton attemptId={result.id} questionId={question.id} questionNumber={questionIndex + 1} /></section><section className="explanation-pane" aria-labelledby="explanation-title"><h2 id="explanation-title">Hiểu vì sao đáp án đúng</h2><div className="correct-explanation"><span className="explanation-kicker">ĐÁP ÁN {question.options.flatMap((option, optionIndex) => acceptedOptions(question).includes(option.id) ? [optionLabel(optionIndex)] : []).join(' / ')}</span><p><MathContent text={remapOptionReferences(question.explanation, question.options)} contentFormat={contentFormat} /></p></div><h3>Căn cứ & cấu trúc cần nhớ</h3><blockquote key={question.id}>{renderEvidence(question.evidence, questionIndex, contentFormat)}</blockquote><h3>Vì sao lựa chọn khác chưa phù hợp?</h3><div className="alternatives">{question.options.filter(o => !acceptedOptions(question).includes(o.id)).map(o => <p key={o.id}><strong>{optionLabel(question.options.findIndex(option => option.id === o.id))}.</strong> <MathContent text={question.alternatives[o.id] ? remapOptionReferences(question.alternatives[o.id], question.options) : 'Chưa có phân tích riêng cho lựa chọn này.'} contentFormat={contentFormat} /></p>)}</div><button className="button button-secondary" disabled={visible.findIndex(q => q.id === question.id) === visible.length - 1} onClick={() => setQuestionId(visible[visible.findIndex(q => q.id === question.id) + 1].id)}>Câu tiếp theo<ArrowRight size={16} /></button>{sourceLabel ? <p className="source-label">{sourceLabel}</p> : null}</section></> : <div className="empty-review"><CheckCircle2 size={32} /><h2>Không có câu trong nhóm này</h2><p>Chọn “Tất cả” để xem lại bài.</p><button className="button button-secondary" onClick={() => setFilter('all')}>Xem tất cả câu</button></div>}</div>

  </>
}

const EVIDENCE_URL_PATTERN = /(https?:\/\/[^\s<>]+)/g

function buildEvidenceHref(rawUrl: string, evidenceText: string, questionIndex: number): string {
  try {
    const parsed = new URL(rawUrl)
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return rawUrl
    if (parsed.hash) return parsed.toString()
    const noteText = evidenceText.replace(EVIDENCE_URL_PATTERN, '').replace(/[:\-–—|()[\]]+/g, ' ').trim()
    const fragmentTarget = noteText.length >= 4 ? noteText.slice(0, 80) : questionIndex >= 0 ? `Câu ${questionIndex + 1}` : ''
    if (!fragmentTarget) return parsed.toString()
    return `${parsed.toString()}#:~:text=${encodeURIComponent(fragmentTarget)}`
  } catch {
    return rawUrl
  }
}

function renderEvidence(text: string, questionIndex: number, contentFormat: ContentFormat) {
  return text.split(EVIDENCE_URL_PATTERN).map((part, index) => {
    if (!/^https?:\/\//i.test(part)) return <MathContent key={index} text={part} contentFormat={contentFormat} />
    const trimmed = part.replace(/[.,;:!?)\]]+$/, '')
    const trailing = part.slice(trimmed.length)
    const href = buildEvidenceHref(trimmed, text, questionIndex)
    return (
      <span key={index}>
        <a className="evidence-link" href={href} target="_blank" rel="noopener noreferrer" title="Mở nguồn căn cứ và đi tới vị trí liên quan">
          <span className="evidence-link-text">{trimmed}</span>
          <ExternalLink className="evidence-link-icon" size={14} aria-hidden="true" />
        </a>
        {trailing}
      </span>
    )
  })
}
