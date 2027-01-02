import test from 'node:test'
import assert from 'node:assert/strict'
import handler, { backendUrl } from '../api/proxy.mjs'

test('fixed HTTPS origin preserves API path and query', () => {
  assert.equal(backendUrl('https://api.example.com', 'exams', { path: 'exams', year: '2026' }).href,
    'https://api.example.com/api/exams?year=2026')
})
test('admin, traversal, encoded path and insecure upstream are rejected', () => {
  for (const path of ['admin/unknown', 'admin/users-evil', 'admin/crawl-evil', 'crawl-page/extra', '../admin', 'exams/../admin', 'exams/%2e%2e', '//evil.test']) {
    assert.throws(() => backendUrl('https://api.example.com', path))
  }
  for (const origin of ['http://api.example.com', 'https://user:pass@api.example.com', 'https://api.example.com/subpath']) {
    assert.throws(() => backendUrl(origin, 'exams'))
  }
})
test('missing backend fails visibly with 503 and no caching', async () => {
  const old = process.env.TESTTAP_API_ORIGIN
  delete process.env.TESTTAP_API_ORIGIN
  const result = { headers: {}, setHeader(k,v) { this.headers[k]=v }, status(s) { this.code=s; return this }, json(v) { this.body=v } }
  try {
    await handler({}, result)
    assert.equal(result.code, 503)
    assert.equal(result.headers['Cache-Control'], 'private, no-store')
  } finally { if (old !== undefined) process.env.TESTTAP_API_ORIGIN = old }
})

test('parsed request body and opaque session cookies survive the proxy', async () => {
  const oldOrigin = process.env.TESTTAP_API_ORIGIN
  const oldFetch = globalThis.fetch
  process.env.TESTTAP_API_ORIGIN = 'https://api.example.com'
  const res = { headers: {}, setHeader(k,v) { this.headers[k]=v }, status(s) { this.code=s; return this }, send(v) { this.body=v } }
  globalThis.fetch = async (url, init) => {
    assert.equal(url.pathname, '/api/attempts')
    assert.equal(init.body.toString(), '{"exam_id":"fixture"}')
    assert.equal(init.headers.cookie, 'testtap_auth=fixture')
    assert.equal(init.redirect, 'manual')
    return new Response('{}', {status:201,headers:{'set-cookie':'testtap_guest=fixture; HttpOnly; Secure; SameSite=Lax'}})
  }
  try {
    await handler({method:'POST',query:{path:'attempts'},body:{exam_id:'fixture'},headers:{cookie:'testtap_auth=fixture','content-type':'application/json'}},res)
    assert.equal(res.code,201)
    assert.match(res.headers['Set-Cookie'][0], /HttpOnly; Secure/)
  } finally {
    globalThis.fetch = oldFetch
    if (oldOrigin === undefined) delete process.env.TESTTAP_API_ORIGIN
    else process.env.TESTTAP_API_ORIGIN = oldOrigin
  }
})


test('only crawl page and crawl API are forwarded, with private responses', () => {
  assert.equal(backendUrl('https://api.example.com', 'crawl-page').pathname, '/admin/crawl')
  assert.equal(backendUrl('https://api.example.com', 'admin/crawl/jobs').pathname, '/api/admin/crawl/jobs')
  for (const route of ['admin', 'admin/members', 'admin/crawl/../users', 'admin/crawl/%2e%2e/users']) {
    assert.throws(() => backendUrl('https://api.example.com', route))
  }
})

test("embedded workspace uses the protected crawl API",()=>{assert.equal(backendUrl("https://api.example.com","admin/crawl/workspace").pathname,"/api/admin/crawl/workspace")})

test('management API is explicitly allowlisted without allowing arbitrary admin paths', () => {
  for (const path of ['admin/users', 'admin/users/qa-123', 'admin/users/qa-123/status', 'admin/attempts', 'admin/attempts/qa-123', 'admin/audit', 'admin/feedback']) assert.equal(backendUrl('https://api.example.com', path).pathname, '/api/' + path)
  for (const path of ['admin/users/qa/role', 'admin/users/qa/status/extra', 'admin/audit/extra', 'admin/feedback/extra', 'admin/attempts/qa/delete']) assert.throws(() => backendUrl('https://api.example.com', path))
})

test('feedback API allows only /feedback, /feedback/eligibility and /feedback/dismiss', () => {
  assert.equal(backendUrl('https://api.example.com', 'feedback').pathname, '/api/feedback')
  assert.equal(backendUrl('https://api.example.com', 'feedback/eligibility', { attemptId: 'a1' }).href,
    'https://api.example.com/api/feedback/eligibility?attemptId=a1')
  assert.equal(backendUrl('https://api.example.com', 'feedback/dismiss').pathname, '/api/feedback/dismiss')
  for (const path of ['feedback/other', 'feedback/dismiss/extra', 'feedback/../admin']) {
    assert.throws(() => backendUrl('https://api.example.com', path))
  }
})

