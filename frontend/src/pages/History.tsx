import { useCallback } from 'react'
import { Link } from 'react-router-dom'
import { api, timeLabel } from '../lib/api'
import { useResource } from '../lib/useResource'
import { ReportFilters, subjectLabel, useReportFilters } from '../components/ReportFilters'
import { EmptyState, ErrorState, Loading, PageHeading } from '../components/UI'

const dateLabel = (date: string) => new Intl.DateTimeFormat('vi-VN', { dateStyle: 'short', timeStyle: 'short', timeZone: 'Asia/Ho_Chi_Minh' }).format(new Date(date))

export function HistoryPage() {
  const filters = useReportFilters()
  const { query, params, setParams } = filters
  const rawPage = Number(params.get('page') ?? '1')
  const page = Number.isSafeInteger(rawPage) && rawPage > 0 ? rawPage : 1
  const offset = (page - 1) * 20
  const loader = useCallback((signal: AbortSignal) => api.history(offset, signal, query), [offset, query])
  const setPage = (value: number) => setParams(previous => { const next = new URLSearchParams(previous); next.set('page', String(value)); return next })
  const { data, error, retry } = useResource(loader)
  return <main id="main" className="page-container"><PageHeading eyebrow="NHÌN LẠI CHẶNG ĐƯỜNG" title="Lịch sử làm bài" description="Các bài đã nộp khi làm bằng tài khoản của bạn." action={<Link className="button button-primary" to="/">Làm bài mới</Link>} />
    <div className="local-history-note"><span className="tag">Lịch sử tài khoản</span><p>Tự động lưu sau khi nộp. Bài làm khách và bản lưu cục bộ trước đây không tự chuyển vào tài khoản.</p></div>
    <ReportFilters {...filters} subjects={data?.availableSubjects ?? []} />
    <form className="history-toolbar" onSubmit={event => { event.preventDefault(); filters.change('search', String(new FormData(event.currentTarget).get('search') ?? '').trim()) }}>
      <div className="search-field"><input key={filters.search} name="search" aria-label="Tìm bài theo tên đề" placeholder="Tìm bài theo tên đề…" maxLength={200} defaultValue={filters.search} /></div><button className="button button-secondary" type="submit">Tìm kiếm</button>
    </form>
    <Link className="table-action" to={`/progress?${new URLSearchParams({ period: filters.period, subject: filters.subject })}`}>Xem tiến bộ theo bộ lọc</Link>
    {error ? <ErrorState message={error} retry={retry} /> : !data ? <Loading /> : !data.total ? <EmptyState title="Chưa có bài phù hợp" description="Thử đổi bộ lọc hoặc làm bài mới bằng tài khoản. Lượt đã kết thúc sẽ được tự động lưu." action={<Link className="button button-primary" to="/">Chọn đề luyện tập</Link>} /> : <>
      <div className="table-scroll"><table className="history-table"><thead><tr><th>Bài luyện tập</th><th>Ngày nộp</th><th>Điểm / 10</th><th>Thời gian</th><th><span className="sr-only">Thao tác</span></th></tr></thead><tbody>{data.items.map(result => <tr key={result.id}><td>{result.exam.title}</td><td>{dateLabel(result.submittedAt)}</td><td>{result.score?.toLocaleString('vi-VN') ?? '—'}</td><td>{timeLabel(result.elapsedSeconds)}</td><td><Link className="table-action" to={`/results/${result.id}`}>Xem kết quả</Link></td></tr>)}</tbody></table></div>
      <div className="history-toolbar"><button className="button button-secondary" disabled={offset === 0} onClick={() => setPage(Math.max(1, page - 1))}>Trang trước</button><p role="status">{data.items.length ? offset + 1 : 0}–{Math.min(offset + data.items.length, data.total)} / {data.total} bài</p><button className="button button-secondary" disabled={offset + data.items.length >= data.total} onClick={() => setPage(page + 1)}>Trang sau</button></div>
    </>}
  </main>
}

