import { practiceLabel } from '../../lib/practice'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, BookOpen, Clock3, FileText } from 'lucide-react'
import { categoryLabel } from '../../lib/api'
import { isInternalQaExam } from '../../lib/library'
import { subjectLabel, subjectTheme } from '../../lib/subjects'
import { useAuth } from '../../lib/auth'
import { useResource } from '../../lib/useResource'
import { loadOngoing, loadPopular, loadRecent } from './api'
import type { PopularPeriod } from './types'
import './exam-discovery.css'

const periods: { id: PopularPeriod; label: string }[] = [{ id: 'day', label: 'Theo ngày' }, { id: 'week', label: 'Theo tuần' }, { id: 'all', label: 'Tổng số lần làm' }]
const dayFormat = new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', dateStyle: 'short' })
const timeFormat = new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit' })
const timestampFormat = new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', dateStyle: 'short', timeStyle: 'short' })
function SectionStatus({ loading, error, empty, retry }: { loading: boolean; error: string; empty: string; retry: () => void }) {
  if (loading) return <div className="discovery-skeleton" role="status"><span className="sr-only">Đang tải…</span><div /><div /><div /></div>
  if (error) return <div className="discovery-state" role="status"><p>{error}</p><button className="button button-secondary" onClick={retry}>Thử lại</button></div>
  return <div className="discovery-state"><p>{empty}</p></div>
}
export function ExamDiscovery() {
  const { user, loading, error, refresh } = useAuth()
  return <div className="discovery-layout"><PopularSection /><aside className="personal-panel" aria-label="Góc học tập cá nhân">
    {loading || error ? <SectionStatus loading={loading} error={error} empty="" retry={refresh} /> : user ? <PersonalSections key={user.id} /> : <section className="discovery-signin"><p className="eyebrow">GÓC HỌC TẬP CỦA BẠN</p><h2>Tiếp nối mỗi ngày</h2><p>Lưu đề vừa xem và quay lại bài đang làm với tài khoản TestTap.</p><ul><li>Tiếp tục đúng bài đang làm</li><li>Tìm lại các đề vừa xem</li><li>Theo dõi lịch sử luyện tập</li></ul><Link className="button button-primary full-width" to="/login?next=/">Đăng nhập Google</Link></section>}
  </aside></div>
}
function PopularSection() {
  const [period, setPeriod] = useState<PopularPeriod>('day')
  const refs = useRef<(HTMLButtonElement | null)[]>([])
  function changeWithKeyboard(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    let next: number
    switch (event.key) {
      case 'ArrowRight': next = (index + 1) % periods.length; break
      case 'ArrowLeft': next = (index + periods.length - 1) % periods.length; break
      case 'Home': next = 0; break
      case 'End': next = periods.length - 1; break
      default: return
    }
    event.preventDefault(); setPeriod(periods[next].id); refs.current[next]?.focus()
  }
  return <section className="popular-panel" aria-labelledby="popular-heading"><p className="eyebrow">CỘNG ĐỒNG ĐANG LUYỆN</p><h2 id="popular-heading">Đề được làm nhiều nhất</h2>
    <div className="popular-tabs" role="tablist" aria-label="Kỳ thống kê">{periods.map((item, index) => <button key={item.id} id={`popular-tab-${item.id}`} ref={element => { refs.current[index] = element }} role="tab" aria-selected={period === item.id} aria-controls="popular-panel" tabIndex={period === item.id ? 0 : -1} onClick={() => setPeriod(item.id)} onKeyDown={event => changeWithKeyboard(event, index)}>{item.label}</button>)}</div>
    <div id="popular-panel" role="tabpanel" aria-labelledby={`popular-tab-${period}`} tabIndex={0}><PopularResults key={period} period={period} /></div>
    <p className="discovery-explanation">Lượt làm tính khi bắt đầu bài, gồm khách và tài khoản. Mỗi lượt chỉ được tính một lần. Giờ Việt Nam (UTC+7).</p>
  </section>
}
function PopularResults({ period }: { period: PopularPeriod }) {
  const loader = useCallback((signal: AbortSignal) => loadPopular(period, signal), [period])
  const { data, error, retry } = useResource(loader)
  const rawItems = data?.items ?? []
  const realItems = rawItems.filter(({ exam }) => !isInternalQaExam(exam))
  const items = realItems.length > 0 ? realItems : rawItems
  if (error || !data || !items.length) return <SectionStatus loading={!data && !error} error={error} empty="Chưa có lượt làm trong kỳ này. Hãy khám phá đề trong thư viện." retry={retry} />
  return <><p className="popular-period">{period === 'all' ? 'Tổng lượt trong phạm vi dữ liệu được lưu' : `${period === 'day' ? 'Hôm nay' : 'Tuần này'} · ${dayFormat.format(new Date(data.periodStart!))}${period === 'week' ? ` – ${dayFormat.format(new Date(Date.parse(data.periodEnd!) - 1))}` : ''}`}<span>Cập nhật {timestampFormat.format(new Date(data.generatedAt))}</span></p>
    <ol className="popular-list">{items.map(({ exam, attemptCount }, index) => <li key={exam.id} data-subject={subjectTheme(exam.subject)}><span className="popular-rank" aria-label={`Hạng ${index + 1}`}>{String(index + 1).padStart(2, '0')}</span><div className="popular-exam"><Link to={`/exams/${encodeURIComponent(exam.id)}`}>{exam.title}</Link><p><span className="tag subject-tag">{subjectLabel(exam.subject)}</span> · {categoryLabel(exam.category)} · {exam.questionCount} câu · {exam.durationSeconds / 60} phút</p></div><div className="popular-count"><strong>{attemptCount.toLocaleString('vi-VN')}</strong><span>lượt làm</span></div><Link className="button button-secondary popular-open" aria-label={`Xem đề: ${exam.title}`} to={`/exams/${encodeURIComponent(exam.id)}`}>Xem đề</Link></li>)}</ol></>
}
function PersonalSections() {
  return <><OngoingSection /><RecentSection /></>
}
function OngoingSection() {
  const { data, error, retry } = useResource(loadOngoing)
  const [expanded, setExpanded] = useState(false)
  const [elapsed, setElapsed] = useState({ stamp: '', milliseconds: 0 })
  useEffect(() => {
    if (!data) return
    const started = performance.now()
    const timer = window.setInterval(() => setElapsed({ stamp: data.serverNow, milliseconds: performance.now() - started }), 1000)
    return () => window.clearInterval(timer)
  }, [data])
  const serverNow = data ? Date.parse(data.serverNow) + (elapsed.stamp === data.serverNow ? elapsed.milliseconds : 0) : 0
  const items = expanded ? data?.items : data?.items.slice(0, 2)
  return <section className="personal-section" aria-labelledby="ongoing-heading"><div className="personal-heading"><h2 id="ongoing-heading">Đang làm dở{data?.items.length ? <span> · {data.items.length} bài</span> : null}</h2>{data && data.items.length > 2 ? <button onClick={() => setExpanded(!expanded)}>{expanded ? 'Thu gọn' : 'Xem thêm'}</button> : null}</div>
    {error || !data || !items?.length ? <SectionStatus loading={!data && !error} error={error} empty="Chưa có bài đang làm. Chọn một đề để bắt đầu." retry={retry} /> : <div className="ongoing-list">{items.map(item => {
      const ended = Date.parse(item.endsAt) <= serverNow
      return <article className="ongoing-card" data-subject={subjectTheme(item.exam.subject)} key={item.id}><div className="card-tags"><span className="tag subject-tag">{subjectLabel(item.exam.subject)}</span><span className="tag">{categoryLabel(item.exam.category)}</span></div><h3>{item.exam.title}</h3>{item.practice?.mode === 'quick' ? <p className="ongoing-practice-label">{practiceLabel(item.practice, item.questionCount)}</p> : null}<div className="ongoing-meta"><span>Đã trả lời <strong>{item.answeredCount}/{item.questionCount}</strong></span><time dateTime={item.endsAt} title={timestampFormat.format(new Date(item.endsAt))}>{ended ? 'Đã hết giờ' : `Hạn ${timeFormat.format(new Date(item.endsAt))}`}</time></div><progress value={item.answeredCount} max={item.questionCount} aria-label={`Đã trả lời ${item.answeredCount} trên ${item.questionCount} câu`} /><p>{ended ? 'Mở bài để cập nhật kết quả từ máy chủ.' : 'Rời trang không dừng giờ.'}</p><Link className="button button-primary full-width" to={`/attempts/${encodeURIComponent(item.id)}`}>{ended ? 'Xem bài' : 'Tiếp tục làm'}<ArrowRight size={15} aria-hidden="true" /></Link></article>
    })}</div>}
  </section>
}
function RecentSection() {
  const { data, error, retry } = useResource(loadRecent)
  const [expanded, setExpanded] = useState(false)
  const items = expanded ? data : data?.slice(0, 3)
  return <section className="personal-section" aria-labelledby="recent-heading"><div className="personal-heading"><h2 id="recent-heading">Đã xem gần đây</h2>{data && data.length > 3 ? <button onClick={() => setExpanded(!expanded)}>{expanded ? 'Thu gọn' : 'Xem thêm'}</button> : null}</div>
    {error || !data || !items?.length ? <SectionStatus loading={!data && !error} error={error} empty="Các đề bạn xem sẽ xuất hiện ở đây." retry={retry} /> : <ul className="recent-exams">{items.map(item => <li key={item.exam.id} data-subject={subjectTheme(item.exam.subject)}><Link to={`/exams/${encodeURIComponent(item.exam.id)}`} aria-label={`Xem lại: ${item.exam.title}`}><span className="recent-icon" aria-hidden="true">{item.exam.category === 'reading' ? <BookOpen size={17} /> : item.exam.category === 'grammar' ? <FileText size={17} /> : <Clock3 size={17} />}</span><span className="recent-info"><strong>{item.exam.title}</strong><time dateTime={item.lastViewedAt}>{subjectLabel(item.exam.subject)} · {timestampFormat.format(new Date(item.lastViewedAt))}</time></span><ArrowRight size={14} aria-hidden="true" /></Link></li>)}</ul>}
  </section>
}
