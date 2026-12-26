import { useEffect, useId, useRef } from 'react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { AlertCircle, ChevronLeft, ChevronRight, ShieldCheck, X } from 'lucide-react'
import { ApiError } from '../../lib/api'
import { EmptyState, Loading } from '../../components/UI'
import type { AdminAttempt, Member } from './types'

export const dateLabel = (value: string | null) => value ? new Date(value).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', dateStyle: 'short', timeStyle: 'short' }) : 'Chưa có hoạt động'
export const scoreLabel = (value: number | null) => value === null ? '—' : value.toLocaleString('vi-VN', { maximumFractionDigits: 2 })
export function Identity({ user }: { user: Pick<Member, 'name' | 'email'> }) {
  return <div className="admin-identity"><span className="admin-avatar" aria-hidden="true">{user.name.split(' ').filter(Boolean).slice(-2).map(s => s[0]).join('')}</span><div><strong>{user.name}</strong><small>{user.email}</small></div></div>
}
export function Status({ value }: { value: Member['status'] | AdminAttempt['status'] }) {
  const labels = { active: ['good', '● Hoạt động'], locked: ['bad', '⊘ Đã khóa'], submitted: ['good', '✓ Đã nộp'], expired: ['neutral', '◷ Hết giờ'], in_progress: ['warn', '◷ Đang làm'] }
  const [tone, text] = labels[value] ?? ['neutral', 'Chưa xác định']
  return <span className={`admin-status ${tone}`}>{text}</span>
}
export function AdminDialog({ title, children, close }: { title: string; children: ReactNode; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null), id = useId()
  useEffect(() => { const dialog = ref.current; dialog?.showModal(); return () => dialog?.close() }, [])
  return <dialog ref={ref} className="admin-dialog" aria-labelledby={id} onCancel={e => { e.preventDefault(); close() }} onClick={e => {
    if (e.target === ref.current) { const r = ref.current.getBoundingClientRect(); if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) close() }
  }}><div className="admin-dialog-heading"><h2 id={id}>{title}</h2><button className="icon-button" onClick={close} aria-label="Đóng"><X size={20} /></button></div>{children}</dialog>
}
export function AdminFailure({ error, retry }: { error: unknown; retry: () => void }) {
  const status = error instanceof ApiError ? error.status : 0
  const title = status === 403 ? 'Bạn chưa có quyền truy cập dữ liệu này' : status === 401 ? 'Phiên đăng nhập đã hết hạn' : status === 404 || status === 501 ? 'Chức năng quản trị chưa khả dụng' : 'Không tải được dữ liệu quản trị'
  const message = status === 404 || status === 501 ? 'Dịch vụ quản lý thành viên và kết quả chưa được kết nối. Vui lòng thử lại sau.' : status === 403 ? 'Quyền quản trị có thể đã thay đổi. Liên hệ người phụ trách để được hỗ trợ.' : error instanceof Error ? error.message : 'Kiểm tra kết nối rồi thử lại.'
  return <div className="empty-state" role="alert"><AlertCircle size={30} /><h2>{title}</h2><p>{message}</p>{status !== 403 && status !== 401 ? <button className="button button-primary" onClick={retry}>Thử lại</button> : <Link className="button button-secondary" to="/">Về thư viện đề</Link>}</div>
}
export function QueryState({ data, error, retry, empty, children }: { data: unknown[] | null; error: unknown; retry: () => void; empty: string; children: ReactNode }) {
  if (error) return <AdminFailure error={error} retry={retry} />
  if (!data) return <Loading message="Đang tải dữ liệu quản trị…" />
  if (!data.length) return <EmptyState title="Chưa có kết quả" description={empty} />
  return children
}
export function Pagination({ offset, total, limit, change }: { offset: number; total: number; limit: number; change: (offset: number) => void }) {
  return <div className="admin-pagination"><span role="status">{total ? `${offset + 1}–${Math.min(offset + limit, total)} / ${total} kết quả` : '0 kết quả'}</span><div><button className="button button-secondary" aria-label="Trang trước" disabled={offset === 0} onClick={() => change(Math.max(0, offset - limit))}><ChevronLeft size={16} /></button><span>Trang {Math.floor(offset / limit) + 1} / {Math.max(1, Math.ceil(total / limit))}</span><button className="button button-secondary" aria-label="Trang sau" disabled={offset + limit >= total} onClick={() => change(offset + limit)}><ChevronRight size={16} /></button></div></div>
}
export function PrivacyNote() { return <p className="admin-privacy"><ShieldCheck size={15} aria-hidden="true" />Dữ liệu chỉ dành cho quản trị viên được cấp quyền. Thời gian theo UTC+7.</p> }
