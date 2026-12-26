import test from 'node:test'
import assert from 'node:assert/strict'
import { adminApi } from '../src/features/admin/api.ts'
import { createAdminFixtures } from './admin-fixtures.mjs'

const signal = () => new AbortController().signal
function response(t, payload, status = 200) {
  const previous = globalThis.fetch
  let captured
  globalThis.fetch = async (url, init) => { captured = { url, init }; return Response.json(payload, { status }) }
  t.after(() => { globalThis.fetch = previous })
  return () => captured
}
test('admin list preserves query, same-origin credentials and disables cache', async t => {
  const f = createAdminFixtures()
  const captured = response(t, { items: f.members.slice(0, 8), total: 24, offset: 0, limit: 8, summary: { total: 24, active: 22, withoutAttempts: 2, locked: 2 } })
  const data = await adminApi.members('q=Nguy%E1%BB%85n&offset=0&limit=8', signal())
  assert.equal(data.items.length, 8)
  assert.match(captured().url, /^\/api\/admin\/users\?q=Nguy/)
  assert.equal(captured().init.credentials, 'same-origin')
  assert.equal(captured().init.cache, 'no-store')
})
test('mismatched member identity is rejected instead of showing another profile', async t => {
  const f = createAdminFixtures()
  response(t, { member: f.members[1], recentAttempts: [] })
  await assert.rejects(adminApi.member(f.members[0].id, signal()), { status: 502 })
})
test('in-progress results with answer material are rejected', async t => {
  const f = createAdminFixtures(), a = f.attempts.find(a => a.status === 'in_progress')
  response(t, { attempt: a, result: { id: a.id, questions: [] } })
  await assert.rejects(adminApi.attempt(a.id, signal()), { status: 502 })
})
test('submitted detail uses the matching result and review questions', async t => {
  const f = createAdminFixtures(), a = f.attempts[0]
  response(t, { attempt: a, result: f.result(a) })
  const detail = await adminApi.attempt(a.id, signal())
  assert.equal(detail.result.questions.length, 40)
  assert.equal(detail.result.correct + detail.result.incorrect + detail.result.unanswered, 40)
})
test('missing summary is a visible contract failure', async t => {
  response(t, { items: [], total: 0, offset: 0, limit: 8, summary: {} })
  await assert.rejects(adminApi.members('', signal()), { status: 502 })
})
test('status writes use the server member status as a concurrency precondition', async t => {
  const f = createAdminFixtures(), member = f.members[0]
  const captured = response(t, { member: { ...member, status: 'locked' } })
  await adminApi.status(member, 'Lý do tổng hợp cho QA', signal())
  assert.equal(captured().init.method, 'PATCH')
  assert.deepEqual(JSON.parse(captured().init.body), { status: 'locked', expectedStatus: 'active', reason: 'Lý do tổng hợp cho QA' })
})
test('permission and unavailable responses preserve status for the FE error state', async t => {
  response(t, { message: 'Không được phép' }, 403)
  await assert.rejects(adminApi.audit('', signal()), { status: 403 })
})
