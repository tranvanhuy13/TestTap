import assert from 'node:assert/strict'
import test from 'node:test'

import { submitQuestionReport } from '../src/features/question-report/api.ts'
import {
  QUESTION_REPORT_MAX_DETAIL,
  QUESTION_REPORT_REASONS,
  cleanReportDetail,
  formatReportModalTitle,
  isQuestionReported,
  isValidReportReason,
  markQuestionReported,
  validateReportDetail,
} from '../src/features/question-report/model.ts'

function mockFetch(t, payload, status = 201) {
  const previous = globalThis.fetch
  let captured = null
  globalThis.fetch = async (url, init) => {
    captured = { url, init }
    return Response.json(payload, { status })
  }
  t.after(() => {
    globalThis.fetch = previous
  })
  return () => captured
}

test('QUESTION_REPORT_REASONS exposes all 5 backend-aligned reasons with Vietnamese labels', () => {
  assert.deepEqual(
    QUESTION_REPORT_REASONS.map(option => option.id),
    ['wrong_answer', 'typo_or_formula', 'unclear_explanation', 'broken_image', 'other'],
  )
  for (const option of QUESTION_REPORT_REASONS) {
    assert.ok(option.label.length > 0)
    assert.ok(option.description.length > 0)
    assert.equal(isValidReportReason(option.id), true)
  }
  assert.equal(isValidReportReason('unknown'), false)
  assert.equal(isValidReportReason(''), false)
  assert.equal(isValidReportReason(null), false)
})

test('validateReportDetail and cleanReportDetail trim blanks and enforce 500-char limit', () => {
  assert.equal(cleanReportDetail('   '), null)
  assert.equal(cleanReportDetail('  Sai đáp án B  '), 'Sai đáp án B')
  assert.equal(cleanReportDetail('a'.repeat(QUESTION_REPORT_MAX_DETAIL + 20)).length, QUESTION_REPORT_MAX_DETAIL)

  assert.deepEqual(validateReportDetail('   '), { ok: true, value: null })
  assert.deepEqual(validateReportDetail('  Công thức mất dấu trừ  '), {
    ok: true,
    value: 'Công thức mất dấu trừ',
  })
  assert.deepEqual(validateReportDetail(`  ${'x'.repeat(QUESTION_REPORT_MAX_DETAIL)}  `), {
    ok: true,
    value: 'x'.repeat(QUESTION_REPORT_MAX_DETAIL),
  })
  const tooLong = validateReportDetail('x'.repeat(QUESTION_REPORT_MAX_DETAIL + 1))
  assert.equal(tooLong.ok, false)
  assert.match(tooLong.error, /500/)
})

test('per-attempt reported tracking remembers questions per attempt and isolates attempts', () => {
  let state = {}
  assert.equal(isQuestionReported(state, 'attempt-1', 'q1'), false)

  state = markQuestionReported(state, 'attempt-1', 'q1')
  assert.equal(isQuestionReported(state, 'attempt-1', 'q1'), true)
  assert.equal(isQuestionReported(state, 'attempt-1', 'q2'), false)
  assert.equal(isQuestionReported(state, 'attempt-2', 'q1'), false)

  // Duplicate mark returns identical state reference (idempotent).
  const unchanged = markQuestionReported(state, 'attempt-1', 'q1')
  assert.equal(unchanged, state)

  state = markQuestionReported(state, 'attempt-1', 'q2')
  state = markQuestionReported(state, 'attempt-2', 'q1')
  assert.deepEqual(state, {
    'attempt-1': ['q1', 'q2'],
    'attempt-2': ['q1'],
  })
  assert.equal(formatReportModalTitle(12), 'Báo lỗi câu 12')
})

test('submitQuestionReport sends POST /api/question-reports with credentials and handles idempotent/error states', async t => {
  const captured = mockFetch(t, { id: 'rep-1', saved: true, alreadyReported: false, status: 'open' }, 201)
  const created = await submitQuestionReport({
    attemptId: 'att-1',
    questionId: 'q-3',
    questionNumber: 3,
    reason: 'wrong_answer',
    detail: 'Đáp án đúng là C',
  })
  assert.deepEqual(created, { id: 'rep-1', saved: true, alreadyReported: false, status: 'open' })
  assert.equal(captured().url, '/api/question-reports')
  assert.equal(captured().init.method, 'POST')
  assert.equal(captured().init.credentials, 'same-origin')
  assert.deepEqual(JSON.parse(captured().init.body), {
    attemptId: 'att-1',
    questionId: 'q-3',
    questionNumber: 3,
    reason: 'wrong_answer',
    detail: 'Đáp án đúng là C',
  })

  mockFetch(t, { id: 'rep-1', saved: true, alreadyReported: true, status: 'open' }, 200)
  const duplicate = await submitQuestionReport({
    attemptId: 'att-1',
    questionId: 'q-3',
    reason: 'wrong_answer',
  })
  assert.equal(duplicate.alreadyReported, true)

  mockFetch(t, { message: 'Quá nhiều yêu cầu.' }, 429)
  await assert.rejects(
    submitQuestionReport({ attemptId: 'att-1', questionId: 'q-4', reason: 'other' }),
    { status: 429 },
  )
})
