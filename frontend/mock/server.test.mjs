import test from 'node:test'
import assert from 'node:assert/strict'
import { createMockServer } from './server.mjs'
import { exams } from './fixtures.mjs'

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

test('quick mock contract selects proportional questions, preserves shuffled IDs, grades and validates subset', async t => {
  const base = exams.find(exam => exam.category === 'grammar')
  const exam = { ...base, id: 'quick-fixture', durationSeconds: 3000, questionCount: 40,
    questions: Array.from({ length: 40 }, (_, index) => ({ ...base.questions[index % base.questions.length], id: `q${index + 1}` })) }
  const server = createMockServer({ catalog: [exam] })
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
  t.after(() => new Promise(resolve => { server.closeAllConnections(); server.close(resolve) }))
  const baseUrl = `http://127.0.0.1:${server.address().port}/api`
  let cookie
  async function call(path, method = 'GET', body) {
    const response = await fetch(baseUrl + path, { method, headers: { 'Content-Type': 'application/json', ...(cookie ? { Cookie: cookie } : {}) }, body: body ? JSON.stringify(body) : undefined })
    cookie ??= response.headers.get('set-cookie')?.split(';')[0]
    return { status: response.status, body: await response.json() }
  }
  const detail = (await call('/exams/quick-fixture')).body
  assert.deepEqual(detail.practiceOptions.map(option => option.questionCount), [8, 12, 16, 24])
  for (const [durationMinutes, count] of [[10, 8], [15, 12], [20, 16], [30, 24]]) {
    const start = await call('/attempts', 'POST', { examId: exam.id, mode: 'quick', durationMinutes, shuffleQuestions: true, shuffleOptions: true, expectedVersion: 1 })
    assert.equal(start.status, 201)
    assert.equal(start.body.questions.length, count)
    assert.equal(new Date(start.body.endsAt) - new Date(start.body.startedAt), durationMinutes * 60000)
    assert.equal(new Set(start.body.questions.map(question => question.id)).size, count)
    assert.deepEqual((await call(`/attempts/${start.body.id}`)).body.questions, start.body.questions)
    assert.equal(JSON.stringify(start.body).includes('correctOption'), false)
    const excluded = exam.questions.find(question => !start.body.questions.some(selected => selected.id === question.id))
    assert.equal((await call(`/attempts/${start.body.id}/answers`, 'PUT', { questionId: excluded.id, optionId: excluded.correctOption })).status, 400)
    for (const question of start.body.questions) {
      const original = exam.questions.find(original => original.id === question.id)
      assert.deepEqual([...question.options.map(option => option.id)].sort(), [...original.options.map(option => option.id)].sort())
      assert.equal((await call(`/attempts/${start.body.id}/answers`, 'PUT', { questionId: question.id, optionId: original.correctOption })).status, 200)
    }
    const submitted = await call(`/attempts/${start.body.id}/submit`, 'POST')
    assert.equal(submitted.body.correct, count)
    assert.equal(submitted.body.score, 10)
    assert.deepEqual(submitted.body.questions.map(question => question.options), start.body.questions.map(question => question.options))
    assert.deepEqual((await call(`/attempts/${start.body.id}/submit`, 'POST')).body, submitted.body)
  }
  assert.equal((await call('/attempts', 'POST', { examId: exam.id, mode: 'quick', durationMinutes: 50 })).status, 422)
  assert.equal((await call('/attempts', 'POST', { examId: exam.id, expectedVersion: 2 })).status, 409)
})
