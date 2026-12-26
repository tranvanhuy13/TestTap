// Explicit loopback-only UI fixtures. Never imported by the application or production build.
import { createServer } from 'node:http'
import { createServer as createVite } from 'vite'
import { createMockServer } from '../mock/server.mjs'
import { exams, publicExam } from '../mock/fixtures.mjs'

let scenario = 'guest'
let status = 'data'
const demo = createMockServer()
const started = Date.now()
const seed = publicExam(exams[0])
const summaries = exams.map(publicExam)
const backend = createServer(async (req, res) => {
  const url = new URL(req.url, 'http://127.0.0.1')
  const send = (code, value) => { res.writeHead(code, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' }); res.end(JSON.stringify(value)) }
  if (url.pathname === '/__qa__/scenario') {
    scenario = url.searchParams.get('user') === 'account' ? 'account' : 'guest'
    status = url.searchParams.get('status') ?? 'data'
    return send(200, { scenario, status })
  }
  if (url.pathname === '/api/auth/me') return send(200, { user: scenario === 'account' ? { id: 'qa-only', name: 'Học viên QA', email: 'qa@example.invalid', role: 'user' } : null })
  const discovery = url.pathname === '/api/exams/popular' || url.pathname.startsWith('/api/me/')
  if (!discovery) return demo.emit('request', req, res)
  if (status === 'loading') await new Promise(resolve => setTimeout(resolve, 1800))
  if (status === 'error') return send(503, { message: 'Lỗi kết nối minh họa. Vui lòng thử lại.' })
  if (status === 'unavailable') return send(404, { message: 'API chưa triển khai.' })
  if (url.pathname.startsWith('/api/me/') && scenario !== 'account') return send(401, { message: 'Cần đăng nhập.' })
  if (url.pathname === '/api/exams/popular') {
    const period = url.searchParams.get('period') ?? 'day'
    // A deliberately slower day response exercises switching tabs while requests are pending.
    await new Promise(resolve => setTimeout(resolve, period === 'day' ? 350 : 20))
    const offset = period === 'day' ? 0 : period === 'week' ? 2 : 1
    return send(200, { period, timezone: 'Asia/Ho_Chi_Minh', periodStart: period === 'all' ? null : '2026-12-24T17:00:00Z', periodEnd: period === 'all' ? null : '2026-12-25T17:00:00Z', generatedAt: new Date().toISOString(), items: status === 'empty' ? [] : Array.from({ length: 5 }, (_, i) => ({ exam: summaries[(i + offset) % summaries.length], attemptCount: (period === 'day' ? 128 : period === 'week' ? 842 : 12480) - i * 20 })) })
  }
  if (url.pathname === '/api/me/recent-exams' && req.method === 'GET') return send(200, { items: status === 'empty' ? [] : summaries.slice(0, 4).map((exam, i) => ({ exam, lastViewedAt: new Date(started - i * 3600000).toISOString() })) })
  if (url.pathname.startsWith('/api/me/recent-exams/') && req.method === 'POST') return send(200, { saved: true })
  if (url.pathname === '/api/me/in-progress-attempts') return send(200, { serverNow: new Date().toISOString(), items: status === 'empty' ? [] : [{ id: 'qa-ongoing', exam: seed, answeredCount: 3, questionCount: seed.questionCount, endsAt: new Date(started + 1800000).toISOString() }, { id: 'qa-expired', exam: summaries[1], answeredCount: 1, questionCount: summaries[1].questionCount, endsAt: new Date(started - 1000).toISOString() }] })
  return send(404, { message: 'Không có fixture.' })
})
await new Promise(resolve => backend.listen(0, '127.0.0.1', resolve))
const target = `http://127.0.0.1:${backend.address().port}`
const vite = await createVite({ server: { host: '127.0.0.1', port: 5188, strictPort: true, proxy: { '/api': { target }, '/__qa__': { target } } } })
await vite.listen()
console.log('Explicit synthetic UI fixtures: http://127.0.0.1:5188 (no Google, MySQL or production data).')
for (const signal of ['SIGINT', 'SIGTERM']) process.once(signal, async () => { await vite.close(); backend.close(); demo.close(); process.exit(0) })
