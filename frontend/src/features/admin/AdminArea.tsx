import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { Link, Navigate, NavLink, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { Activity, ArrowDownToLine, ArrowUpRight, ChartNoAxesCombined, Database, MessageSquare, Search, ShieldCheck, Star, Users } from 'lucide-react'
import { Loading, PageHeading } from '../../components/UI'
import { useAuth } from '../../lib/auth'
import { ApiError } from '../../lib/api'
import { optionLabel, practiceLabel } from '../../lib/practice'
import { FEEDBACK_CRITERIA } from '../../lib/feedback'
import { adminApi } from './api'
import { downloadCsv } from './csv'
import { useAdminQuery } from './useAdminQuery'
import { AdminDialog, AdminFailure, Identity, Pagination, PrivacyNote, QueryState, Status, dateLabel, scoreLabel } from './UI'
import type { AdminAttempt, AttemptsPage, Member, MembersPage } from './types'
import CrawlPage from '../../pages/Crawl'
import './admin.css'

const LIMIT = 8
type Mode = 'members' | 'results' | 'feedback' | 'activity'
type Selection = { kind: 'member' | 'attempt'; id: string } | null
const titles: Record<Mode, [string, string]> = {
  members: ['Quản lý thành viên', 'Hiểu hoạt động học tập, hỗ trợ đúng người, đúng lúc.'],
  results: ['Kết quả bài làm', 'Theo dõi bài làm của thành viên và mở từng kết quả để đối chiếu.'],
  feedback: ['Đánh giá sau bài thi', 'Tổng hợp điểm sao, nhận xét theo tiêu chí và email liên hệ từ người làm bài.'],
  activity: ['Nhật ký quản trị', 'Đối chiếu thay đổi tài khoản với người thực hiện, thời gian và lý do.'],
}

export default function AdminArea() {
  const { pathname, search } = useLocation()
  const { user } = useAuth()
  const crawling = pathname === '/admin/crawl'
  const mode: Mode = pathname === '/admin/results' ? 'results' : pathname === '/admin/feedback' ? 'feedback' : pathname === '/admin/activity' ? 'activity' : 'members'
  if (pathname === '/admin' || pathname === '/admin/') return <Navigate to="/admin/members" replace />
  if (!['/admin/members', '/admin/results', '/admin/feedback', '/admin/activity', '/admin/crawl'].includes(pathname)) return <main id="main" className="empty-state"><h1>Không tìm thấy trang quản trị</h1><Link to="/admin/members" className="button button-primary">Về quản lý thành viên</Link></main>
  return <div className="admin-shell"><aside className="admin-sidebar"><p className="admin-nav-label">KHÔNG GIAN QUẢN TRỊ</p><nav aria-label="Thanh điều hướng admin">
    <NavLink to="/admin/members"><Users size={18} />Thành viên</NavLink><NavLink to="/admin/results"><ChartNoAxesCombined size={18} />Kết quả bài làm</NavLink><NavLink to="/admin/feedback"><MessageSquare size={18} />Đánh giá</NavLink><NavLink to="/admin/activity"><Activity size={18} />Nhật ký quản trị</NavLink><NavLink to="/admin/crawl"><Database size={18} />Crawl dữ liệu</NavLink>
  </nav><div className="admin-sidebar-note"><ShieldCheck size={22} /><strong>Quản trị có trách nhiệm</strong><p>Chỉ truy cập thông tin cần thiết để hỗ trợ thành viên.</p></div><div className="admin-current-user"><strong>{user?.name}</strong><small>Quản trị viên</small></div></aside><main id="main" className="admin-main"><div className="admin-breadcrumb">Quản trị <span>/</span> {crawling ? 'Crawl dữ liệu' : titles[mode][0]}</div>{crawling ? <CrawlPage embedded /> : <AdminContent key={pathname + search} mode={mode} />}</main></div>
}

function useListFilters(mode: Mode) {
  const [params, setParams] = useSearchParams()
  const rawOffset = Number(params.get('offset') ?? 0)
  const offset = Number.isSafeInteger(rawOffset) && rawOffset >= 0 && rawOffset <= 1_000_000 ? Math.floor(rawOffset / LIMIT) * LIMIT : 0
  const q = (params.get('q') ?? '').slice(0, 200)
  const allowedStatus = mode === 'members' ? ['active', 'locked'] : ['submitted', 'expired', 'in_progress']
  const status = allowedStatus.includes(params.get('status') ?? '') ? params.get('status')! : ''
  const sort = ['recent', 'score', 'name'].includes(params.get('sort') ?? '') ? params.get('sort')! : 'recent'
  const memberId = mode === 'results' ? (params.get('memberId') ?? '').slice(0, 100) : ''
  const query = new URLSearchParams({ offset: String(offset), limit: String(LIMIT), q, status, sort, ...(memberId ? { userId: memberId } : {}) }).toString()
  function update(values: Record<string, string>) {
    const next = new URLSearchParams(params)
    next.set('offset', '0')
    Object.entries(values).forEach(([key, value]) => { if (value) next.set(key, value); else next.delete(key) })
    setParams(next)
  }
  return { q, status, sort, memberId, offset, query, update, reset: () => setParams({}), page: (next: number) => update({ offset: String(next) }) }
}

function Filters({ mode, filters }: { mode: Mode; filters: ReturnType<typeof useListFilters> }) {
  const [search, setSearch] = useState(filters.q)
  const submit = (e: FormEvent) => { e.preventDefault(); filters.update({ q: search.trim() }) }
  return <><div className="admin-filters"><form onSubmit={submit} role="search"><label className="admin-search"><Search size={17} aria-hidden="true" /><input aria-label={mode === 'members' ? 'Tìm tên, email hoặc mã thành viên' : 'Tìm thành viên, tên đề hoặc mã bài làm'} type="search" maxLength={200} value={search} onChange={e => setSearch(e.target.value)} placeholder={mode === 'members' ? 'Tìm tên, email hoặc mã thành viên' : 'Tìm thành viên, tên đề hoặc mã bài làm'} /></label><button className="button button-secondary" type="submit">Tìm</button></form><label><span className="sr-only">Trạng thái</span><select value={filters.status} onChange={e => filters.update({ status: e.target.value })}><option value="">Tất cả trạng thái</option>{mode === 'members' ? <><option value="active">Hoạt động</option><option value="locked">Đã khóa</option></> : <><option value="submitted">Đã nộp</option><option value="expired">Hết giờ</option><option value="in_progress">Đang làm</option></>}</select></label><label><span className="sr-only">Sắp xếp</span><select value={filters.sort} onChange={e => filters.update({ sort: e.target.value })}><option value="recent">Hoạt động gần nhất</option><option value="score">Điểm cao nhất</option><option value="name">Tên A → Z</option></select></label><button className="admin-text-button" onClick={filters.reset}>Đặt lại</button></div>{filters.memberId ? <div className="admin-filter-chip">Lọc theo thành viên: {filters.memberId}<button onClick={() => filters.update({ memberId: '' })} aria-label="Bỏ lọc thành viên">×</button></div> : null}</>
}

function Metrics({ mode, data }: { mode: Mode; data: MembersPage | AttemptsPage | null }) {
  const summary = data?.summary
  const values = mode === 'members' ? [
    ['Tổng thành viên', (summary as MembersPage['summary'] | undefined)?.total, 'Toàn bộ tài khoản'],
    ['Được phép truy cập', (summary as MembersPage['summary'] | undefined)?.active, 'Tài khoản đang hoạt động'],
    ['Chưa có bài kết thúc', (summary as MembersPage['summary'] | undefined)?.withoutAttempts, 'Có thể cần hướng dẫn bắt đầu'],
    ['Tài khoản đã khóa', (summary as MembersPage['summary'] | undefined)?.locked, 'Trạng thái do server xác nhận'],
  ] : [
    ['Tổng lượt làm', (summary as AttemptsPage['summary'] | undefined)?.total, 'Bài làm gắn với tài khoản'],
    ['Lượt đã kết thúc', (summary as AttemptsPage['summary'] | undefined)?.completed, 'Đã nộp hoặc hết thời gian'],
    ['Điểm trung bình / 10', summary ? scoreLabel((summary as AttemptsPage['summary']).averageScore) : undefined, 'Chỉ tính lượt đã kết thúc'],
    ['Lượt đang làm', (summary as AttemptsPage['summary'] | undefined)?.inProgress, 'Chưa hiển thị điểm và đáp án'],
  ]
  return <section className="admin-metrics" aria-label="Tổng quan toàn hệ thống">{values.map(([label, value, note]) => <article key={String(label)}><span>{label}</span><strong>{typeof value === 'number' ? value.toLocaleString('vi-VN') : value ?? '—'}</strong><small>{note}</small></article>)}</section>
}

function AdminContent({ mode }: { mode: Mode }) {
  if (mode === 'activity') return <AuditPage />
  if (mode === 'feedback') return <FeedbackAdminPage />
  return <Listing mode={mode} />
}

function Listing({ mode }: { mode: 'members' | 'results' }) {
  const filters = useListFilters(mode)
  const load = useCallback((signal: AbortSignal) => mode === 'members' ? adminApi.members(filters.query, signal) : adminApi.attempts(filters.query, signal), [mode, filters.query])
  const { data, error, retry } = useAdminQuery<MembersPage | AttemptsPage>(`${mode}:${filters.query}`, load)
  const [selection, setSelection] = useState<Selection>(null), [notice, setNotice] = useState('')
  const navigate = useNavigate()
  useEffect(() => {
    if (data && data.total > 0 && filters.offset >= data.total) filters.page(Math.floor((data.total - 1) / LIMIT) * LIMIT)
  }, [data, filters.offset]) // URL correction only when the current page no longer exists.
  const selectMember = (id: string) => setSelection({ kind: 'member', id })
  const selectAttempt = (id: string) => setSelection({ kind: 'attempt', id })
  function exportPage() {
    if (!data) return
    const rows = mode === 'members' ? [['Mã', 'Tên', 'Email', 'Trạng thái', 'Bài kết thúc', 'Điểm TB'], ...(data as MembersPage).items.map(u => [u.id, u.name, u.email, u.status, u.completedCount, u.averageScore])] : [['Mã bài', 'Mã thành viên', 'Thành viên', 'Đề', 'Trạng thái', 'Điểm'], ...(data as AttemptsPage).items.map(a => [a.id, a.user.id, a.user.name, a.exam.title, a.status, a.status === 'in_progress' ? '' : a.score])]
    downloadCsv(rows, `testtap-${mode}-trang-${filters.offset / LIMIT + 1}.csv`)
    setNotice(`Đã xuất ${data.items.length} dòng của trang hiện tại.`)
  }
  return <><PageHeading eyebrow="THÀNH VIÊN & HỌC TẬP" title={titles[mode][0]} description={titles[mode][1]} action={<button className="button button-secondary" disabled={!data?.items.length} onClick={exportPage}><ArrowDownToLine size={16} />Xuất CSV trang này</button>} /><Metrics mode={mode} data={data} />
    {mode === 'members' ? <section className="admin-insight"><ArrowUpRight size={25} /><div><strong>Lịch sử và trạng thái tài khoản ở cùng một nơi</strong><p>Chọn thành viên để xem tiến bộ, lịch sử bài làm và quản lý tài khoản.</p></div></section> : null}
    {notice ? <p role="status" className="admin-notice">{notice}</p> : null}
    <section className="admin-panel" aria-labelledby="admin-list-title"><div className="admin-panel-heading"><h2 id="admin-list-title">{mode === 'members' ? 'Danh sách thành viên' : 'Tất cả bài làm'}</h2>{data ? <span className="tag">{data.total} kết quả</span> : null}</div><Filters mode={mode} filters={filters} /><p className="admin-caption">Điểm trung bình chỉ tính bài đã kết thúc. Các chỉ số tổng quan không đổi theo bộ lọc.</p><QueryState data={data?.items ?? null} error={error} retry={retry} empty="Chưa có dữ liệu phù hợp. Thử tìm kiếm khác hoặc đặt lại bộ lọc.">{data ? mode === 'members' ? <MembersList items={(data as MembersPage).items} select={selectMember} /> : <AttemptsList items={(data as AttemptsPage).items} select={selectAttempt} member={selectMember} /> : null}</QueryState>{data ? <Pagination offset={filters.offset} limit={LIMIT} total={data.total} change={filters.page} /> : null}</section><PrivacyNote />
    {selection?.kind === 'member' ? <MemberProfile key={selection.id} id={selection.id} close={() => setSelection(null)} attempt={selectAttempt} allAttempts={id => navigate(`/admin/results?memberId=${encodeURIComponent(id)}`)} changed={() => { retry(); setNotice('Trạng thái tài khoản đã được server xác nhận. Nhật ký sẽ được cập nhật từ server.') }} /> : selection?.kind === 'attempt' ? <AttemptReview key={selection.id} id={selection.id} close={() => setSelection(null)} member={selectMember} /> : null}
  </>
}

function MembersList({ items, select }: { items: Member[]; select: (id: string) => void }) {
  return <><div className="admin-table-wrap"><table><caption className="sr-only">Danh sách thành viên</caption><thead><tr>{['Thành viên', 'Trạng thái', 'Bài kết thúc', 'Điểm TB / 10', 'Hoạt động gần nhất', 'Thao tác'].map(t => <th key={t} scope="col">{t}</th>)}</tr></thead><tbody>{items.map(u => <tr key={u.id}><td><Identity user={u} />{u.role === 'admin' ? <span className="admin-role">Quản trị viên</span> : null}</td><td><Status value={u.status} /></td><td>{u.completedCount}</td><td className="admin-score">{scoreLabel(u.averageScore)}</td><td>{dateLabel(u.lastActiveAt)}<small>{u.id}</small></td><td><button className="admin-text-button" onClick={() => select(u.id)} aria-label={`Xem hồ sơ ${u.name}`}>Xem hồ sơ ↗</button></td></tr>)}</tbody></table></div><div className="admin-mobile-cards">{items.map(u => <article key={u.id}><Identity user={u} /><div className="admin-card-row"><Status value={u.status} /><span>{u.completedCount} bài · <strong>{scoreLabel(u.averageScore)}</strong> / 10</span></div><small>{u.id} · {dateLabel(u.lastActiveAt)}</small><button className="admin-text-button" onClick={() => select(u.id)}>Xem hồ sơ {u.name} ↗</button></article>)}</div></>
}

function AttemptsList({ items, select, member }: { items: AdminAttempt[]; select: (id: string) => void; member?: (id: string) => void }) {
  const userCell = (a: AdminAttempt) => member ? <button className="admin-member-link" onClick={() => member(a.user.id)} aria-label={`Xem hồ sơ ${a.user.name}`}><Identity user={a.user} /></button> : <Identity user={a.user} />
  return <><div className="admin-table-wrap"><table><caption className="sr-only">Danh sách kết quả bài làm</caption><thead><tr>{['Thành viên', 'Bài làm', 'Trạng thái', 'Điểm / 10', 'Thời gian', 'Thao tác'].map(t => <th key={t} scope="col">{t}</th>)}</tr></thead><tbody>{items.map(a => <tr key={a.id}><td>{userCell(a)}</td><td><strong>{a.exam.title}</strong><small>{a.exam.subject} · v{a.exam.version} · {a.id}</small></td><td><Status value={a.status} /></td><td className="admin-score">{a.status === 'in_progress' ? '—' : scoreLabel(a.score)}</td><td>{dateLabel(a.submittedAt ?? a.startedAt)}</td><td><button className="admin-text-button" onClick={() => select(a.id)} aria-label={`Xem bài ${a.id}`}>Xem bài ↗</button></td></tr>)}</tbody></table></div><div className="admin-mobile-cards">{items.map(a => <article key={a.id}>{userCell(a)}<h3>{a.exam.title}</h3><div className="admin-card-row"><Status value={a.status} /><strong className="admin-score">{a.status === 'in_progress' ? '—' : `${scoreLabel(a.score)} / 10`}</strong></div><small>{a.id} · {dateLabel(a.submittedAt ?? a.startedAt)}</small><button className="admin-text-button" onClick={() => select(a.id)}>Xem bài {a.id} ↗</button></article>)}</div></>
}

function MemberProfile({ id, close, attempt, allAttempts, changed }: { id: string; close: () => void; attempt: (id: string) => void; allAttempts: (id: string) => void; changed: () => void }) {
  const { user } = useAuth()
  const load = useCallback((signal: AbortSignal) => adminApi.member(id, signal), [id])
  const { data, error, retry } = useAdminQuery(id, load)
  const [managing, setManaging] = useState(false)
  const u = data?.member
  const done = data?.recentAttempts.filter(a => a.status !== 'in_progress').slice().reverse() ?? []
  return <AdminDialog title="Hồ sơ thành viên" close={close}>{error ? <AdminFailure error={error} retry={retry} /> : !u ? <Loading /> : <><div className="admin-profile-heading"><Identity user={u} /><Status value={u.status} /></div><p className="admin-caption">{u.id} · {u.role === 'admin' ? 'Quản trị viên' : 'Thành viên'} · {u.joinedAt ? `Tham gia ${dateLabel(u.joinedAt)}` : 'Ngày tham gia chưa được ghi nhận'}</p><DetailMetrics values={[[u.completedCount, 'Bài đã kết thúc'], [scoreLabel(u.averageScore), 'Điểm trung bình /10'], [scoreLabel(u.bestScore), 'Điểm cao nhất /10']]} /><section className="admin-detail-section"><h3>Điểm các bài gần đây · thang 10</h3>{done.length ? <div className="admin-chart" role="img" aria-label={done.map(a => `${a.exam.title}: ${scoreLabel(a.score)} điểm`).join('; ')}>{done.map(a => <div key={a.id}><span>{scoreLabel(a.score)}</span><div style={{ height: `${Math.max(0, Math.min(a.score ?? 0, 10)) * 10}px` }} /><small>{a.submittedAt ? new Date(a.submittedAt).toLocaleDateString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' }) : '—'}</small></div>)}</div> : <p className="muted">Chưa có bài đã kết thúc để hiển thị tiến bộ.</p>}</section><section className="admin-detail-section"><div className="admin-section-heading"><h3>Bài làm gần đây</h3><button className="admin-text-button" onClick={() => allAttempts(u.id)}>Xem tất cả ↗</button></div>{data!.recentAttempts.length ? data!.recentAttempts.map(a => <div className="admin-recent-attempt" key={a.id}><div><strong>{a.exam.title}</strong><small>{a.id} · {dateLabel(a.submittedAt ?? a.startedAt)}</small></div><Status value={a.status} /><span className="admin-score">{a.status === 'in_progress' ? '—' : scoreLabel(a.score)}</span><button className="admin-text-button" onClick={() => attempt(a.id)} aria-label={`Xem bài ${a.id}`}>Xem bài ↗</button></div>) : <p className="muted">Thành viên chưa có lượt làm bài.</p>}</section><section className="admin-management"><div><h3>Quản lý tài khoản</h3><p>{u.role === 'admin' || u.id === user?.id ? 'Quyền quản trị được quản lý phía server. Không khóa tài khoản admin hoặc tài khoản của bạn tại đây.' : 'Thao tác cần lý do và chỉ hoàn tất sau khi server xác nhận.'}</p></div><button className="button button-secondary" disabled={u.role === 'admin' || u.id === user?.id} onClick={() => setManaging(true)}>{u.status === 'locked' ? 'Mở khóa tài khoản' : 'Khóa tài khoản'}</button></section>{managing ? <ChangeStatus member={u} close={() => setManaging(false)} saved={() => { setManaging(false); retry(); changed() }} /> : null}</>}</AdminDialog>
}

function DetailMetrics({ values }: { values: [ReactNode, string][] }) {
  return <div className="admin-detail-metrics">{values.map(([value, label]) => <div key={label}><small>{label}</small><strong>{value}</strong></div>)}</div>
}

function ChangeStatus({ member, close, saved }: { member: Member; close: () => void; saved: () => void }) {
  const [reason, setReason] = useState(''), [busy, setBusy] = useState(false), [error, setError] = useState('')
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => controller.current?.abort(), [])
  const locking = member.status === 'active'
  async function submit(e: FormEvent) {
    e.preventDefault()
    if (busy || reason.trim().length < 10) return
    const active = new AbortController(); controller.current = active; setBusy(true); setError('')
    try {
      const result = await adminApi.status(member, reason.trim(), active.signal)
      if (!active.signal.aborted) {
        if (result.member.id !== member.id || result.member.status !== (locking ? 'locked' : 'active')) throw new Error('Server chưa xác nhận trạng thái mới. Vui lòng tải lại hồ sơ để đối chiếu.')
        saved()
      }
    } catch (error) {
      if (!active.signal.aborted) setError(error instanceof ApiError && error.status === 409 ? 'Trạng thái tài khoản đã thay đổi. Đóng hộp thoại và mở lại hồ sơ trước khi thử tiếp.' : error instanceof Error ? error.message : 'Không thể cập nhật tài khoản.')
    } finally { if (!active.signal.aborted) setBusy(false) }
  }
  return <AdminDialog title={locking ? 'Khóa tài khoản?' : 'Mở khóa tài khoản?'} close={close}><form onSubmit={submit}><p>{member.name} · {member.id}</p><p className="muted admin-caption">{locking ? 'Tài khoản sẽ bị hạn chế theo chính sách của server.' : 'Thành viên có thể sử dụng lại tài khoản khi server xác nhận mở khóa.'}</p><label className="admin-reason">Lý do thao tác<textarea required minLength={10} maxLength={500} rows={4} value={reason} disabled={busy} onChange={e => setReason(e.target.value)} placeholder="Nhập lý do để lưu vào nhật ký…" /></label><small className="muted">Tối thiểu 10 ký tự, không tính khoảng trắng ở hai đầu.</small>{error ? <p className="inline-error" role="alert">{error}</p> : null}<p className="admin-caption">Nếu đóng khi đang gửi, thao tác vẫn có thể đã được server xử lý. Mở lại hồ sơ để đối chiếu trước khi gửi tiếp.</p><div className="modal-actions"><button className="button button-secondary" type="button" onClick={close}>Đóng</button><button className={`button ${locking ? 'button-danger' : 'button-primary'}`} type="submit" disabled={busy || reason.trim().length < 10}>{busy ? 'Đang cập nhật…' : locking ? 'Xác nhận khóa' : 'Xác nhận mở khóa'}</button></div></form></AdminDialog>
}

function AttemptReview({ id, close, member }: { id: string; close: () => void; member: (id: string) => void }) {
  const load = useCallback((signal: AbortSignal) => adminApi.attempt(id, signal), [id])
  const { data, error, retry } = useAdminQuery(id, load)
  const [filter, setFilter] = useState('all')
  const a = data?.attempt, result = a?.status !== 'in_progress' ? data?.result : null
  const questions = result?.questions.filter(q => filter === 'all' || filter === 'wrong' && q.chosenOption !== null && !(q.correctOptions ?? [q.correctOption]).includes(q.chosenOption) || filter === 'blank' && q.chosenOption === null) ?? []
  return <AdminDialog title="Chi tiết bài làm" close={close}>{error ? <AdminFailure error={error} retry={retry} /> : !a ? <Loading /> : <><button className="admin-text-button" onClick={() => member(a.user.id)}>← Hồ sơ {a.user.name}</button><h3 className="admin-attempt-title">{a.exam.title}</h3><p className="admin-caption">{a.id} · {a.exam.subject} · Phiên bản {a.exam.version} · {dateLabel(a.submittedAt ?? a.startedAt)}</p><Status value={a.status} />{a.status === 'in_progress' ? <div className="empty-state"><h3>Bài làm chưa kết thúc</h3><p>Điểm, đáp án và lời giải chỉ hiển thị sau khi server chốt bài.</p></div> : !result || result.id !== a.id ? <p className="inline-error" role="alert">Chưa lấy được bản kết quả tương ứng. Vui lòng thử lại sau.</p> : <><p className="admin-caption">{practiceLabel(result.practice, result.questions.length)}</p><DetailMetrics values={[[scoreLabel(a.score), 'Điểm / 10'], [a.elapsedSeconds === null ? '—' : `${Math.floor(a.elapsedSeconds / 60)} phút ${a.elapsedSeconds % 60} giây`, 'Thời gian làm'], [result.questions.length, 'Tổng số câu']]} /><div className="admin-distribution"><div><strong>{result.correct}</strong>Đúng</div><div><strong>{result.incorrect}</strong>Sai</div><div><strong>{result.unanswered}</strong>Bỏ trống</div></div><section className="admin-detail-section"><h3>Đối chiếu câu trả lời</h3><label className="admin-review-filter">Hiển thị <select value={filter} onChange={e => setFilter(e.target.value)}><option value="all">Tất cả câu</option><option value="wrong">Câu sai</option><option value="blank">Câu bỏ trống</option></select></label>{questions.length ? questions.map(q => <details className="admin-question" key={q.id}><summary><strong>Câu {result.questions.findIndex(item => item.id === q.id) + 1}</strong><span className={`admin-status ${(q.isCorrect ?? (q.correctOptions ?? [q.correctOption]).includes(q.chosenOption ?? '')) ? 'good' : q.chosenOption ? 'bad' : 'neutral'}`}>{(q.isCorrect ?? (q.correctOptions ?? [q.correctOption]).includes(q.chosenOption ?? '')) ? '✓ Đúng' : q.chosenOption ? '✕ Sai' : '— Bỏ trống'}</span></summary><div><h4>{q.stem}</h4><div className="admin-review-options">{q.options.map((o, optionIndex) => <p key={o.id} className={(q.correctOptions ?? [q.correctOption]).includes(o.id) ? 'correct' : o.id === q.chosenOption ? 'incorrect' : ''}><b>{optionLabel(optionIndex)}.</b> {o.text}{(q.correctOptions ?? [q.correctOption]).includes(o.id) ? ' · Đáp án đúng' : o.id === q.chosenOption ? ' · Thành viên chọn' : ''}</p>)}</div><p><strong>Thành viên chọn:</strong> {q.chosenOption === null ? 'Chưa trả lời' : optionLabel(q.options.findIndex(option => option.id === q.chosenOption))}</p><p><strong>Giải thích:</strong> {q.explanation}</p>{q.evidence ? <blockquote>{q.evidence}</blockquote> : null}</div></details>) : <p className="muted">Không có câu thuộc nhóm này.</p>}{result.passage ? <details className="admin-passage"><summary>Đọc ngữ cảnh của bài</summary><p>{result.passage}</p></details> : null}</section></>}<p className="admin-caption">Kết quả chỉ đọc, theo đúng phiên bản đề của lượt làm. Không chỉnh sửa điểm hoặc xóa bài từ màn này.</p></>}</AdminDialog>
}

function AuditPage() {
  const filters = useListFilters('activity')
  const load = useCallback((signal: AbortSignal) => adminApi.audit(filters.query, signal), [filters.query])
  const { data, error, retry } = useAdminQuery(filters.query, load)
  return <><PageHeading eyebrow="QUẢN TRỊ CÓ TRÁCH NHIỆM" title={titles.activity[0]} description={titles.activity[1]} /><section className="admin-panel" aria-labelledby="audit-title"><div className="admin-panel-heading"><h2 id="audit-title">Hoạt động quản trị</h2><button className="admin-text-button" onClick={retry}>Làm mới</button></div><QueryState data={data?.items ?? null} error={error} retry={retry} empty="Chưa ghi nhận thay đổi tài khoản trong nhật ký.">{data?.items.map(entry => <article className="admin-audit-entry" key={entry.id}><Activity size={20} /><div><p><strong>{entry.actor.name}</strong> {entry.action === 'lock_user' ? 'đã khóa' : 'đã mở khóa'} tài khoản <strong>{entry.target.name}</strong></p><small>{dateLabel(entry.createdAt)} · {entry.target.id}</small><p className="muted">Lý do: {entry.reason}</p></div></article>)}</QueryState>{data ? <Pagination offset={filters.offset} total={data.total} limit={LIMIT} change={filters.page} /> : null}</section><PrivacyNote /></>
}

const CRITERION_LABELS = Object.fromEntries(FEEDBACK_CRITERIA.map(item => [item.id, item.label]))

function FeedbackAdminPage() {
  const [params, setParams] = useSearchParams()
  const rawOffset = Number(params.get('offset') ?? 0)
  const offset = Number.isSafeInteger(rawOffset) && rawOffset >= 0 && rawOffset <= 1_000_000 ? Math.floor(rawOffset / LIMIT) * LIMIT : 0
  const ratingFilter = ['1', '2', '3', '4', '5'].includes(params.get('rating') ?? '') ? params.get('rating')! : ''
  const query = new URLSearchParams({ offset: String(offset), limit: String(LIMIT), ...(ratingFilter ? { rating: ratingFilter } : {}) }).toString()
  const load = useCallback((signal: AbortSignal) => adminApi.feedback(query, signal), [query])
  const { data, error, retry } = useAdminQuery(`feedback:${query}`, load)

  function update(values: Record<string, string>) {
    const next = new URLSearchParams(params)
    next.set('offset', '0')
    Object.entries(values).forEach(([key, value]) => { if (value) next.set(key, value); else next.delete(key) })
    setParams(next)
  }

  const summary = data?.summary
  return <>
    <PageHeading eyebrow="PHẢN HỒI NGƯỜI HỌC" title={titles.feedback[0]} description={titles.feedback[1]} />
    <section className="admin-metrics" aria-label="Tổng quan đánh giá">
      {[
        ['Tổng đánh giá', summary?.total, 'Toàn bộ phản hồi đã gửi'],
        ['Điểm sao trung bình', summary?.averageRating !== null && summary?.averageRating !== undefined ? `${summary.averageRating.toLocaleString('vi-VN')} / 5` : '—', 'Tính trên tất cả lượt gửi'],
        ['Có email liên hệ', summary?.withEmail, 'Người học để lại email tùy chọn'],
        ['Đánh giá 1–3 sao', summary?.lowRating, 'Cần ưu tiên xem và cải thiện'],
      ].map(([label, value, note]) => <article key={String(label)}><span>{label}</span><strong>{typeof value === 'number' ? value.toLocaleString('vi-VN') : value ?? '—'}</strong><small>{note}</small></article>)}
    </section>
    <section className="admin-panel" aria-labelledby="admin-feedback-title">
      <div className="admin-panel-heading">
        <h2 id="admin-feedback-title">Danh sách đánh giá</h2>
        <div className="admin-feedback-controls">
          <label><span className="sr-only">Lọc theo số sao</span><select value={ratingFilter} onChange={e => update({ rating: e.target.value })}><option value="">Tất cả mức sao</option><option value="5">5 sao</option><option value="4">4 sao</option><option value="3">3 sao</option><option value="2">2 sao</option><option value="1">1 sao</option></select></label>
          <button className="admin-text-button" onClick={retry}>Làm mới</button>
        </div>
      </div>
      <QueryState data={data?.items ?? null} error={error} retry={retry} empty="Chưa có đánh giá nào được gửi.">
        <div className="admin-feedback-list">
          {data?.items.map(item => {
            const entries = Object.entries(item.criteriaComments ?? {}).filter(([, text]) => Boolean(text))
            return <article className="admin-feedback-card" key={item.id}>
              <div className="admin-feedback-card-head">
                <div>
                  <span className={`admin-rating-pill${item.rating <= 3 ? ' is-low' : ''}`}><Star size={14} fill="currentColor" aria-hidden="true" />{item.rating} / 5 sao</span>
                  <strong>{item.examTitle}</strong>
                </div>
                <small>{dateLabel(item.createdAt)}</small>
              </div>
              <div className="admin-feedback-meta">
                <span>{item.user ? `${item.user.name} (${item.user.email})` : 'Khách không đăng nhập'}</span>
                {item.email ? <span>· Email liên hệ: <strong>{item.email}</strong></span> : null}
              </div>
              {entries.length > 0 ? <ul className="admin-feedback-comments">{entries.map(([key, text]) => <li key={key}><strong>{CRITERION_LABELS[key] ?? key}:</strong> {text}</li>)}</ul> : null}
              {item.comment ? <p className="admin-feedback-note">{item.comment}</p> : null}
              {entries.length === 0 && !item.comment ? <p className="muted admin-feedback-empty">Người học chỉ gửi đánh giá sao, không kèm nhận xét.</p> : null}
            </article>
          })}
        </div>
      </QueryState>
      {data ? <Pagination offset={offset} limit={LIMIT} total={data.total} change={next => update({ offset: String(next) })} /> : null}
    </section>
    <PrivacyNote />
  </>
}
