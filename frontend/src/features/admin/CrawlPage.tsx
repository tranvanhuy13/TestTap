import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { ErrorState, Loading, PageHeading } from '../../components/UI'
import { ApiError, request } from '../../lib/api'
import { useResource } from '../../lib/useResource'
import './crawl.css'

type Source = { id: string; name: string; notes?: string }
type Job = { id: string; status: string; config: { name: string }; created_at: string }
const labels: Record<string, string> = { queued: 'Chờ worker', running: 'Đang chạy', discovered: 'Đã tìm liên kết', needs_review: 'Cần kiểm duyệt', failed: 'Thất bại' }

export default function CrawlPage() {
  const load = useCallback(async (signal: AbortSignal) => {
    const [sources, jobs] = await Promise.all([
      request<Source[]>('/admin/crawl/sources', { signal }),
      request<Job[]>('/admin/crawl/jobs', { signal }),
    ])
    return { sources, jobs }
  }, [])
  const { data, error, retry } = useResource(load)
  return <main id="main" className="page-container crawl-page"><PageHeading eyebrow="QUẢN TRỊ / CRAWL DỮ LIỆU" title="Nhập đề từ nguồn tin cậy" description="Tìm PDF → chọn đúng cặp đề và đáp án → nhập để kiểm duyệt. Đề chỉ được xuất bản qua quy trình duyệt riêng." action={<Link className="button button-secondary" to="/admin/members">Quản lý thành viên</Link>} />
    {error ? <ErrorState message={error} retry={retry} /> : !data ? <Loading message="Đang tải dữ liệu quản trị…" /> : <CrawlWorkspace sources={data.sources} initialJobs={data.jobs} />}
  </main>
}