test('streamlined crawl async routes are allowlisted and timeout returns 504', async () => {
  for (const path of [
    'admin/crawl/supported-urls',
    'admin/crawl/analyze-url',
    'admin/crawl/analyze-sessions',
    'admin/crawl/analyze-sessions/abc123/chunks',
    'admin/crawl/analyze-sessions/abc123/start',
    'admin/crawl/analyze-tasks/abc123',
    'admin/crawl/publish',
  ]) {
    assert.equal(backendUrl('https://api.example.com', path).pathname, '/api/' + path)
  }
  const oldOrigin = process.env.TESTTAP_API_ORIGIN
  const oldFetch = globalThis.fetch
  process.env.TESTTAP_API_ORIGIN = 'https://api.example.com'
  const res = { headers: {}, setHeader(k, v) { this.headers[k] = v }, status(s) { this.code = s; return this }, json(v) { this.body = v } }
  globalThis.fetch = async () => { const err = new Error('timed out'); err.name = 'TimeoutError'; throw err }
  try {
    await handler({ method: 'GET', query: { path: 'admin/crawl/supported-urls' }, headers: {} }, res)
    assert.equal(res.code, 504)
    assert.match(res.body.detail, /quá lâu/)
  } finally {
    globalThis.fetch = oldFetch
    if (oldOrigin === undefined) delete process.env.TESTTAP_API_ORIGIN
    else process.env.TESTTAP_API_ORIGIN = oldOrigin
  }
})

test('multi-subject metadata and content-addressed asset routes are allowlisted with SVG security headers', async () => {
  const validSha = 'a'.repeat(64)
  assert.equal(backendUrl('https://api.example.com', 'meta/subjects').pathname, '/api/meta/subjects')
  assert.equal(backendUrl('https://api.example.com', `assets/${validSha}`).pathname, `/api/assets/${validSha}`)
  for (const bad of ['meta/other', 'assets/short', `assets/${'A'.repeat(64)}`, `assets/${validSha}/extra`, 'assets/../admin']) {
    assert.throws(() => backendUrl('https://api.example.com', bad))
  }
  const oldOrigin = process.env.TESTTAP_API_ORIGIN
  const oldFetch = globalThis.fetch
  process.env.TESTTAP_API_ORIGIN = 'https://api.example.com'
  const res = { headers: {}, setHeader(k, v) { this.headers[k] = v }, status(s) { this.code = s; return this }, send(v) { this.body = v } }
  globalThis.fetch = async () => new Response('<svg/>', {
    status: 200,
    headers: {
      'content-type': 'image/svg+xml',
      'content-security-policy': "default-src 'none'; sandbox",
      'x-content-type-options': 'nosniff',
      'cache-control': 'public, max-age=31536000, immutable',
    },
  })
  try {
    await handler({ method: 'GET', query: { path: `assets/${validSha}` }, headers: {} }, res)
    assert.equal(res.code, 200)
    assert.equal(res.headers['content-type'], 'image/svg+xml')
    assert.equal(res.headers['content-security-policy'], "default-src 'none'; sandbox")
    assert.equal(res.headers['x-content-type-options'], 'nosniff')
    assert.equal(res.headers['Cache-Control'], 'public, max-age=31536000, immutable')
  } finally {
    globalThis.fetch = oldFetch
    if (oldOrigin === undefined) delete process.env.TESTTAP_API_ORIGIN
    else process.env.TESTTAP_API_ORIGIN = oldOrigin
  }
})

test('question-reports API allows only /question-reports and admin/question-reports', () => {
  assert.equal(backendUrl('https://api.example.com', 'question-reports').pathname, '/api/question-reports')
  assert.equal(backendUrl('https://api.example.com', 'admin/question-reports', { status: 'open' }).href,
    'https://api.example.com/api/admin/question-reports?status=open')
  assert.equal(backendUrl('https://api.example.com', 'admin/question-reports/rep-123').pathname, '/api/admin/question-reports/rep-123')
  for (const bad of ['question-reports/extra', 'admin/question-reports/rep-123/extra', 'question-reports/../admin']) {
    assert.throws(() => backendUrl('https://api.example.com', bad))
  }
})

test('study-sessions API allows only create, get, and single-question check routes', () => {
  assert.equal(backendUrl('https://api.example.com', 'study-sessions').pathname, '/api/study-sessions')
  assert.equal(backendUrl('https://api.example.com', 'study-sessions/sess-123').pathname, '/api/study-sessions/sess-123')
  assert.equal(backendUrl('https://api.example.com', 'study-sessions/sess-123/check').pathname, '/api/study-sessions/sess-123/check')
  for (const bad of ['study-sessions/sess-123/other', 'study-sessions/sess-123/check/extra', 'study-sessions/../admin']) {
    assert.throws(() => backendUrl('https://api.example.com', bad))
  }
})
