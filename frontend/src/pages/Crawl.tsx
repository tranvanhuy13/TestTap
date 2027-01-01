import { useEffect, useRef, useState } from 'react'
import { ErrorState, Loading, PageHeading } from '../components/UI'

// Keep the existing crawl/OCR workspace and its server authorization while the
// persistent React shell owns navigation, branding and the account menu.
export default function CrawlPage({ embedded = false }: { embedded?: boolean }) {
  const Container = embedded ? 'section' : 'main'
  const [ready, setReady] = useState(false), [failed, setFailed] = useState(false), [revision, setRevision] = useState(0)
  const [height, setHeight] = useState(600)
  const observer = useRef<ResizeObserver | null>(null)
  useEffect(() => () => observer.current?.disconnect(), [])
  function loaded(frame: HTMLIFrameElement) {
    observer.current?.disconnect()
    const main = frame.contentDocument?.querySelector('main')
    if (!main) { setFailed(true); setReady(false); return }
    const resize = () => setHeight(Math.ceil(main.getBoundingClientRect().height) + 24)
    observer.current = new ResizeObserver(resize)
    observer.current.observe(main)
    resize(); setReady(true)
  }
  return <Container id={embedded ? undefined : "main"} className={embedded ? "crawl-page admin-crawl-content" : "page-container crawl-page"}><PageHeading eyebrow="QUẢN TRỊ / NHẬP ĐỀ NHANH" title="Nhập & xuất bản đề thi đa môn" description="Chọn nguồn chính thống theo môn (Tiếng Anh, Toán, Vật lý, Hóa học, Sinh học, Lịch sử, Địa lý) hoặc tải file Word (.docx), PDF, ảnh đề & bảng đáp án (DOCX/XLSX/PDF) → xem trước → xuất bản ngay." />
    {failed ? <ErrorState message="Chưa tải được công cụ crawl. Vui lòng kiểm tra kết nối và quyền quản trị rồi thử lại." retry={() => { setFailed(false); setReady(false); setRevision(value => value + 1) }} /> : <>
      {!ready ? <Loading message="Đang tải công cụ crawl…" /> : null}
      <iframe key={revision} className="crawl-workspace" title="Công cụ crawl, hàng đợi và OCR" src="/api/admin/crawl/workspace" style={{ height, visibility: ready ? 'visible' : 'hidden' }} onLoad={event => loaded(event.currentTarget)} />
    </>}
  </Container>
}
