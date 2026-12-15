import { useCallback, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, timeLabel } from '../lib/api'
import { useResource } from '../lib/useResource'
import { EmptyState, ErrorState, Loading, PageHeading } from '../components/UI'

const dateLabel = (date: string) => new Intl.DateTimeFormat('vi-VN', { dateStyle: 'short', timeStyle: 'short' }).format(new Date(date))

export function HistoryPage() {
  const [offset, setOffset] = useState(0)
  const loader = useCallback((signal: AbortSignal) => api.history(offset, signal), [offset])
  const { data, error, retry } = useResource(loader)
  return <main id="main" className="page-container"><PageHeading eyebrow="NHÌN LẠI CHẶNG ĐƯỜNG" title="Lịch sử làm bài" description="Các bài đã nộp khi làm bằng tài khoản của bạn." action={<Link className="button button-primary" to="/">Làm bài mới</Link>} />
    <div className="local-history-note"><span className="tag">Lịch sử tài khoản</span><p>Tự động lưu sau khi nộp. Bài làm khách và bản lưu cục bộ trước đây không tự chuyển vào tài khoản.</p></div>
    {error ? <ErrorState message={error} retry={retry} /> : !data ? <Loading /> : !data.total ? <EmptyState title="Bài đầu tiên đang chờ bạn" description="Bắt đầu bài mới khi đã đăng nhập. Sau khi nộp, kết quả sẽ xuất hiện tại đây." action={<Link className="button button-primary" to="/">Chọn đề luyện tập</Link>} /> : <>
      <div className="table-scroll"><table className="history-table"><thead><tr><th>Bài luyện tập</th><th>Ngày nộp</th><th>Điểm / 10</th><th>Thời gian</th><th><span className="sr-only">Thao tác</span></th></tr></thead><tbody>{data.items.map(result => <tr key={result.id}><td>{result.exam.title}</td><td>{dateLabel(result.submittedAt)}</td><td>{result.score?.toLocaleString('vi-VN') ?? '—'}</td><td>{timeLabel(result.elapsedSeconds)}</td><td><Link className="table-action" to={`/results/${result.id}`}>Xem kết quả</Link></td></tr>)}</tbody></table></div>
      <div className="history-toolbar"><button className="button button-secondary" disabled={offset === 0} onClick={() => setOffset(value => Math.max(0, value - 20))}>Trang trước</button><p role="status">{offset + 1}–{Math.min(offset + data.items.length, data.total)} / {data.total} bài</p><button className="button button-secondary" disabled={offset + data.items.length >= data.total} onClick={() => setOffset(value => value + 20)}>Trang sau</button></div>
    </>}
  </main>
}

export function ProgressPage() {
  const loader = useCallback((signal: AbortSignal) => api.statistics(signal), [])
  const { data, error, retry } = useResource(loader)
  return <main id="main" className="page-container"><PageHeading eyebrow="TIẾN BỘ TỪNG CHÚT" title="Tiến bộ học tập" description="Thống kê toàn bộ lượt đã nộp của tài khoản, được tính tại máy chủ." action={<Link className="button button-primary" to="/">Luyện thêm một bài</Link>} />
    {error ? <ErrorState message={error} retry={retry} /> : !data ? <Loading /> : !data.submittedCount ? <EmptyState title="Mỗi bài làm là một bước tiến" description="Nộp bài đầu tiên khi đã đăng nhập để bắt đầu theo dõi tiến bộ. Chưa có dữ liệu khác với điểm bằng 0." action={<Link className="button button-primary" to="/">Bắt đầu luyện tập</Link>} /> : <>
      <section className="progress-summary" aria-label="Thống kê tài khoản"><div><span>Bài đã nộp</span><strong>{data.submittedCount}<small>bài</small></strong></div><div><span>Điểm trung bình</span><strong>{data.averageScore?.toLocaleString('vi-VN')}<small>/ 10</small></strong></div><div><span>Tổng thời gian</span><strong>{Math.round(data.totalSeconds / 60)}<small>phút</small></strong></div><div><span>Câu đã luyện</span><strong>{data.totalQuestions}<small>câu</small></strong></div></section>
      <section className="chart-section"><h2>Điểm qua từng bài</h2><p className="muted">Tối đa 8 lượt gần nhất, từ cũ đến mới. Thang điểm 0–10.</p><div className="bar-chart">{data.recentAttempts.map((item, index) => <div className="chart-row" key={item.id}><Link to={`/results/${item.id}`} title={`${item.title} · ${dateLabel(item.submittedAt)}`}><span className="chart-index">{index + 1}</span>{item.title}</Link><div className="chart-track" aria-hidden="true"><div style={{ width: `${item.score * 10}%` }} /></div><strong>{item.score.toLocaleString('vi-VN')} / 10</strong></div>)}</div></section>
      <section className="chart-section"><h2>Kết quả theo môn</h2><div className="table-scroll"><table className="history-table"><thead><tr><th>Môn học</th><th>Bài đã nộp</th><th>Điểm trung bình / 10</th></tr></thead><tbody>{data.bySubject.map(item => <tr key={item.subject}><td>{item.subject === 'english' ? 'Tiếng Anh' : item.subject}</td><td>{item.submittedCount}</td><td>{item.averageScore.toLocaleString('vi-VN')}</td></tr>)}</tbody></table></div></section>
      <section className="insight-panel"><h2>Nhìn lại kết quả của bạn</h2><p>Tỷ lệ đúng gộp: {data.totalQuestions ? Math.round(data.correctCount / data.totalQuestions * 100) : 0}%.</p><p>Các đề có số câu và độ khó khác nhau. Điểm trung bình phản ánh bài đã luyện, chưa phải dự đoán điểm thi.</p><Link className="button button-secondary" to="/history">Xem lại bài đã làm</Link></section>
    </>}
  </main>
}
