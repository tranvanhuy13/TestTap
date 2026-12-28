import test from 'node:test'
import assert from 'node:assert/strict'
import { clearGuestHistory, loadGuestHistory, recordGuestResult } from '../src/lib/guestHistory.ts'

function memoryStorage() {
  const store = new Map()
  return {
    getItem: key => store.get(key) ?? null,
    setItem: (key, value) => { store.set(key, value) },
    removeItem: key => { store.delete(key) },
  }
}

test('recordGuestResult stores guest attempts, deduplicates by id, and skips account-owned results', () => {
  const storage = memoryStorage()
  recordGuestResult({
    id: 'att-1',
    accountOwned: false,
    correct: 7,
    questions: Array.from({ length: 10 }, () => ({})),
    score: 7,
    submittedAt: '2026-12-28T04:00:00Z',
    exam: { id: 'thpt-2024', title: 'THPT 2024 — Tiếng Anh' },
  }, storage)
  recordGuestResult({
    id: 'att-owned',
    accountOwned: true,
    correct: 10,
    questions: Array.from({ length: 10 }, () => ({})),
    score: 10,
    submittedAt: '2026-12-28T04:05:00Z',
    exam: { id: 'thpt-2024', title: 'THPT 2024 — Tiếng Anh' },
  }, storage)

  const items = loadGuestHistory(storage)
  assert.equal(items.length, 1)
  assert.equal(items[0].id, 'att-1')
  assert.equal(items[0].correct, 7)
  assert.equal(items[0].total, 10)

  clearGuestHistory(storage)
  assert.deepEqual(loadGuestHistory(storage), [])
})
