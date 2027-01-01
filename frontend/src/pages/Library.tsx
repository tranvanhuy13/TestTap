import { useCallback, useEffect, useState } from 'react'
import { useNavigate, Link, useLocation } from 'react-router-dom'
import { ArrowLeft, CheckCircle2, Search } from 'lucide-react'
import { api, categoryLabel } from '../lib/api'
import { countExamsBySubject, examFormatLabel, resolveLibrarySubjects, subjectLabel, subjectTheme, subjectTopics } from '../lib/subjects'
import { useResource } from '../lib/useResource'
import { extractExamYear, filterAndSortLibraryExams, getCardDescription, selectPublicExams } from '../lib/library'
import { DemoNote, EmptyState, ErrorState, ExamCard, Loading, PageHeading } from '../components/UI'
import { ExamDiscovery } from '../features/exam-discovery/ExamDiscovery'
import { QuickPracticePanel } from '../components/QuickPracticePanel'
import { recordRecent } from '../features/exam-discovery/api'
import { useAuth } from '../lib/auth'
import type { Exam, SubjectMeta } from '../types'

const loadExams = (signal: AbortSignal) => api.exams(signal)
const loadSubjects = (signal: AbortSignal): Promise<SubjectMeta[] | null> =>
  api.subjects(signal).catch(() => null)

