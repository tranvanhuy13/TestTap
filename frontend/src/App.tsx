import { lazy, Suspense, useEffect, useState } from 'react'
import { Link, Route, Routes, useLocation, useNavigate, useParams } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'
import { Header, Loading, Modal } from './components/UI'
import { AccountMenu } from './components/AccountMenu'
import { AuthProvider, LoginPage, LoginPanel, RequireAccount, RequireAdmin, useAuth } from './lib/auth'
import { accountDestination, selectedNavigation } from './lib/navigation'
import { Library, ExamDetail } from './pages/Library'
import { ExamPage } from './pages/Exam'
import { ResultsPage } from './pages/Results'
import { HistoryPage, ProgressPage } from './pages/History'
import { StudyModePage } from './features/study-mode/StudyModePage'

const AdminArea = lazy(() => import('./features/admin/AdminArea'))

function DetailRoute() { const { id = '' } = useParams(); return <ExamDetail id={id} /> }
function AttemptRoute() { const { id = '' } = useParams(); return <ExamPage id={id} /> }
function ResultRoute() { const { id = '' } = useParams(); return <ResultsPage id={id} /> }
function StudyRoute() { const { id = '' } = useParams(); return <StudyModePage id={id} /> }
function RouteFocus() {
  const { pathname } = useLocation()
  useEffect(() => { window.scrollTo(0, 0); document.title = `${pathname.startsWith('/admin/crawl') ? 'Crawl dữ liệu' : pathname.startsWith('/admin') ? 'Quản trị' : pathname.startsWith('/attempts') ? 'Đang làm bài' : pathname.startsWith('/study') ? 'Luyện từng câu' : pathname.startsWith('/results') ? 'Kết quả & lời giải' : pathname === '/history' ? 'Lịch sử' : pathname === '/progress' ? 'Tiến bộ' : pathname === '/login' ? 'Đăng ký / Đăng nhập' : 'Thư viện đề'} — TestTap` }, [pathname])
  return null
}
export default function App() { return <AuthProvider><Application /></AuthProvider> }
function Application() {
  const { user, logout } = useAuth()
  const [logoutError, setLogoutError] = useState(''), [signingOut, setSigningOut] = useState(false)
  const location = useLocation()
  const navigate = useNavigate()
  const accountReturnTo = accountDestination(selectedNavigation(location.pathname, location.search))
  async function signOut() {
    setSigningOut(true); setLogoutError('')
    try { await logout() } catch (error) { setLogoutError((error as Error).message); setSigningOut(false) }
  }
  const [accountOpen, setAccountOpen] = useState(false)
  useEffect(() => {
    const expired = () => setAccountOpen(true)
    window.addEventListener('testtap:unauthorized', expired)
    return () => window.removeEventListener('testtap:unauthorized', expired)
  }, [])
  return <><RouteFocus /><Header onAccount={() => setAccountOpen(true)} accountName={user?.name} isAdmin={user?.role === 'admin'} /><Routes key={user?.id ?? 'guest'}>
    <Route path="/" element={<Library />} /><Route path="/exams/:id" element={<DetailRoute />} /><Route path="/attempts/:id" element={<AttemptRoute />} /><Route path="/study/:id" element={<StudyRoute />} /><Route path="/results/:id" element={<ResultRoute />} /><Route path="/login" element={<LoginPage />} /><Route path="/history" element={<RequireAccount><HistoryPage /></RequireAccount>} /><Route path="/progress" element={<RequireAccount><ProgressPage /></RequireAccount>} />
    <Route path="/admin/*" element={<RequireAdmin><Suspense fallback={<main id="main"><Loading /></main>}><AdminArea /></Suspense></RequireAdmin>} />
    <Route path="*" element={<main id="main" className="empty-state"><h1>Trang này chưa có ở đây</h1><p>Quay lại thư viện để chọn bài luyện tập.</p><Link className="button button-primary" to="/">Về thư viện đề<ArrowRight size={16} /></Link></main>} />
    </Routes><footer className="site-footer"><Link className="footer-brand" to="/">TestTap</Link><p>Một bài ngắn. Một bước tiến.</p><span>Luyện tập không cần tài khoản</span></footer>
    {accountOpen || new URLSearchParams(location.search).get('auth') === 'failed' ? <Modal title={user ? 'Tài khoản của bạn' : 'Đăng ký / Đăng nhập'} onClose={() => { setAccountOpen(false); if (location.search.includes('auth=failed')) navigate(location.pathname, { replace: true }) }}>
      {user ? <><AccountMenu user={user} close={() => setAccountOpen(false)} />{location.pathname.startsWith('/attempts/') ? <p className="notice">Nếu đăng xuất, bạn cần đăng nhập lại để tiếp tục bài tài khoản. Thời gian làm bài vẫn chạy.</p> : null}{logoutError ? <p role="alert" className="inline-error">{logoutError}</p> : null}<button className="button account-menu-logout full-width" disabled={signingOut} onClick={() => void signOut()}>{signingOut ? 'Đang đăng xuất…' : 'Đăng xuất'}</button></> : <LoginPanel returnTo={accountReturnTo} onClose={() => setAccountOpen(false)} />}
    </Modal> : null}
  </>
}
