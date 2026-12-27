import assert from 'node:assert/strict'
import test from 'node:test'

import {
  FEEDBACK_STORAGE_KEY,
  filterTagsForRating,
  isLocallyCooledDown,
  recordLocalCooldown,
  tagOptionsForRating,
  toggleTagSelection,
} from '../src/lib/feedback.ts'

function memoryStorage() {
  const map = new Map()
  return {
    getItem: key => map.get(key) ?? null,
    setItem: (key, value) => { map.set(key, value) },
  }
}

test('tag options adapt by rating branch and clear incompatible tags when switching stars', () => {
  assert.equal(tagOptionsForRating(5).some(t => t.id === 'clean_ui'), true)
  assert.equal(tagOptionsForRating(2).some(t => t.id === 'content_or_key_issue'), true)
  assert.deepEqual(filterTagsForRating(2, ['clean_ui', 'brief_explanations']), ['brief_explanations'])
  assert.deepEqual(filterTagsForRating(4, ['clean_ui', 'brief_explanations']), ['clean_ui'])
})

test('toggleTagSelection enforces maximum of 3 tags and toggles off', () => {
  let tags = []
  tags = toggleTagSelection(tags, 'a')
  tags = toggleTagSelection(tags, 'b')
  tags = toggleTagSelection(tags, 'c')
  tags = toggleTagSelection(tags, 'd')
  assert.deepEqual(tags, ['a', 'b', 'c'])
  tags = toggleTagSelection(tags, 'b')
  assert.deepEqual(tags, ['a', 'c'])
})

test('local cooldown storage respects expiry and stores no comment text', () => {
  const storage = memoryStorage()
  const now = Date.parse('2026-12-27T10:00:00Z')
  assert.equal(isLocallyCooledDown(storage, now), false)

  recordLocalCooldown(storage, { status: 'dismissed', nextEligibleAt: '2027-01-03T10:00:00Z', dismissCount: 1 })
  assert.equal(isLocallyCooledDown(storage, now), true)
  assert.equal(isLocallyCooledDown(storage, Date.parse('2027-01-04T00:00:00Z')), false)

  const stored = JSON.parse(storage.getItem(FEEDBACK_STORAGE_KEY))
  assert.deepEqual(Object.keys(stored).sort(), ['dismissCount', 'nextEligibleAt', 'status'])
})
