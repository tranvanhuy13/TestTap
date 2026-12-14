import test from 'node:test'
import assert from 'node:assert/strict'
import { createMockServer } from './server.mjs'

test('demo API keeps answers private, isolates sessions, rejects invalid picks and makes submission idempotent', async t => {
  let now = Date.now()
  const server = createMockServer({ now: () => now })
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
  t.after(() => new Promise(resolve => { server.closeAllConnections(); server.close(resolve) }))
  const url = `http://127.0.0.1:${server.address().port}/api`
  let cookie = ''
  async function call(path, method = 'GET', body, useCookie = true) {
    const res = await fetch(url + path, { method, headers: { 'Content-Type': 'application/json', ...(useCookie && cookie ? { Cookie: cookie } : {}) }, body: body === undefined ? undefined : JSON.stringify(body) })
    if (useCookie && res.headers.get('set-cookie')) cookie = res.headers.get('set-cookie').split(';')[0]
    return { status: res.status, body: await res.json() }
  }
  const catalog = await call('/exams')
  assert.equal(catalog.status, 200)
  assert.equal(JSON.stringify(catalog.body).includes('correctOption'), false)
  const started = await call('/attempts', 'POST', { examId: 'school-library' })
  const id = started.body.id
  assert.equal(started.status, 201)
  assert.equal(JSON.stringify(started.body).includes('correctOption'), false)
  assert.equal((await call(`/attempts/${id}/result`)).status, 409)
  assert.equal((await call(`/attempts/${id}`, 'GET', undefined, false)).status, 404)
  assert.equal((await call(`/attempts/${id}/answers`, 'PUT', { questionId: 'q1', optionId: 'Z' })).status, 400)
  assert.equal((await call(`/attempts/${id}/answers`, 'PUT', { questionId: 'q1', optionId: 'B' })).status, 200)
  const first = await call(`/attempts/${id}/submit`, 'POST')
  const second = await call(`/attempts/${id}/submit`, 'POST')
  assert.deepEqual(first.body, second.body)
  assert.equal(first.body.correct, 1)
  assert.equal(first.body.unanswered, 9)
  assert.equal((await call(`/attempts/${id}/answers`, 'PUT', { questionId: 'q2', optionId: 'C' })).status, 409)
  const expires = await call('/attempts', 'POST', { examId: 'school-library' })
  now += 901_000
  assert.equal((await call(`/attempts/${expires.body.id}/answers`, 'PUT', { questionId: 'q1', optionId: 'B' })).status, 409)
  const expiredResult = await call(`/attempts/${expires.body.id}/result`)
  assert.equal(expiredResult.status, 200)
  assert.equal(expiredResult.body.correct, 0)
  assert.equal(expiredResult.body.elapsedSeconds, 900)
})
