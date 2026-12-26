import { test } from 'node:test'
import assert from 'node:assert/strict'
import { isOngoing, isPopular, isRecent } from '../src/features/exam-discovery/model.ts'

const exam = { id: 'fixture', title: 'Đề minh họa', category: 'reading', description: '', questionCount: 10, durationSeconds: 900, source: 'Tự biên soạn' }
const period = { period: 'day', timezone: 'Asia/Ho_Chi_Minh', periodStart: '2026-12-24T17:00:00Z', periodEnd: '2026-12-25T17:00:00Z', generatedAt: '2026-12-25T07:30:00Z', items: [{ exam, attemptCount: 32 }] }
test('popular data must match the selected period and Vietnam calendar boundaries', () => {
  assert.equal(isPopular(period, 'day'), true)
  assert.equal(isPopular(period, 'week'), false)
  assert.equal(isPopular({ ...period, timezone: 'UTC' }, 'day'), false)
  assert.equal(isPopular({ ...period, periodStart: null }, 'day'), false)
  assert.equal(isPopular({ ...period, periodEnd: period.periodStart }, 'day'), false)
  assert.equal(isPopular({ ...period, period: 'all', periodStart: null, periodEnd: null }, 'all'), true)
})
test('empty is valid; malformed, duplicate and nonpositive counts are not treated as empty', () => {
  assert.equal(isPopular({ ...period, items: [] }, 'day'), true)
  for (const attemptCount of [-1, 0, 1.2, NaN, '32', Number.MAX_SAFE_INTEGER + 1]) {
    assert.equal(isPopular({ ...period, items: [{ exam, attemptCount }] }, 'day'), false)
  }
  assert.equal(isPopular({ ...period, items: [...period.items, ...period.items] }, 'day'), false)
  assert.equal(isPopular({ ...period, items: [{ exam: { id: 'partial' }, attemptCount: 1 }] }, 'day'), false)
})
test('recent items require valid timestamps, unique exams and usable exam summaries', () => {
  const row = { exam, lastViewedAt: '2026-12-25T07:30:00Z' }
  assert.equal(isRecent({ items: [row] }), true)
  assert.equal(isRecent({ items: [] }), true)
  assert.equal(isRecent({ items: [row, row] }), false)
  assert.equal(isRecent({ items: [{ ...row, lastViewedAt: 'not a date' }] }), false)
  assert.equal(isRecent({ items: [{ ...row, exam: { ...exam, durationSeconds: -1 } }] }), false)
})
test('ongoing progress cannot exceed question count and requires server time and unique attempts', () => {
  const row = { id: 'attempt', exam, answeredCount: 3, questionCount: 10, endsAt: '2026-12-25T08:00:00Z' }
  const data = { serverNow: '2026-12-25T07:30:00Z', items: [row] }
  assert.equal(isOngoing(data), true)
  assert.equal(isOngoing({ ...data, serverNow: undefined }), false)
  assert.equal(isOngoing({ ...data, items: [row, row] }), false)
  assert.equal(isOngoing({ ...data, items: [{ ...row, answeredCount: 11 }] }), false)
  assert.equal(isOngoing({ ...data, items: [{ ...row, questionCount: 0 }] }), false)
})
