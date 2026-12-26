import { createContext, useContext, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, Navigate, useLocation, useSearchParams } from 'react-router-dom'
import { api } from './api'
import type { User } from './api'
import { ErrorState, Loading } from '../components/UI'

const AuthContext = createContext<{
  user: User | null; sessionExpired: boolean; loading: boolean; error: string; refresh: () => void; logout: () => Promise<void>
} | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [sessionExpired, setSessionExpired] = useState(false)
  const [loading, setLoading] = useState(true), [error, setError] = useState(''), [revision, setRevision] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setLoading(true); setError('')
    api.me(controller.signal).then(({ user }) => {
      if (!controller.signal.aborted) { setUser(user); if (user) setSessionExpired(false) }
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) { setUser(null); setError(error instanceof Error ? error.message : 'Không thể kiểm tra phiên đăng nhập.') }
    }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [revision])
  useEffect(() => {
    const refresh = () => setRevision(value => value + 1)
    const expired = () => { setUser(null); setSessionExpired(true); refresh() }
    const visible = () => { if (document.visibilityState === 'visible') refresh() }
    window.addEventListener('focus', refresh)
    document.addEventListener('visibilitychange', visible)
    window.addEventListener('testtap:unauthorized', expired)
    return () => { window.removeEventListener('focus', refresh); document.removeEventListener('visibilitychange', visible); window.removeEventListener('testtap:unauthorized', expired) }
  }, [])
  async function logout() {
    await api.logout()
    setUser(null)
    // Reload removes account results and pending requests held by every mounted component.
    window.location.assign('/')
  }
  return <AuthContext.Provider value={{ user, sessionExpired, loading, error, refresh: () => setRevision(value => value + 1), logout }}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const auth = useContext(AuthContext)
  if (!auth) throw new Error('Missing AuthProvider')
  return auth
}

export function RequireAccount({ children }: { children: ReactNode }) {
  const { user, sessionExpired, loading, error, refresh } = useAuth()
  const { pathname } = useLocation()
  if (loading) return <main id="main"><Loading message="Đang kiểm tra đăng nhập…" /></main>
  if (error) return <main id="main"><ErrorState message={error} retry={refresh} /></main>
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(pathname)}${sessionExpired ? '&reason=expired' : ''}`} replace />
  return <div key={user.id}>{children}</div>
}

export function RequireAdmin({ children }: { children: ReactNode }) {
  const { user } = useAuth()
  return <RequireAccount>{user?.role === 'admin' ? children : <main id="main" className="page-container"><section className="empty-state"><h1>Bạn chưa có quyền quản trị</h1><p>Công cụ crawl chỉ dành cho quản trị viên được cấp quyền.</p><Link className="button button-primary" to="/">Về thư viện đề</Link></section></main>}</RequireAccount>
}

export function LoginPanel({ returnTo = '/', onClose }: { returnTo?: string; onClose?: () => void }) {
  const [busy, setBusy] = useState(false), [error, setError] = useState('')
  const { search } = useLocation()
  async function login() {
    setBusy(true); setError('')
    try { const { url } = await api.google(returnTo); window.location.assign(url) }
    catch (error) { setError(error instanceof Error ? error.message : 'Không thể đăng nhập.'); setBusy(false) }
  }
  return <div className="login-panel">{new URLSearchParams(search).get('reason') === 'expired' ? <p className="session-expired-note" role="status">Phiên đăng nhập đã hết hạn. Đăng nhập lại để xem kết quả của bạn.</p> : null}<p className="muted">Đăng ký hoặc đăng nhập bằng Google để lưu lịch sử và theo dõi tiến bộ trên các thiết bị.</p>
    <div className="notice"><strong>Bạn vẫn có thể làm bài ngay.</strong><p>Khách được làm bài và xem kết quả. Lịch sử, thống kê và các chức năng tài khoản yêu cầu đăng nhập.</p></div>
    {error || new URLSearchParams(search).get('auth') === 'failed' ? <p className="inline-error" role="alert">{error || 'Đăng nhập chưa hoàn tất hoặc đã bị hủy. Bạn có thể thử lại.'}</p> : null}
    <button className="button button-secondary full-width google-signin" disabled={busy} onClick={() => void login()}><span aria-hidden="true">G</span>{busy ? 'Đang chuyển đến Google…' : 'Tiếp tục với Google'}</button>
    <Link className="button button-ghost full-width" to="/" onClick={onClose}>Tiếp tục làm bài khách</Link>
    <p className="source-label">Lần đầu tiếp tục với Google sẽ tạo tài khoản TestTap. Bài khách đã làm không tự chuyển vào tài khoản.</p>
  </div>
}

export function LoginPage() {
  const [params] = useSearchParams()
  const next = params.get('next')
  const returnTo = next === '/history' || next === '/progress' || next === '/admin/crawl' ? next : '/'
  const { user, loading } = useAuth()
  if (loading) return <main id="main"><Loading /></main>
  if (user) return <Navigate to={returnTo} replace />
  return <main id="main" className="page-container"><section className="login-card"><p className="eyebrow">TÀI KHOẢN TESTTAP</p><h1>Đăng ký / Đăng nhập</h1><LoginPanel key={returnTo} returnTo={returnTo} /></section></main>
}
