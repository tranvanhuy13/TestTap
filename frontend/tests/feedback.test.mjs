import assert from 'node:assert/strict'
import test from 'node:test'

import {
  FEEDBACK_STORAGE_KEY,
  cleanCriteriaComments,
  isLocallyCooledDown,
  isValidOptionalEmail,
  recordLocalCooldown,
} from '../src/lib/feedback.ts'

function memoryStorage() {
  const map = new Map()
  return {
    getItem: key => map.get(key) ?? null,
    setItem: (key, value) => { map.set(key, value) },
  }
}

test('cleanCriteriaComments trims values and drops empty fields', () => {
  assert.deepEqual(
    cleanCriteriaComments({
      ui_experience: '  Giao diện dễ nhìn  ',
      exam_quality: '   ',
      explanation_clarity: 'Lời giải rõ ràng',
    }),
    {
      ui_experience: 'Giao diện dễ nhìn',
      explanation_clarity: 'Lời giải rõ ràng',
    },
  )
})

test('isValidOptionalEmail allows empty string and valid emails, rejects malformed values', () => {
  assert.equal(isValidOptionalEmail(''), true)
  assert.equal(isValidOptionalEmail('   '), true)
  assert.equal(isValidOptionalEmail('student@testtap.io.vn'), true)
  assert.equal(isValidOptionalEmail('invalid-email'), false)
  assert.equal(isValidOptionalEmail('a@b'), false)
})

test('local cooldown storage respects expiry and stores no email text', () => {
  const storage = memoryStorage()
  const now = Date.parse('2026-12-27T10:00:00Z')
  assert.equal(isLocallyCooledDown(storage, now), false)

  recordLocalCooldown(storage, { status: 'dismissed', nextEligibleAt: '2027-01-03T10:00:00Z', dismissCount: 1 })
  assert.equal(isLocallyCooledDown(storage, now), true)
  assert.equal(isLocallyCooledDown(storage, Date.parse('2027-01-04T00:00:00Z')), false)

  const stored = JSON.parse(storage.getItem(FEEDBACK_STORAGE_KEY))
  assert.deepEqual(Object.keys(stored).sort(), ['dismissCount', 'nextEligibleAt', 'status'])
})