export function ProgressPage() {
  const filters = useReportFilters()
  const { query } = filters
  const loader = useCallback((signal: AbortSignal) => api.statistics(signal, query), [query])
  const { data, error, retry } = useResource(loader)
  return <main id="main" className="page-container"><PageHeading eyebrow="TIẾN BỘ TỪNG CHÚT" title="Tiến bộ học tập" description="Kết quả các lượt đã kết thúc của tài khoản, theo bộ lọc đang chọn." action={<Link className="button button-primary" to="/">Luyện thêm một bài</Link>} />
    <ReportFilters {...filters} subjects={data?.availableSubjects ?? []} />
    <p className="report-note">Mỗi lần làm lại tính là một lượt, gồm cả bài tự đóng khi hết giờ. Điểm trung bình là trung bình điểm từng lượt; tỷ lệ đúng gộp tính trên tổng số câu.</p>
    {error ? <ErrorState message={error} retry={retry} /> : !data ? <Loading /> : !data.submittedCount ? <EmptyState title="Chưa có kết quả trong khoảng này" description="Thử đổi bộ lọc hoặc hoàn thành một bài mới. Chưa có dữ liệu khác với điểm bằng 0." action={<Link className="button button-primary" to="/">Bắt đầu luyện tập</Link>} /> : <>
      <section className="progress-summary" aria-label="Thống kê tài khoản"><div><span>Bài đã nộp</span><strong>{data.submittedCount}<small>bài</small></strong></div><div><span>Điểm trung bình</span><strong>{data.averageScore?.toLocaleString('vi-VN')}<small>/ 10</small></strong></div><div><span>Tổng thời gian</span><strong>{Math.round(data.totalSeconds / 60)}<small>phút</small></strong></div><div><span>Câu đã luyện</span><strong>{data.totalQuestions}<small>câu</small></strong></div></section>
      <section className="chart-section"><h2>Điểm qua từng bài</h2><p className="muted">Tối đa 8 lượt gần nhất, từ cũ đến mới. Thang điểm 0–10.</p><div className="bar-chart">{data.recentAttempts.map((item, index) => <div className="chart-row" key={item.id}><Link to={`/results/${item.id}`} title={`${item.title} · ${dateLabel(item.submittedAt)}`}><span className="chart-index">{index + 1}</span>{item.title}<small>{dateLabel(item.submittedAt)}</small></Link><div className="chart-track" aria-hidden="true"><div style={{ width: `${item.score * 10}%` }} /></div><strong>{item.score.toLocaleString('vi-VN')} / 10</strong></div>)}</div></section>
      <section className="chart-section"><h2>Kết quả theo môn</h2><div className="table-scroll"><table className="history-table"><thead><tr><th>Môn học</th><th>Bài đã nộp</th><th>Điểm trung bình / 10</th></tr></thead><tbody>{data.bySubject.map(item => <tr key={item.subject}><td>{subjectLabel(item.subject)}</td><td>{item.submittedCount}</td><td>{item.averageScore.toLocaleString('vi-VN')}</td></tr>)}</tbody></table></div></section>
      <section className="chart-section"><h2>Phân bố câu trả lời</h2><p className="muted">Tỷ lệ trên tổng {data.totalQuestions} câu trong các lượt đang xem.</p><div className="answer-distribution">{[
        { label: 'Đúng', count: data.correctCount }, { label: 'Sai', count: data.incorrectCount }, { label: 'Bỏ trống', count: data.unansweredCount },
      ].map(item => <div key={item.label}><strong>{item.label}: {item.count} câu ({data.totalQuestions ? (item.count / data.totalQuestions * 100).toLocaleString('vi-VN', { maximumFractionDigits: 1 }) : '0'}%)</strong><progress aria-label={item.label} value={item.count} max={data.totalQuestions || 1} /></div>)}</div></section>
      <section className="insight-panel"><h2>Nhìn lại kết quả của bạn</h2><p>Tỷ lệ đúng gộp: {data.totalQuestions ? Math.round(data.correctCount / data.totalQuestions * 100) : 0}%.</p><p>Các đề có số câu và độ khó khác nhau. Điểm trung bình phản ánh bài đã luyện, chưa phải dự đoán điểm thi.</p><Link className="button button-secondary" to={`/history?${new URLSearchParams({ period: filters.period, subject: filters.subject })}`}>Xem lại bài đã làm</Link></section>
    </>}
  </main>
}
