import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'
import { AlertCircle, ArrowRight, BookOpen, Check, Clock3, FileText, X } from 'lucide-react'
import { Link, useLocation } from 'react-router-dom'
import { ExamPreview } from '../features/exam-discovery/ExamPreview'
import type { Exam } from '../types'
import { categoryLabel } from '../lib/api'
import { formatExamSource, getCardDescription } from '../lib/library'
import { isNavigationSelected } from '../lib/navigation'
import { examFormatLabel, subjectLabel, subjectTheme } from '../lib/subjects'

export function Header({ onAccount, accountName, isAdmin = false }: { onAccount: () => void; accountName?: string; isAdmin?: boolean }) {
  const { pathname, search } = useLocation()
  const tabs = [{ to: '/', label: 'Thư viện đề' }, { to: '/history', label: 'Lịch sử' }, { to: '/progress', label: 'Tiến bộ' }, ...(isAdmin ? [{ to: '/admin/members', label: 'Quản trị' }] : [])]
  return <><a className="skip-link" href="#main">Đến nội dung chính</a><header className="site-header"><div className="header-inner">
    <Link className="brand" to="/" aria-label="TestTap — Thư viện đề"><BookOpen size={27} strokeWidth={2.2} aria-hidden="true" />TestTap<span className="brand-dot" /></Link>
    <nav className={`main-nav${isAdmin ? ' main-nav-admin' : ''}`} aria-label="Điều hướng chính">{tabs.map(tab => { const active = isNavigationSelected(tab.to.startsWith('/admin/') ? '/admin' : tab.to, pathname, search); return <Link key={tab.to} to={tab.to} className={active ? 'active' : undefined} aria-current={active ? 'page' : undefined}>{tab.label}</Link> })}</nav>
    <div className="header-actions"><span className="demo-badge">Bản thử nghiệm</span><button className="button button-secondary" onClick={onAccount}>{accountName || 'Đăng nhập'}</button></div>
  </div></header></>
}
export function PageHeading({ eyebrow, title, description, action }: { eyebrow?: string; title: string; description?: string; action?: ReactNode }) {
  return <div className="page-heading"><div>{eyebrow ? <p className="eyebrow">{eyebrow}</p> : null}<h1>{title}</h1>{description ? <p className="muted heading-description">{description}</p> : null}</div>{action}</div>
}
export function ExamCard({ exam, onStart, busy }: { exam: Exam; onStart: (exam: Exam) => void; busy: boolean }) {
  const description = getCardDescription(exam)
  const sourceLabel = formatExamSource(exam.source)
  return <article className="exam-card" data-subject={subjectTheme(exam.subject)}><ExamPreview category={exam.category} subject={exam.subject} /><div className="exam-card-body"><div className="card-top"><div className="card-tags"><span className="tag subject-tag">{subjectLabel(exam.subject)}</span><span className="tag">{categoryLabel(exam.category)}</span></div><span className="card-level">{examFormatLabel(exam.examFormat, exam.durationSeconds)}</span></div>
    <Link className="exam-title" to={`/exams/${exam.id}`}><h2>{exam.title}</h2></Link>{description ? <p className="card-description">{description}</p> : null}
    <div className="exam-meta"><span><FileText size={15} aria-hidden="true" />{exam.questionCount} câu</span><span><Clock3 size={15} aria-hidden="true" />{exam.durationSeconds / 60} phút</span>{exam.hasFigures ? <span className="meta-pill">Có hình vẽ</span> : null}{exam.hasReferenceSheet ? <span className="meta-pill">Có hằng số</span> : null}</div>
    <p className="solution-label"><Check size={14} aria-hidden="true" />Có lời giải chi tiết</p>
    <button className="button button-primary full-width" disabled={busy} onClick={() => onStart(exam)}>{busy ? 'Đang mở bài…' : 'Làm bài ngay'}<ArrowRight size={16} aria-hidden="true" /></button>
    <div className="card-quick-slot">{exam.durationSeconds > 600 ? <Link className="card-quick-link" to={`/exams/${exam.id}?practice=quick`}>Luyện nhanh theo thời gian<Clock3 size={14} aria-hidden="true" /></Link> : null}</div>
    <span className="source-label" title={exam.source || undefined}>{sourceLabel || '\u00A0'}</span></div></article>
}
export function Loading({ message = 'Đang tải nội dung…' }: { message?: string }) { return <div className="loading-state" role="status"><span className="spinner" />{message}</div> }
export function ErrorState({ message, retry }: { message: string; retry?: () => void }) {
  return <div className="empty-state error-state" role="alert"><AlertCircle size={30} aria-hidden="true" /><h2>Chưa tải được nội dung</h2><p>{message}</p>{retry ? <button className="button button-primary" onClick={retry}>Thử lại</button> : <Link className="button button-primary" to="/">Về thư viện đề</Link>}</div>
}
export function EmptyState({ title, description, action }: { title: string; description: string; action?: ReactNode }) {
  return <div className="empty-state"><div className="empty-icon"><BookOpen size={29} aria-hidden="true" /></div><h2>{title}</h2><p>{description}</p>{action}</div>
}
export function Modal({ title, children, onClose }: { title: string; children: ReactNode; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => { const dialog = ref.current; dialog?.showModal(); return () => dialog?.close() }, [])
  return <dialog className="modal" ref={ref} aria-labelledby="dialog-title" onCancel={event => { event.preventDefault(); onClose() }} onClick={event => { if (event.target === ref.current) onClose() }}>
    <div className="modal-heading"><h2 id="dialog-title">{title}</h2><button className="icon-button" aria-label="Đóng" onClick={onClose}><X size={21} /></button></div>{children}
  </dialog>
}
export function DemoNote() { return <p className="demo-note"><span className="status-dot" />Bạn có thể làm bài không cần đăng nhập. Đăng nhập để sử dụng lịch sử và thống kê cá nhân.</p> }
