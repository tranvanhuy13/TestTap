import { useCallback, useEffect, useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { ArrowLeft, ArrowRight, CheckCircle2, Search } from 'lucide-react'
import { api, categoryLabel } from '../lib/api'
import { useResource } from '../lib/useResource'
import { DemoNote, EmptyState, ErrorState, ExamCard, Loading, PageHeading } from '../components/UI'
import { ExamDiscovery } from '../features/exam-discovery/ExamDiscovery'
import { recordRecent } from '../features/exam-discovery/api'
import { useAuth } from '../lib/auth'
import type { Exam } from '../types'

const categories = [{ id: '', label: 'Tất cả bài' }, { id: 'reading', label: 'Đọc hiểu' }, { id: 'grammar', label: 'Ngữ pháp' }, { id: 'vocabulary', label: 'Từ vựng' }]
const loadExams = (signal: AbortSignal) => api.exams(signal)
export function Library() {
  const { data: exams, error, retry } = useResource(loadExams)
  const [search, setSearch] = useState(''), [subject, setSubject] = useState(''), [category, setCategory] = useState(''), [duration, setDuration] = useState('all'), [sort, setSort] = useState('default')
  const [starting, setStarting] = useState(''), [startError, setStartError] = useState('')
  const navigate = useNavigate()
  const subjects = [...new Set((exams ?? []).map(exam => exam.subject ?? 'english'))]
  let visible = (exams ?? []).filter(exam => (!subject || (exam.subject ?? 'english') === subject) && (!category || exam.category === category) && (!search || `${exam.title} ${exam.description}`.toLocaleLowerCase('vi').includes(search.toLocaleLowerCase('vi'))) && (duration === 'all' || exam.durationSeconds <= 600))
  if (sort === 'shortest') visible = [...visible].sort((a, b) => a.durationSeconds - b.durationSeconds)
  function reset() { setSubject(''); setSearch(''); setCategory(''); setDuration('all') }
  async function start(exam: Exam) {
    if (starting) return
    setStarting(exam.id); setStartError('')
    try { const attempt = await api.start(exam.id); navigate(`/attempts/${attempt.id}`) } catch (error) { setStartError((error as Error).message) } finally { setStarting('') }
  }
  return <main id="main" className="page-container discovery-page"><div className="discovery-container"><PageHeading eyebrow="KHÔNG GIAN LUYỆN TẬP" title="Hôm nay, bạn muốn luyện đề nào?" description="Khám phá đề được nhiều người lựa chọn và bắt đầu theo nhịp của bạn." />
    <p className="discovery-public-note"><CheckCircle2 size={18} aria-hidden="true" />Xem đề phổ biến và làm bài ngay, không cần đăng nhập</p>
    <ExamDiscovery />
    <section id="all-exams" className="discovery-catalog" aria-labelledby="catalog-title"><div className="catalog-heading"><div><p className="eyebrow">CHỌN MỘT BÀI PHÙ HỢP</p><h2 id="catalog-title">Khám phá tất cả đề</h2></div><span className="muted">Đáp án và lời giải sau khi nộp</span></div>
      <div className="library-toolbar"><div className="search-field"><label className="sr-only" htmlFor="exam-search">Tìm bài luyện tập</label><Search size={19} aria-hidden="true" /><input id="exam-search" placeholder="Tìm tên bài hoặc chủ đề…" value={search} onChange={event => setSearch(event.target.value)} />{search ? <button onClick={() => setSearch('')} aria-label="Xóa từ khóa tìm kiếm">×</button> : null}</div><label className="sort-field"><span className="sr-only">Sắp xếp</span><select value={sort} onChange={event => setSort(event.target.value)}><option value="default">Thứ tự thư viện</option><option value="shortest">Thời lượng ngắn nhất</option></select></label></div>
      <div className="catalog-categories" role="group" aria-label="Dạng nội dung">{categories.map(item => <button key={item.id} aria-pressed={category === item.id} onClick={() => setCategory(item.id)}>{item.label}</button>)}</div>
      <div className="catalog-filters"><label htmlFor="subject">Môn học<select id="subject" value={subject} onChange={event => setSubject(event.target.value)}><option value="">Tất cả môn</option>{subjects.map(value => <option key={value} value={value}>{({ english: 'Tiếng Anh', math: 'Toán', physics: 'Vật lý', chemistry: 'Hóa học', biology: 'Sinh học', history: 'Lịch sử', geography: 'Địa lý' } as Record<string, string>)[value] ?? value}</option>)}</select></label><label htmlFor="duration">Thời lượng<select id="duration" value={duration} onChange={event => setDuration(event.target.value)}><option value="all">Tất cả thời lượng</option><option value="quick">Tối đa 10 phút</option></select></label><button className="catalog-reset" onClick={reset}>Xóa bộ lọc</button></div>
      <div className="list-caption" aria-live="polite"><p>{exams ? <><strong>{visible.length}</strong> bài luyện tập{category ? ` · ${categoryLabel(category)}` : ''}</> : error ? 'Chưa tải được danh sách đề' : 'Đang tải danh sách đề…'}</p></div>
      {startError ? <p className="inline-error" role="alert">{startError}</p> : null}
      {error ? <ErrorState message={error} retry={retry} /> : !exams ? <Loading /> : !visible.length ? <EmptyState title="Chưa tìm thấy bài phù hợp" description="Thử từ khóa khác hoặc xóa bộ lọc để xem tất cả bài." action={<button className="button button-primary" onClick={reset}>Xóa bộ lọc</button>} /> : <div className="exam-grid">{visible.map(exam => <ExamCard key={exam.id} exam={exam} onStart={start} busy={Boolean(starting)} />)}</div>}
      <DemoNote /></section></div></main>
}
export function ExamDetail({ id }: { id: string }) {
  const { user } = useAuth()
  const loader = useCallback((signal: AbortSignal) => api.exam(id, signal), [id])
  const { data: exam, error, retry } = useResource(loader)
  useEffect(() => {
    if (!user || !exam || exam.id !== id) return
    const controller = new AbortController()
    // Recording is optional; a missing discovery API must not block starting an exam.
    void recordRecent(id, controller.signal).catch(() => {})
    return () => controller.abort()
  }, [id, exam, user?.id])
  const [busy, setBusy] = useState(false), [startError, setStartError] = useState('')
  const navigate = useNavigate()
  async function start() { if (!exam || busy) return; setBusy(true); try { const a = await api.start(exam.id); navigate(`/attempts/${a.id}`) } catch (error) { setStartError((error as Error).message); setBusy(false) } }
  return <main id="main" className="page-container"><Link className="back-link" to="/"><ArrowLeft size={16} />Thư viện đề</Link>{error ? <ErrorState message={error} retry={retry} /> : !exam ? <Loading /> : <div className="detail-layout"><section><span className="tag">{categoryLabel(exam.category)}</span><h1>{exam.title}</h1><p className="muted detail-description">{exam.description}</p><div className="detail-metrics"><div><strong>{exam.questionCount}</strong><span>câu hỏi</span></div><div><strong>{exam.durationSeconds / 60}</strong><span>phút làm bài</span></div><div><strong>Có</strong><span>lời giải chi tiết</span></div></div><h2>Bạn sẽ làm gì?</h2><p>Đọc nội dung và chọn một đáp án cho mỗi câu. Sau khi nộp, bạn có thể đối chiếu đáp án, xem giải thích và đọc lại ngữ cảnh.</p><DemoNote /></section><aside className="start-panel"><h2>Sẵn sàng bắt đầu?</h2><p>Không cần đăng nhập. Đồng hồ bắt đầu khi máy chủ tạo lượt làm.</p><ul><li>Có thể đổi đáp án trước khi nộp</li><li>Xem lại các câu đã đánh dấu</li><li>Chủ động lưu kết quả trên thiết bị</li></ul>{startError ? <p className="inline-error" role="alert">{startError}</p> : null}<button className="button button-primary full-width" onClick={start} disabled={busy}>{busy ? 'Đang mở bài…' : 'Bắt đầu làm bài'}<ArrowRight size={17} /></button></aside></div>}</main>
}
