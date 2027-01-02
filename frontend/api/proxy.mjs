// Same-origin API gateway. Backend enforces ownership and scores attempts.
export function backendUrl(origin, path, query = {}) {
  const base = new URL(origin)
  if (base.protocol !== 'https:' || base.username || base.password || base.pathname !== '/' || base.search || base.hash) {
    throw new Error('HTTPS API origin required')
  }
  const parts = Array.isArray(path) ? path : [path]
  const route = parts.join('/')
  const crawlPage = route === 'crawl-page'
  const crawlApi = /^admin\/crawl(?:\/[^?#\\]*)?$/.test(route)
  const managementApi = /^admin\/(?:users(?:\/[a-zA-Z0-9-]+(?:\/status)?)?|attempts(?:\/[a-zA-Z0-9-]+)?|audit|feedback|question-reports(?:\/[a-zA-Z0-9-]+)?)$/.test(route)
  const feedbackApi = /^feedback(?:\/(?:dismiss|eligibility))?$/.test(route)
  const questionReportApi = route === 'question-reports'
  const metaApi = route === 'meta/subjects'
  const assetApi = /^assets\/[a-f0-9]{64}$/.test(route)
  const studySessionsApi = /^study-sessions(?:\/[a-zA-Z0-9-]+(?:\/check)?)?$/.test(route)
  if ((!crawlPage && !crawlApi && !managementApi && !feedbackApi && !questionReportApi && !metaApi && !assetApi && !studySessionsApi && !/^(exams|attempts|auth|me|health)(\/[^?#\\]*)?$/.test(route))
      || route.split('/').some(x => x === '.' || x === '..' || /%|\x00/.test(x))) {
    throw new Error('Unsupported public API route')
  }
  const url = new URL(crawlPage ? '/admin/crawl' : '/api/' + route, base)
  for (const [key, value] of Object.entries(query)) {
    if (key === 'path') continue
    for (const item of Array.isArray(value) ? value : [value]) url.searchParams.append(key, String(item))
  }
  return url
}

export default async function handler(req, res) {
  res.setHeader('Cache-Control', 'private, no-store')
  if (!process.env.TESTTAP_API_ORIGIN) {
    return res.status(503).json({ detail: 'API đang được chuẩn bị triển khai.' })
  }
  let target
  try { target = backendUrl(process.env.TESTTAP_API_ORIGIN, req.query.path, req.query) }
  catch { return res.status(404).json({ detail: 'Không tìm thấy API.' }) }
  if (!['GET', 'POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS', 'HEAD'].includes(req.method)) {
    return res.status(405).end()
  }
  try {
    const chunks = []
    let size = 0
    if (!['GET', 'HEAD'].includes(req.method)) {
      if (req.body !== undefined) {
        chunks.push(Buffer.isBuffer(req.body) ? req.body : Buffer.from(
          typeof req.body === 'string' ? req.body : JSON.stringify(req.body)))
        size = chunks[0].length
      } else {
        for await (const chunk of req) {
          size += chunk.length
          if (size > 1048576) return res.status(413).end()
          chunks.push(chunk)
        }
      }
      if (size > 1048576) return res.status(413).end()
    }
    const headers = {}
    for (const name of ['accept', 'content-type', 'cookie', 'origin']) {
      if (req.headers[name]) headers[name] = req.headers[name]
    }
    if (process.env.TESTTAP_GATEWAY_TOKEN) headers['x-testtap-gateway'] = process.env.TESTTAP_GATEWAY_TOKEN
    const upstream = await fetch(target, {
      method: req.method, headers, redirect: 'manual', signal: AbortSignal.timeout(25000),
      body: ['GET', 'HEAD'].includes(req.method) ? undefined : Buffer.concat(chunks),
    })
    for (const name of ['content-type', 'location', 'retry-after', 'content-security-policy', 'x-content-type-options']) {
      if (upstream.headers.has(name)) res.setHeader(name, upstream.headers.get(name))
    }
    if (target.pathname.startsWith('/api/assets/') && upstream.status === 200 && upstream.headers.has('cache-control')) {
      res.setHeader('Cache-Control', upstream.headers.get('cache-control'))
    }
    const cookies = upstream.headers.getSetCookie()
    if (cookies.length) res.setHeader('Set-Cookie', cookies)
    res.status(upstream.status).send(Buffer.from(await upstream.arrayBuffer()))
  } catch (error) {
    if (error && (error.name === 'TimeoutError' || error.name === 'AbortError')) {
      return res.status(504).json({ detail: 'API phản hồi quá lâu. Vui lòng thử lại sau.' })
    }
    res.status(502).json({ detail: 'Chưa kết nối được API. Vui lòng thử lại sau.' })
  }
}
