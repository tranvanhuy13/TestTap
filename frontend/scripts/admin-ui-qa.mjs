// Explicit loopback-only UI QA. No real auth, database, credentials or upstream calls.
// Run: node scripts/admin-ui-qa.mjs from frontend/. Ctrl+C stops the server.
import { createServer } from 'vite'
import { createAdminFixtures } from '../tests/admin-fixtures.mjs'
import { createMockServer } from '../mock/server.mjs'

const fixtures = createAdminFixtures(), demo = createMockServer()
let role = 'guest', scenario = 'data', writeFailure = false
const crawlJobs = []
function page(items, query) {
  const offset = Math.max(0, Number(query.get('offset')) || 0), limit = Math.max(1, Math.min(100, Number(query.get('limit')) || 8))
  return { items: items.slice(offset, offset + limit), total: items.length, offset, limit }
}
const qa = {
  name: 'testtap-local-admin-qa',
  transformIndexHtml: html => html.replace('<body>', '<body><div style="padding:8px 20px;background:#fff5db;color:#624b17;font:12px system-ui;text-align:center">QA LOCAL · API và tài khoản tổng hợp · Không phải dữ liệu thật</div>'),
  configureServer(server) {
    server.middlewares.use(async (req, res, next) => {
      const url = new URL(req.url, 'http://127.0.0.1:5192'), path = url.pathname, q = url.searchParams
      const send = (code, body) => { res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' }); res.end(JSON.stringify(body)) }
      if (path === '/__qa/control') { if (q.has('role')) role = q.get('role'); if (q.has('scenario')) scenario = q.get('scenario'); if (q.has('writeFailure')) writeFailure = q.get('writeFailure') === 'true'; return send(200, { role, scenario, writeFailure }) }
      if (!path.startsWith('/api/')) return next()
      if (path === '/api/auth/me') return send(200, { user: role === 'guest' ? null : { id: role === 'admin' ? 'TV-0012' : 'TV-0001', name: role === 'admin' ? 'Quản trị viên QA' : 'Thành viên QA', email: `${role}@example.com`, role } })
      if (path === '/api/auth/logout') { role = 'guest'; return send(200, { signedOut: true }) }
      if (!path.startsWith('/api/admin/')) return demo.emit('request', req, res)
      if (role !== 'admin') return send(role === 'guest' ? 401 : 403, { message: 'Không có quyền truy cập API QA.' })
      if (scenario === 'slow') await new Promise(resolve => setTimeout(resolve, q.get('q') === 'Nguyễn' ? 2000 : 300))
      if (scenario === 'unavailable') return send(404, { message: 'API chưa tích hợp.' })
      if (scenario === 'forbidden') return send(403, { message: 'Quyền quản trị đã bị thu hồi.' })
      if (scenario === 'expired') { role = 'guest'; return send(401, { message: 'Phiên đã hết hạn.' }) }
      if (scenario === 'error') return send(503, { message: 'Lỗi kết nối QA tổng hợp.' })
      if (path === '/api/admin/crawl/sources') return send(200, [{ id: 'qa-source', name: 'Nguồn tổng hợp QA', notes: 'Chỉ kiểm tra giao diện local, không tải PDF hoặc chạy worker.' }])
      if (path === '/api/admin/crawl/jobs' && req.method === 'POST') {
        let raw = ''; for await (const chunk of req) raw += chunk
        const body = JSON.parse(raw)
        const job = { id: `qa-job-${crawlJobs.length + 1}`, status: 'queued', config: { name: 'Nguồn tổng hợp QA', ...body }, created_at: new Date().toISOString() }
        crawlJobs.unshift(job)
        return send(202, job)
      }
      if (path === '/api/admin/crawl/jobs') return send(200, scenario === 'empty' ? [] : crawlJobs)
      const userMatch = /^\/api\/admin\/users\/([^/]+)(\/status)?$/.exec(path)
      if (userMatch) {
        const member = fixtures.members.find(u => u.id === decodeURIComponent(userMatch[1]))
        if (!member) return send(404, { message: 'Không có thành viên QA.' })
        if (userMatch[2] && req.method === 'PATCH') {
          if (writeFailure) return send(503, { message: 'Cập nhật chưa thành công. Không thay đổi dữ liệu QA.' })
          let raw = ''; for await (const chunk of req) raw += chunk
          const body = JSON.parse(raw)
          if (member.role === 'admin') return send(403, { message: 'Không được khóa admin.' })
          if (body.expectedStatus !== member.status) return send(409, { message: 'Trạng thái đã thay đổi.' })
          if (!['active', 'locked'].includes(body.status) || body.reason?.trim().length < 10) return send(400, { message: 'Dữ liệu không hợp lệ.' })
          member.status = body.status
          fixtures.audit.push({ id: `audit-${fixtures.audit.length + 1}`, actor: { id: 'TV-0012', name: 'Quản trị viên QA' }, target: { id: member.id, name: member.name }, action: body.status === 'locked' ? 'lock_user' : 'unlock_user', reason: body.reason, createdAt: new Date().toISOString() })
          return send(200, { member })
        }
        return send(200, { member, recentAttempts: fixtures.attempts.filter(a => a.user.id === member.id) })
      }
      const attemptMatch = /^\/api\/admin\/attempts\/([^/]+)$/.exec(path)
      if (attemptMatch) { const attempt = fixtures.attempts.find(a => a.id === decodeURIComponent(attemptMatch[1])); return attempt ? send(200, { attempt, result: fixtures.result(attempt) }) : send(404, { message: 'Không có bài QA.' }) }
      if (path === '/api/admin/audit') return send(200, page(fixtures.audit.slice().reverse(), q))
      const memberList = path === '/api/admin/users', resultList = path === '/api/admin/attempts'
      if (!memberList && !resultList) return send(404, { message: 'Không có API QA này.' })
      const needle = (q.get('q') ?? '').toLocaleLowerCase('vi'), status = q.get('status'), userId = q.get('userId')
      let items = scenario === 'empty' ? [] : (memberList ? fixtures.members : fixtures.attempts).filter(item => {
        const user = memberList ? item : item.user
        return (!status || item.status === status) && (!userId || user.id === userId) && `${user.name} ${user.email} ${user.id} ${item.id} ${item.exam?.title ?? ''}`.toLocaleLowerCase('vi').includes(needle)
      })
      if (q.get('sort') === 'score') items = items.slice().sort((a, b) => (memberList ? b.averageScore ?? -1 : b.score ?? -1) - (memberList ? a.averageScore ?? -1 : a.score ?? -1))
      if (q.get('sort') === 'name') items = items.slice().sort((a, b) => (memberList ? a.name : a.user.name).localeCompare(memberList ? b.name : b.user.name, 'vi'))
      const done = fixtures.attempts.filter(a => a.status !== 'in_progress')
      const summary = memberList ? { total: fixtures.members.length, active: fixtures.members.filter(u => u.status === 'active').length, withoutAttempts: fixtures.members.filter(u => !u.completedCount).length, locked: fixtures.members.filter(u => u.status === 'locked').length } : { total: fixtures.attempts.length, completed: done.length, averageScore: done.reduce((s, a) => s + a.score, 0) / done.length, inProgress: fixtures.attempts.length - done.length }
      return send(200, { ...page(items, q), summary })
    })
  },
}
const server = await createServer({ plugins: [qa], server: { host: '127.0.0.1', port: 5192, strictPort: true } })
await server.listen()
console.log('Synthetic UI QA only: http://127.0.0.1:5192 — starts as guest; no upstream API.')
for (const signal of ['SIGINT', 'SIGTERM']) process.once(signal, async () => { await server.close(); process.exit(0) })
