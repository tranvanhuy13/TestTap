import test from 'node:test'
import assert from 'node:assert/strict'
import {
  clearMarkedQuestions,
  loadMarkedQuestions,
  saveMarkedQuestions,
  submitConfirmSummary,
} from '../src/lib/examWorkspace.ts'

function memoryStorage() {
  const store = new Map()
  return {
    getItem: key => store.get(key) ?? null,
    setItem: (key, value) => { store.set(key, value) },
    removeItem: key => { store.delete(key) },
  }
}

test('marked questions persist, deduplicate, and clear per attempt', () => {
  const storage = memoryStorage()
  assert.deepEqual(loadMarkedQuestions('att-1', storage), [])
  saveMarkedQuestions('att-1', ['q1', 'q2', 'q1'], storage)
  assert.deepEqual(loadMarkedQuestions('att-1', storage), ['q1', 'q2'])
  clearMarkedQuestions('att-1', storage)
  assert.deepEqual(loadMarkedQuestions('att-1', storage), [])
})

test('submitConfirmSummary warns about blank and marked questions accurately', () => {
  assert.match(submitConfirmSummary(3, 2).title, /3 câu chưa trả lời.*2 câu đã đánh dấu/)
  assert.match(submitConfirmSummary(4, 0).title, /4 câu chưa trả lời/)
  assert.match(submitConfirmSummary(0, 2).title, /2 câu đã đánh dấu xem lại/)
  assert.equal(submitConfirmSummary(0, 0).title, 'Bạn đã sẵn sàng nộp bài?')
})
