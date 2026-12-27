import { ChevronRight, History, ShieldCheck, TrendingUp } from 'lucide-react'
import { Link, useLocation } from 'react-router-dom'
import type { User } from '../lib/api'

export function AccountMenu({ user, close }: { user: User; close: () => void }) {
  const { pathname } = useLocation()
  const entries = [
    { to: '/history', label: 'Lịch sử làm bài', description: 'Xem lại các bài đã hoàn thành', Icon: History },
    { to: '/progress', label: 'Tiến bộ của tôi', description: 'Theo dõi quá trình luyện tập', Icon: TrendingUp },
    ...(user.role === 'admin' ? [{ to: '/admin/members', label: 'Quản trị', description: 'Thành viên, kết quả và crawl dữ liệu', Icon: ShieldCheck }] : []),
  ]
  return <div className="account-menu"><div className="account-menu-profile"><span className="account-menu-avatar" aria-hidden="true">{user.name.split(' ').filter(Boolean).slice(-2).map(s => s[0]).join('')}</span><div><strong>{user.name}</strong><p>{user.email}</p><small>{user.role === 'admin' ? 'Quản trị viên' : 'Thành viên'}</small></div></div><nav aria-label="Chức năng tài khoản">{entries.map(({ to, label, description, Icon }) => { const selected = to.startsWith('/admin/') ? pathname.startsWith('/admin/') : pathname === to; return <Link key={to} to={to} onClick={close} className={selected ? 'selected' : undefined} aria-current={selected ? 'page' : undefined}><span className="account-menu-icon"><Icon size={20} aria-hidden="true" /></span><span><strong>{label}</strong><small>{description}</small></span><ChevronRight size={17} aria-hidden="true" /></Link> })}</nav></div>
}
