import { useEffect, useRef, useState } from 'react'
import katex from 'katex'
import 'katex/contrib/mhchem'
import 'katex/dist/katex.min.css'
import { ErrorState, Loading, PageHeading } from '../components/UI'

type KatexWindow = Window & {
  __testtapRenderKatex?: (expression: string, displayMode?: boolean) => string
}

function renderCrawlKatex(expression: string, displayMode = false): string {
  return katex.renderToString(expression, {
    displayMode,
    throwOnError: false,
    strict: false,
    trust: false,
  })
}

function collectKatexStyles(): string {
  const rules: string[] = []
  for (const sheet of Array.from(document.styleSheets)) {
    let cssRules: CSSRuleList
    try {
      cssRules = sheet.cssRules
    } catch {
      continue
    }
    const baseHref = sheet.href || window.location.href
    for (const rule of Array.from(cssRules)) {
      const text = rule.cssText
      if (!text.includes('katex') && !text.includes('KaTeX')) continue
      // Rewrite relative font/asset URLs against the stylesheet URL so iframe loads KaTeX fonts cleanly.
      const resolved = text.replace(/url\((['"]?)([^)'"]+)\1\)/g, (match, quote, rawUrl) => {
        if (/^(?:data:|https?:|\/)/i.test(rawUrl)) return match
        try {
          return `url(${quote}${new URL(rawUrl, baseHref).href}${quote})`
        } catch {
          return match
        }
      })
      rules.push(resolved)
    }
  }
  return rules.join('\n')
}

function injectKatexIntoFrame(doc: Document) {
  if (doc.querySelector('style[data-testtap-katex="true"]')) return
  const css = collectKatexStyles()
  if (!css) return
  const style = doc.createElement('style')
  style.setAttribute('data-testtap-katex', 'true')
  style.textContent = css
  doc.head.append(style)
}

// Keep the existing crawl/OCR workspace and its server authorization while the
// persistent React shell owns navigation, branding and the account menu.
export default function CrawlPage({ embedded = false }: { embedded?: boolean }) {
  const Container = embedded ? 'section' : 'main'
  const [ready, setReady] = useState(false), [failed, setFailed] = useState(false), [revision, setRevision] = useState(0)
  const [height, setHeight] = useState(600)
  const observer = useRef<ResizeObserver | null>(null)
  useEffect(() => {
    const win = window as KatexWindow
    win.__testtapRenderKatex = renderCrawlKatex
    return () => {
      observer.current?.disconnect()
      if (win.__testtapRenderKatex === renderCrawlKatex) delete win.__testtapRenderKatex
    }
  }, [])
  function loaded(frame: HTMLIFrameElement) {
    observer.current?.disconnect()
    const doc = frame.contentDocument
    const main = doc?.querySelector('main')
    if (!doc || !main) { setFailed(true); setReady(false); return }
    injectKatexIntoFrame(doc)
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
