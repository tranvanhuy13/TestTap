import { useCallback } from 'react'
import { ArrowRight, Search } from 'lucide-react'
import type { Result } from '../types'
import { ReportLoading } from '../components/ReportLoading'
import { Link } from 'react-router-dom'
import { StudyRhythm } from '../features/study-rhythm/StudyRhythm'
import { WrongQuestionsSection } from '../features/wrong-questions/WrongQuestionsSection'
import { PaceHighlight, TopicAnalyticsSection } from '../features/topic-analytics/TopicAnalyticsSection'
import { practiceLabel } from '../lib/practice'
import { api, timeLabel } from '../lib/api'
import { useResource } from '../lib/useResource'
import { ReportFilters, subjectLabel, useReportFilters } from '../components/ReportFilters'
import { subjectTheme } from '../lib/subjects'
import { EmptyState, ErrorState, PageHeading } from '../components/UI'

const dateLabel = (date: string) => new Intl.DateTimeFormat('vi-VN', { dateStyle: 'short', timeStyle: 'short', timeZone: 'Asia/Ho_Chi_Minh' }).format(new Date(date))

function HistoryRows({ items }: { items: Result[] }) {
  return <>
    <div className="table-scroll history-desktop"><table className="history-table"><thead><tr><th>Bài luyện tập</th><th>Ngày nộp (UTC+7)</th><th>Điểm / 10</th><th>Thời gian</th><th>Thao tác</th></tr></thead><tbody>{items.map(result => <tr key={result.id}>
      <td><Link to={`/results/${result.id}`}>{result.exam.title}</Link><small><span className="tag subject-tag" data-subject={subjectTheme(result.exam.subject)}>{subjectLabel(result.exam.subject ?? 'english')}</span> · {practiceLabel(result.practice, result.questions?.length ?? result.exam.questionCount ?? 0)}</small></td>
      <td>{dateLabel(result.submittedAt)}</td><td><span className="score-pill">{result.score?.toLocaleString('vi-VN') ?? '—'}</span></td><td>{timeLabel(result.elapsedSeconds)}</td><td><Link className="table-action" aria-label={`Xem kết quả: ${result.exam.title}`} to={`/results/${result.id}`}>Xem kết quả</Link></td>
    </tr>)}</tbody></table></div>
    <ul className="history-cards" aria-label="Bài đã làm">{items.map(result => <li key={result.id}>
      <h2><Link to={`/results/${result.id}`}>{result.exam.title}</Link></h2><p className="muted">{dateLabel(result.submittedAt)} (UTC+7)</p>
      <p className="history-practice-label">{practiceLabel(result.practice, result.questions?.length ?? result.exam.questionCount ?? 0)}</p>
      <div className="history-card-metrics"><strong>{result.score?.toLocaleString('vi-VN') ?? '—'} / 10 điểm</strong><span>{timeLabel(result.elapsedSeconds)} phút</span></div>
      <Link className="table-action" aria-label={`Xem kết quả và lời giải: ${result.exam.title}`} to={`/results/${result.id}`}>Xem kết quả và lời giải<ArrowRight size={16} /></Link>
    </li>)}</ul>
  </>
}

export function HistoryPage() {
  const filters = useReportFilters()
  const { query, params, setParams } = filters
  const rawPage = Number(params.get('page') ?? '1')
  const page = Number.isSafeInteger(rawPage) && rawPage > 0 ? rawPage : 1
  const offset = (page - 1) * 20
  const loader = useCallback((signal: AbortSignal) => api.history(offset, signal, query), [offset, query])
  const setPage = (value: number) => setParams(previous => { const next = new URLSearchParams(previous); next.set('page', String(value)); return next })
  const { data, error, retry } = useResource(loader)
  return <main id="main" className="page-container account-page"><PageHeading eyebrow="NHÌN LẠI CHẶNG ĐƯỜNG" title="Lịch sử làm bài" description="Những bài đã hoàn thành, được lưu theo tài khoản của bạn." action={<Link className="button button-primary" to="/">Làm bài mới</Link>} />
    <ReportFilters {...filters} subjects={data?.availableSubjects ?? []} />
    {!error ? <WrongQuestionsSection subject={filters.subject} /> : null}
    <div className="history-search-row"><form className="history-toolbar" onSubmit={event => { event.preventDefault(); filters.change('search', String(new FormData(event.currentTarget).get('search') ?? '').trim()) }}>
      <div className="search-field"><Search size={18} aria-hidden="true" /><input key={filters.search} name="search" aria-label="Tìm bài theo tên đề" placeholder="Tìm bài theo tên đề…" maxLength={200} defaultValue={filters.search} /></div><button className="button button-secondary" type="submit">Tìm kiếm</button>
    </form>
    <Link className="table-action" to={`/progress?${new URLSearchParams({ period: filters.period, subject: filters.subject })}`}>Xem tiến bộ theo bộ lọc<ArrowRight size={18} /></Link></div>
    {error ? <ErrorState message={error} retry={retry} /> : !data ? <ReportLoading /> : !data.total ? <EmptyState title="Chưa có bài phù hợp" description="Thử đổi bộ lọc hoặc làm bài mới bằng tài khoản. Lượt đã kết thúc sẽ được tự động lưu." action={<Link className="button button-primary" to="/">Chọn đề luyện tập</Link>} /> : <>
      <HistoryRows items={data.items} />
      <div className="history-toolbar"><button className="button button-secondary" disabled={offset === 0} onClick={() => setPage(Math.max(1, page - 1))}>Trang trước</button><p role="status">{data.items.length ? offset + 1 : 0}–{Math.min(offset + data.items.length, data.total)} / {data.total} bài</p><button className="button button-secondary" disabled={offset + data.items.length >= data.total} onClick={() => setPage(page + 1)}>Trang sau</button></div>
    </>}
    <p className="report-note">Tự động lưu sau khi kết thúc bài. Bài làm khách và bản lưu cục bộ trước đây không tự chuyển vào tài khoản.</p>
  </main>
}