export function Library() {
  const { data: exams, error, retry } = useResource(loadExams)
  const { data: subjectMeta } = useResource(loadSubjects)
  const [search, setSearch] = useState(''), [subject, setSubject] = useState(''), [category, setCategory] = useState(''), [duration, setDuration] = useState('all'), [year, setYear] = useState(''), [sort, setSort] = useState('default')
  const [starting, setStarting] = useState(''), [startError, setStartError] = useState('')
  const navigate = useNavigate()
  const publicExams = selectPublicExams(exams ?? [])
  const subjects = resolveLibrarySubjects(publicExams, subjectMeta)
  const subjectCounts = countExamsBySubject(publicExams)
  const years = [...new Set(publicExams.map(extractExamYear).filter((value): value is string => Boolean(value)))].sort((a, b) => Number(b) - Number(a))
  const topicOptions = subject
    ? subjectTopics(subject)
    : [...new Set(publicExams.map(exam => exam.category))].map(id => ({ id, label: categoryLabel(id) }))
  const visible = filterAndSortLibraryExams(exams ?? [], { search, subject, category, duration, year, sort })
  const subjectHasNoExams = Boolean(subject) && (subjectCounts[subject] ?? 0) === 0

  function chooseSubject(next: string) {
    setSubject(next)
    setCategory('')
  }
  function reset() { setSubject(''); setSearch(''); setCategory(''); setDuration('all'); setYear(''); setSort('default') }
  async function start(exam: Exam) {
    if (starting) return
    setStarting(exam.id); setStartError('')
    try { const attempt = await api.start(exam.id); navigate(`/attempts/${attempt.id}`) } catch (error) { setStartError((error as Error).message) } finally { setStarting('') }
  }
  return <main id="main" className="page-container discovery-page"><div className="discovery-container"><PageHeading eyebrow="KHÔNG GIAN LUYỆN TẬP" title="Hôm nay, bạn muốn luyện đề nào?" description="Khám phá đề được nhiều người lựa chọn và bắt đầu theo nhịp của bạn." />
    <p className="discovery-public-note"><CheckCircle2 size={18} aria-hidden="true" />Xem đề phổ biến và làm bài ngay, không cần đăng nhập</p>
    <ExamDiscovery />
    <section id="all-exams" className="discovery-catalog" aria-labelledby="catalog-title"><div className="catalog-heading"><div><p className="eyebrow">CHỌN MỘT BÀI PHÙ HỢP</p><h2 id="catalog-title">Khám phá tất cả đề</h2></div><span className="muted">Đáp án và lời giải sau khi nộp</span></div>
      <div className="library-toolbar"><div className="search-field"><label className="sr-only" htmlFor="exam-search">Tìm bài luyện tập</label><Search size={19} aria-hidden="true" /><input id="exam-search" placeholder="Tìm tên đề, môn học hoặc chuyên đề…" value={search} onChange={event => setSearch(event.target.value)} />{search ? <button onClick={() => setSearch('')} aria-label="Xóa từ khóa tìm kiếm">×</button> : null}</div><label className="sort-field"><span className="sr-only">Sắp xếp</span><select value={sort} onChange={event => setSort(event.target.value)}><option value="default">Thứ tự thư viện</option><option value="shortest">Thời lượng ngắn nhất</option></select></label></div>
      <div className="subject-chips" role="group" aria-label="Chọn môn học">
        <button type="button" className={`subject-chip${subject === '' ? ' is-active' : ''}`} aria-pressed={subject === ''} onClick={() => chooseSubject('')}>Tất cả môn{exams ? <span className="subject-chip-count">{publicExams.length}</span> : null}</button>
        {subjects.map(value => {
          const count = subjectCounts[value] ?? 0
          return (
            <button
              type="button"
              key={value}
              data-subject={subjectTheme(value)}
              className={`subject-chip${subject === value ? ' is-active' : ''}${exams && count === 0 ? ' is-empty' : ''}`}
              aria-pressed={subject === value}
              onClick={() => chooseSubject(value)}
            >
              <span className="subject-chip-dot" aria-hidden="true" />
              {subjectLabel(value)}
              {exams ? <span className="subject-chip-count">{count}</span> : null}
            </button>
          )
        })}
      </div>
      {topicOptions.length ? (
        <div className="catalog-categories" role="group" aria-label="Chuyên đề và dạng bài">
          <button type="button" aria-pressed={category === ''} onClick={() => setCategory('')}>Tất cả chuyên đề</button>
          {topicOptions.map(item => <button type="button" key={item.id} aria-pressed={category === item.id} onClick={() => setCategory(item.id)}>{item.label}</button>)}
        </div>
      ) : null}
      <div className="catalog-filters">
        <label htmlFor="subject">Môn học<select id="subject" value={subject} onChange={event => chooseSubject(event.target.value)}><option value="">Tất cả môn</option>{subjects.map(value => <option key={value} value={value}>{subjectLabel(value)}</option>)}</select></label>
        {years.length ? <label htmlFor="exam-year">Năm thi<select id="exam-year" value={year} onChange={event => setYear(event.target.value)}><option value="">Tất cả năm</option>{years.map(value => <option key={value} value={value}>{value}</option>)}</select></label> : null}
        <label htmlFor="duration">Thời lượng<select id="duration" value={duration} onChange={event => setDuration(event.target.value)}><option value="all">Tất cả thời lượng</option><option value="quick">Tối đa 15 phút</option><option value="medium">15–50 phút</option><option value="long">Trên 50 phút</option></select></label>
        <button type="button" className="catalog-reset" onClick={reset}>Xóa bộ lọc</button>
      </div>
      <div className="list-caption" aria-live="polite"><p>{exams ? <><strong>{visible.length}</strong> bài luyện tập{subject ? ` · ${subjectLabel(subject)}` : ''}{category ? ` · ${categoryLabel(category)}` : ''}{year ? ` · Năm ${year}` : ''}</> : error ? 'Chưa tải được danh sách đề' : 'Đang tải danh sách đề…'}</p></div>
      {startError ? <p className="inline-error" role="alert">{startError}</p> : null}
      {error ? <ErrorState message={error} retry={retry} /> : !exams ? <Loading /> : !visible.length ? <EmptyState title={subjectHasNoExams ? `Chưa có đề ${subjectLabel(subject)} được xuất bản` : 'Chưa tìm thấy bài phù hợp'} description={subjectHasNoExams ? `Thư viện đã sẵn sàng hỗ trợ môn ${subjectLabel(subject)} (công thức Toán/Lý/Hóa và chấm điểm chuẩn). Quản trị viên có thể nhập & xuất bản đề mới từ mục Crawl dữ liệu.` : 'Thử từ khóa khác hoặc xóa bộ lọc để xem tất cả bài.'} action={<button className="button button-primary" onClick={reset}>{subjectHasNoExams ? 'Xem tất cả môn' : 'Xóa bộ lọc'}</button>} /> : <div className="exam-grid">{visible.map(exam => <ExamCard key={exam.id} exam={exam} onStart={start} busy={Boolean(starting)} />)}</div>}
      <DemoNote /></section></div></main>
}
export function ExamDetail({ id }: { id: string }) {
  const { user } = useAuth()
  const { search: locationSearch } = useLocation()
  const loader = useCallback((signal: AbortSignal) => api.exam(id, signal), [id])
  const { data: exam, error, retry } = useResource(loader)
  useEffect(() => {
    if (!user || !exam || exam.id !== id) return
    const controller = new AbortController()
    // Recording is optional; a missing discovery API must not block starting an exam.
    void recordRecent(id, controller.signal).catch(() => {})
    return () => controller.abort()
  }, [id, exam, user?.id])
  const detailDescription = exam ? getCardDescription(exam) : ''
  return <main id="main" className="page-container"><Link className="back-link" to="/"><ArrowLeft size={16} />Thư viện đề</Link>{error ? <ErrorState message={error} retry={retry} /> : !exam ? <Loading /> : <div className="detail-layout" data-subject={subjectTheme(exam.subject)}><section><div className="card-tags"><span className="tag subject-tag">{subjectLabel(exam.subject)}</span><span className="tag">{categoryLabel(exam.category)}</span><span className="tag">{examFormatLabel(exam.examFormat, exam.durationSeconds)}</span></div><h1>{exam.title}</h1>{detailDescription ? <p className="muted detail-description">{detailDescription}</p> : null}<div className="detail-metrics"><div><strong>{exam.questionCount}</strong><span>câu hỏi</span></div><div><strong>{exam.durationSeconds / 60}</strong><span>phút làm bài</span></div><div><strong>Có</strong><span>lời giải chi tiết</span></div></div><h2>Bạn sẽ làm gì?</h2><p>Đọc nội dung và chọn một đáp án cho mỗi câu. Sau khi nộp, bạn có thể đối chiếu đáp án, xem lời giải chi tiết{exam.hasReferenceSheet ? ' và tra cứu bảng hằng số/nguyên tử khối trong lúc làm bài' : ''}.</p><DemoNote /></section><QuickPracticePanel key={`${exam.id}:${exam.version}`} exam={exam} preferQuick={new URLSearchParams(locationSearch).get('practice') === 'quick'} refresh={retry} /></div>}</main>
}