function CrawlWorkspace({ sources, initialJobs }: { sources: Source[]; initialJobs: Job[] }) {
  const [tab, setTab] = useState<'crawl' | 'queue'>('crawl')
  const [source, setSource] = useState(sources[0]?.id ?? '')
  const [command, setCommand] = useState('discover')
  const [jobs, setJobs] = useState(initialJobs)
  const [selected, setSelected] = useState(initialJobs[0]?.id ?? '')
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [notice, setNotice] = useState('')
  const [denied, setDenied] = useState(false)
  const pending = useRef<AbortController | null>(null)
  useEffect(() => () => pending.current?.abort(), [])
  async function act(task: (signal: AbortSignal) => Promise<void>) {
    pending.current?.abort()
    const controller = new AbortController(); pending.current = controller
    setBusy(true); setError(''); setNotice('')
    try { await task(controller.signal) }
    catch (error) {
      if (!controller.signal.aborted) {
        if (error instanceof ApiError && [401, 403].includes(error.status)) { setJobs([]); setDenied(true) }
        setError(error instanceof Error ? error.message : 'Không thể cập nhật tác vụ.')
      }
    } finally { if (!controller.signal.aborted) setBusy(false) }
  }
  async function refresh(signal: AbortSignal) {
    const next = await request<Job[]>('/admin/crawl/jobs', { signal })
    if (!signal.aborted) { setJobs(next); setSelected(current => next.some(job => job.id === current) ? current : next[0]?.id ?? '') }
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    void act(async signal => {
      let exam: unknown
      if (command === 'ingest') {
        try { exam = JSON.parse(String(form.get('metadata'))) }
        catch { throw new Error('Thông tin đề phải là JSON hợp lệ.') }
      }
      const body = { source_id: source, command, rights_evidence: String(form.get('rights')).trim(), max_pages: Number(form.get('pages')),
        ...(command === 'ingest' ? { exam_pdf: form.get('exam-url'), answer_pdf: form.get('answer-url'), expected_count: Number(form.get('count')), exam } : {}) }
      const created = await request<Job>('/admin/crawl/jobs', { method: 'POST', body: JSON.stringify(body), signal })
      // Keep the accepted job visible even if refreshing the queue fails.
      if (!signal.aborted) { setJobs(current => [created, ...current.filter(job => job.id !== created.id)]); setSelected(created.id); setTab('queue'); setNotice('Đã đưa tác vụ vào hàng đợi. Worker sẽ xử lý riêng.') }
    })
  }
  const chosen = jobs.find(job => job.id === selected)
  if (denied) return <ErrorState message="Phiên đăng nhập hoặc quyền quản trị đã thay đổi. Hãy tải lại trang để kiểm tra quyền." retry={() => window.location.reload()} />
  return <><nav className="crawl-tabs" aria-label="Công cụ nhập đề">{(['crawl', 'queue'] as const).map(value => <button key={value} className={tab === value ? 'active' : ''} aria-pressed={tab === value} onClick={() => setTab(value)}>{value === 'crawl' ? 'Crawl dữ liệu' : 'Hàng đợi'}</button>)}</nav>
    {error ? <p className="inline-error" role="alert">{error}</p> : null}{notice ? <p className="notice" role="status">{notice}</p> : null}
    <section className="crawl-card" hidden={tab !== 'crawl'} aria-labelledby="crawl-title"><h2 id="crawl-title">Tạo tác vụ crawl</h2><form onSubmit={submit}><fieldset disabled={busy}>
      <div className="crawl-grid"><label>Nguồn đề<select required value={source} onChange={event => setSource(event.target.value)}>{sources.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>Thao tác<select value={command} onChange={event => setCommand(event.target.value)}><option value="discover">Tìm liên kết PDF</option><option value="ingest">Nhập cặp PDF để duyệt</option></select></label></div>
      <p className="muted">{sources.find(item => item.id === source)?.notes}</p>
      <label>Căn cứ cho phép tải và chuyển đổi nội dung<textarea name="rights" required minLength={10} maxLength={4000} placeholder="Ghi bằng chứng hoặc đường dẫn điều khoản áp dụng cho tài liệu cụ thể" /></label>
      <label>Số trang web tối đa khi tìm PDF (1–20)<input name="pages" type="number" min={1} max={20} defaultValue={10} required /></label>
      {command === 'ingest' ? <><div className="crawl-grid"><label>URL PDF đề<input name="exam-url" type="url" maxLength={2000} required /></label><label>URL PDF đáp án cùng mã đề<input name="answer-url" type="url" maxLength={2000} required /></label></div><label>Số câu dự kiến<input name="count" type="number" min={1} max={200} required /></label><label>Thông tin đề (JSON theo contract)<textarea name="metadata" required spellCheck={false} placeholder={'{"id":"english-2025","version":1,"title":"…","subject":"english","exam_code":"…","duration_seconds":3000,"scoring_policy":"single-choice-equal-10-v1"}'} /></label><p className="muted">Chọn PDF cùng host nguồn. Chưa hỗ trợ Google Drive, OCR, bảng đáp án nhiều mã hoặc dạng Toán mới.</p></> : null}
      <button type="submit" className="button button-primary" disabled={!sources.length || busy}>{busy ? 'Đang xử lý…' : 'Đưa vào hàng đợi'}</button>
    </fieldset></form></section>
    <section className="crawl-card" hidden={tab !== 'queue'} aria-labelledby="queue-title"><div className="crawl-queue-heading"><h2 id="queue-title">Theo dõi tác vụ</h2><button className="button button-secondary" disabled={busy} onClick={() => void act(async signal => { await refresh(signal); if (!signal.aborted) setNotice('Đã cập nhật trạng thái.') })}>{busy ? 'Đang tải…' : 'Tải lại trạng thái'}</button></div><p className="muted">Worker chạy riêng. “Chờ” chưa có nghĩa đã crawl.</p>{jobs.length ? <><label>Tác vụ gần đây<select value={selected} onChange={event => setSelected(event.target.value)}>{jobs.map(job => <option key={job.id} value={job.id}>{labels[job.status] ?? job.status} · {job.config.name} · {job.created_at}</option>)}</select></label><pre>{JSON.stringify(chosen, null, 2)}</pre></> : <p className="crawl-empty">Chưa có tác vụ. Tạo tác vụ crawl hoặc tải lại để cập nhật hàng đợi.</p>}</section>
  </>
}