export function ProgressPage() { return <ProgressOverview /> }

function ProgressOverview() {
  const filters = useReportFilters()
  const { query } = filters
  const loader = useCallback((signal: AbortSignal) => api.statistics(signal, query), [query])
  const { data, error, retry } = useResource(loader)
  return <main id="main" className="page-container account-page"><PageHeading eyebrow="TIẾN BỘ TỪNG CHÚT" title="Tổng quan học tập" description="Theo dõi nhịp học và kết quả luyện tập của bạn trong cùng một nơi." action={<Link className="button button-primary" to="/">Luyện thêm một bài</Link>} />
    <StudyRhythm />
    <h2 className="progress-overview-title">Tổng quan kết quả</h2>
    <ReportFilters {...filters} subjects={data?.availableSubjects ?? []} />
    {error ? <ErrorState message={error} retry={retry} /> : !data ? <ReportLoading /> : !data.submittedCount ? <EmptyState title="Chưa có kết quả trong khoảng này" description="Thử đổi bộ lọc hoặc hoàn thành một bài mới. Chưa có dữ liệu khác với điểm bằng 0." action={<Link className="button button-primary" to="/">Bắt đầu luyện tập</Link>} /> : <>
      <section className="progress-summary" aria-label="Thống kê tài khoản"><div><span>Lượt đã kết thúc</span><strong>{data.submittedCount}<small>lượt</small></strong></div><div><span>Điểm trung bình</span><strong>{data.averageScore?.toLocaleString('vi-VN')}<small>/ 10</small></strong></div><div><span>Tổng thời gian</span><strong>{Math.round(data.totalSeconds / 60)}<small>phút</small></strong></div><div><span>Câu đã luyện</span><strong>{data.totalQuestions}<small>câu</small></strong></div></section>
      <PaceHighlight avgSecondsPerQuestion={data.avgSecondsPerQuestion} totalQuestions={data.totalQuestions} />
      <div className="report-main-grid">
      <section className="chart-section"><h2>Điểm qua từng bài</h2><p className="muted">Tối đa 8 lượt gần nhất, từ cũ đến mới. Thang điểm 0–10.</p><div className="bar-chart">{data.recentAttempts.map((item, index) => <div className="chart-row" key={item.id}><Link to={`/results/${item.id}`} title={`${item.title} · ${dateLabel(item.submittedAt)}`}><span className="chart-index">{index + 1}</span>{item.title}<small>{dateLabel(item.submittedAt)}</small></Link><div className="chart-track" aria-hidden="true"><div style={{ width: `${item.score * 10}%` }} /></div><strong>{item.score.toLocaleString('vi-VN')} / 10</strong></div>)}</div></section>
      <section className="answer-panel"><h2>Phân bố câu trả lời</h2><p className="muted">Tỷ lệ trên tổng {data.totalQuestions} câu trong các lượt đang xem.</p><div className="answer-distribution">{[
        { label: 'Đúng', count: data.correctCount }, { label: 'Sai', count: data.incorrectCount }, { label: 'Bỏ trống', count: data.unansweredCount },
      ].map(item => <div key={item.label}><strong>{item.label}: {item.count} câu ({data.totalQuestions ? (item.count / data.totalQuestions * 100).toLocaleString('vi-VN', { maximumFractionDigits: 1 }) : '0'}%)</strong><progress aria-label={item.label} value={item.count} max={data.totalQuestions || 1} /></div>)}</div><p className="pooled-ratio">Tỷ lệ đúng gộp: {data.totalQuestions ? (data.correctCount / data.totalQuestions * 100).toLocaleString('vi-VN', { maximumFractionDigits: 1 }) : '0'}%.</p></section>
      </div>
      <section className="chart-section"><h2>Kết quả theo môn</h2><div className="table-scroll"><table className="history-table"><thead><tr><th>Môn học</th><th>Bài đã nộp</th><th>Điểm trung bình / 10</th></tr></thead><tbody>{data.bySubject.map(item => <tr key={item.subject}><td><span className="tag subject-tag" data-subject={subjectTheme(item.subject)}>{subjectLabel(item.subject)}</span></td><td>{item.submittedCount}</td><td>{item.averageScore.toLocaleString('vi-VN')}</td></tr>)}</tbody></table></div></section>
      <TopicAnalyticsSection data={data} />

      <section className="report-explanation" aria-label="Cách đọc thống kê"><p>Mỗi lần làm lại tính là một lượt, gồm cả bài tự đóng khi hết giờ. Điểm trung bình là trung bình điểm từng lượt; tỷ lệ đúng gộp tính trên tổng số câu.</p><p>Các đề có số câu và độ khó khác nhau. Điểm trung bình phản ánh bài đã luyện, chưa phải dự đoán điểm thi.</p><Link className="button button-secondary" to={`/history?${new URLSearchParams({ period: filters.period, subject: filters.subject })}`}>Xem lại bài đã làm</Link></section>
    </>}
  </main>
}
