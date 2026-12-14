import { useEffect, useState } from 'react'
import { Link, Route, Routes, useLocation, useParams } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'
import { Header, Modal } from './components/UI'
import { HistoryProvider } from './lib/history'
import { Library, ExamDetail } from './pages/Library'
import { ExamPage } from './pages/Exam'
import { ResultsPage } from './pages/Results'
import { HistoryPage, ProgressPage } from './pages/History'

function DetailRoute() { const { id = '' } = useParams(); return <ExamDetail id={id} /> }
function AttemptRoute() { const { id = '' } = useParams(); return <ExamPage id={id} /> }
function ResultRoute() { const { id = '' } = useParams(); return <ResultsPage id={id} /> }
function RouteFocus() {
  const { pathname } = useLocation()
  useEffect(() => { window.scrollTo(0, 0); document.title = `${pathname.startsWith('/attempts') ? 'Đang làm bài' : pathname.startsWith('/results') ? 'Kết quả & lời giải' : pathname === '/history' ? 'Lịch sử' : pathname === '/progress' ? 'Tiến bộ' : 'Thư viện đề'} — TestTap` }, [pathname])
  return null
}
export default function App() {
  const [accountOpen, setAccountOpen] = useState(false)
  return <HistoryProvider><RouteFocus /><Header onAccount={() => setAccountOpen(true)} /><Routes>
    <Route path="/" element={<Library />} /><Route path="/exams/:id" element={<DetailRoute />} /><Route path="/attempts/:id" element={<AttemptRoute />} /><Route path="/results/:id" element={<ResultRoute />} /><Route path="/history" element={<HistoryPage />} /><Route path="/progress" element={<ProgressPage />} />
    <Route path="*" element={<main id="main" className="empty-state"><h1>Trang này chưa có ở đây</h1><p>Quay lại thư viện để chọn bài luyện tập.</p><Link className="button button-primary" to="/">Về thư viện đề<ArrowRight size={16} /></Link></main>} />
    </Routes><footer className="site-footer"><Link className="footer-brand" to="/">TestTap</Link><p>Một bài ngắn. Một bước tiến.</p><span>Frontend demo · React + TypeScript</span></footer>
    {accountOpen ? <Modal title="Đăng nhập sẽ sớm được kết nối" onClose={() => setAccountOpen(false)}><p className="muted">Đây là bản frontend thử nghiệm. Google OAuth và tài khoản cá nhân chưa kết nối với backend Python.</p><div className="notice"><strong>Bạn vẫn có thể làm bài ngay.</strong><p>Sau khi nộp, chọn “Lưu kết quả” để lưu bản demo trên trình duyệt này.</p></div><button className="button button-primary full-width" onClick={() => setAccountOpen(false)}>Tiếp tục luyện tập</button><Link className="button button-secondary full-width" to="/history" onClick={() => setAccountOpen(false)}>Xem lịch sử cục bộ</Link></Modal> : null}
  </HistoryProvider>
}
