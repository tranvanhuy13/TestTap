import { useSearchParams } from 'react-router-dom'

const subjectLabels: Record<string, string> = { english: 'Tiếng Anh', math: 'Toán', physics: 'Vật lý', chemistry: 'Hóa học', biology: 'Sinh học', history: 'Lịch sử', geography: 'Địa lý' }
export const subjectLabel = (subject: string) => Object.hasOwn(subjectLabels, subject) ? subjectLabels[subject] : subject

export function useReportFilters() {
  const [params, setParams] = useSearchParams()
  const period = params.get('period') ?? 'all'
  const subject = params.get('subject') ?? ''
  const search = params.get('search') ?? ''
  const query = new URLSearchParams({ period, subject, search }).toString()
  function change(key: string, value: string) {
    setParams(previous => {
      const next = new URLSearchParams(previous)
      if (value) next.set(key, value)
      else next.delete(key)
      next.delete('page')
      return next
    })
  }
  return { period, subject, search, query, params, setParams, change }
}

export function ReportFilters({ period, subject, subjects, change }: {
  period: string; subject: string; subjects: string[]; change: (key: string, value: string) => void
}) {
  return <div className="report-filters" aria-label="Bộ lọc kết quả">
    <label>Thời gian<select value={period} onChange={event => change('period', event.target.value)}><option value="7d">7 ngày gần đây</option><option value="30d">30 ngày gần đây</option><option value="all">Toàn bộ</option></select></label>
    <label>Môn học<select value={subject} onChange={event => change('subject', event.target.value)}><option value="">Tất cả môn</option>{Array.from(new Set([...subjects, ...(subject ? [subject] : [])])).map(value => <option key={value} value={value}>{subjectLabel(value)}</option>)}</select></label>
    <p className="muted">Theo ngày Việt Nam (UTC+7), gồm hôm nay.</p>
  </div>
}
