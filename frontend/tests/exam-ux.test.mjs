import test from 'node:test'
import assert from 'node:assert/strict'
import { AnswerSaveQueue } from '../src/features/exam-ux/answerQueue.ts'
import {
  clearEliminatedOptions,
  isOptionEliminated,
  loadEliminatedOptions,
  saveEliminatedOptions,
  toggleEliminatedOption,
  uneliminateOption,
} from '../src/features/exam-ux/eliminated.ts'
import {
  buildOverviewItems,
  filterOverviewItems,
  formatStemPreview,
  summarizeOverview,
} from '../src/features/exam-ux/overview.ts'
import {
  clearMarkedQuestions,
  loadMarkedQuestions,
  MAX_MARKED_ATTEMPTS,
  saveMarkedQuestions,
} from '../src/lib/examWorkspace.ts'

function deferred() {
  let resolve
  let reject
  const promise = new Promise((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

function memoryStorage() {
  const store = new Map()
  return {
    store,
    getItem: key => store.get(key) ?? null,
    setItem: (key, value) => { store.set(key, value) },
    removeItem: key => { store.delete(key) },
  }
}

test('AnswerSaveQueue updates optimistically, serializes across questions, and deduplicates rapid same-question clicks', async () => {
  const calls = []
  let active = 0
  let maxActive = 0

  const queue = new AnswerSaveQueue({
    initialAnswers: {},
    save: async (questionId, optionId) => {
      active += 1
      maxActive = Math.max(maxActive, active)
      const gate = deferred()
      calls.push({ questionId, optionId, gate })
      try {
        await gate.promise
      } finally {
        active -= 1
      }
    },
  })

  // Rapid clicks on q1 (A -> B -> C) and quick switch to q2 (D)
  queue.select('q1', 'A')
  assert.equal(queue.getSnapshot().answers.q1, 'A')
  assert.equal(queue.getSnapshot().saving, true)

  queue.select('q1', 'B')
  queue.select('q1', 'C')
  queue.select('q2', 'D')

  assert.deepEqual(queue.getSnapshot().answers, { q1: 'C', q2: 'D' })
  assert.equal(calls.length, 1)
  assert.equal(calls[0].questionId, 'q1')
  assert.equal(calls[0].optionId, 'A')

  // Complete first in-flight save -> should jump directly to q1:C (skipping q1:B)
  calls[0].gate.resolve({ saved: true })
  await Promise.resolve()
  await Promise.resolve()

  assert.equal(calls.length, 2)
  assert.equal(calls[1].questionId, 'q1')
  assert.equal(calls[1].optionId, 'C')

  // Complete q1:C -> should proceed to q2:D
  calls[1].gate.resolve({ saved: true })
  await Promise.resolve()
  await Promise.resolve()

  assert.equal(calls.length, 3)
  assert.equal(calls[2].questionId, 'q2')
  assert.equal(calls[2].optionId, 'D')

  calls[2].gate.resolve({ saved: true })
  const flush = await queue.flushForSubmit()
  assert.deepEqual(flush, { ok: true, conflict: false, failedCount: 0, error: '' })
  assert.equal(maxActive, 1)
  assert.equal(queue.getSnapshot().saving, false)
  assert.deepEqual(queue.getSnapshot().answers, { q1: 'C', q2: 'D' })
})

test('AnswerSaveQueue restores confirmed option if toggled back while another save is in-flight', async () => {
  const calls = []
  const queue = new AnswerSaveQueue({
    initialAnswers: { q1: 'A' },
    save: async (questionId, optionId) => {
      const gate = deferred()
      calls.push({ questionId, optionId, gate })
      await gate.promise
    },
  })

  // Selecting already-confirmed value does not trigger redundant network call
  queue.select('q1', 'A')
  assert.equal(calls.length, 0)

  // Change to B (in-flight), then immediately change back to A
  queue.select('q1', 'B')
  queue.select('q1', 'A')
  assert.equal(queue.getSnapshot().answers.q1, 'A')
  assert.equal(calls.length, 1)
  assert.equal(calls[0].optionId, 'B')

  calls[0].gate.resolve({ saved: true })
  await Promise.resolve()
  await Promise.resolve()

  // Must send A after B so server converges back to A
  assert.equal(calls.length, 2)
  assert.equal(calls[1].optionId, 'A')
  calls[1].gate.resolve({ saved: true })

  const flush = await queue.flushForSubmit()
  assert.equal(flush.ok, true)
  assert.equal(queue.getSnapshot().saving, false)
})

test('AnswerSaveQueue ignores superseded failure and continues draining remaining questions', async () => {
  const calls = []
  const queue = new AnswerSaveQueue({
    initialAnswers: {},
    save: async (questionId, optionId) => {
      const gate = deferred()
      calls.push({ questionId, optionId, gate })
      await gate.promise
    },
  })

  queue.select('q1', 'A')
  queue.select('q1', 'B')
  queue.select('q2', 'C')

  // First call (q1:A) fails, but user already moved q1 -> B
  calls[0].gate.reject(new Error('Mất kết nối'))
  await Promise.resolve()
  await Promise.resolve()

  assert.equal(queue.getSnapshot().failedCount, 0)
  assert.equal(calls.length, 2)
  assert.equal(calls[1].optionId, 'B')

  calls[1].gate.resolve({ saved: true })
  await Promise.resolve()
  await Promise.resolve()

  assert.equal(calls.length, 3)
  assert.equal(calls[2].questionId, 'q2')
  calls[2].gate.resolve({ saved: true })

  const flush = await queue.flushForSubmit()
  assert.equal(flush.ok, true)
  assert.equal(queue.getSnapshot().saveError, '')
})

test('AnswerSaveQueue retries failed saves during flushForSubmit and blocks submit when retry still fails', async () => {
  let attemptCount = 0
  let shouldFail = true

  const queue = new AnswerSaveQueue({
    initialAnswers: {},
    save: async () => {
      attemptCount += 1
      if (shouldFail) throw new Error('Mạng tạm gián đoạn.')
      return { saved: true }
    },
  })

  queue.select('q1', 'B')
  await Promise.resolve()
  await Promise.resolve()

  assert.equal(attemptCount, 1)
  assert.equal(queue.getSnapshot().failedCount, 1)
  assert.match(queue.getSnapshot().saveError, /Mạng tạm gián đoạn/)

  // First flush retries and still fails -> returns ok: false so submit does not lose answers
  const failedFlush = await queue.flushForSubmit()
  assert.equal(attemptCount, 2)
  assert.equal(failedFlush.ok, false)
  assert.equal(failedFlush.conflict, false)
  assert.equal(failedFlush.failedCount, 1)
  assert.match(failedFlush.error, /Mạng tạm gián đoạn/)

  // Network recovers -> second flush retries and succeeds
  shouldFail = false
  const okFlush = await queue.flushForSubmit()
  assert.equal(attemptCount, 3)
  assert.deepEqual(okFlush, { ok: true, conflict: false, failedCount: 0, error: '' })
  assert.equal(queue.getSnapshot().failedCount, 0)
  assert.equal(queue.getSnapshot().saveError, '')
})

test('AnswerSaveQueue handles 409 conflict by halting queue and notifying onConflict once', async () => {
  let conflicts = 0
  const calls = []
  const queue = new AnswerSaveQueue({
    initialAnswers: {},
    save: async (questionId, optionId) => {
      calls.push({ questionId, optionId })
      const err = new Error('Lượt làm đã kết thúc.')
      err.status = 409
      throw err
    },
    onConflict: () => { conflicts += 1 },
  })

  queue.select('q1', 'A')
  queue.select('q2', 'B')
  const flush = await queue.flushForSubmit()

  assert.equal(conflicts, 1)
  assert.equal(calls.length, 1)
  assert.equal(flush.ok, false)
  assert.equal(flush.conflict, true)
  assert.equal(queue.getSnapshot().conflicted, true)
  assert.equal(queue.getSnapshot().saving, false)
})

test('AnswerSaveQueue attach/detach supports StrictMode remounts cleanly', async () => {
  const snapshots = []
  const queue = new AnswerSaveQueue({
    initialAnswers: {},
    save: async () => ({ saved: true }),
    onChange: snap => snapshots.push(snap),
  })

  queue.detach()
  queue.select('q1', 'A')
  await queue.flushForSubmit()
  assert.equal(snapshots.length, 0)

  queue.attach()
  queue.select('q2', 'B')
  await queue.flushForSubmit()
  assert.ok(snapshots.length >= 2)
  assert.equal(snapshots.at(-1).answers.q2, 'B')
})

test('eliminated options persist per attempt, toggle cleanly, auto-clear on selection, and clear on submit', () => {
  const storage = memoryStorage()
  assert.deepEqual(loadEliminatedOptions('att-1', storage), {})

  let map = {}
  map = toggleEliminatedOption(map, 'q1', 'A')
  map = toggleEliminatedOption(map, 'q1', 'C')
  assert.equal(isOptionEliminated(map, 'q1', 'A'), true)
  assert.equal(isOptionEliminated(map, 'q1', 'B'), false)
  assert.equal(isOptionEliminated(map, 'q1', 'C'), true)

  saveEliminatedOptions('att-1', map, storage)
  assert.equal(storage.store.has('testtap:eliminated:att-1'), true)
  assert.deepEqual(loadEliminatedOptions('att-1', storage), { q1: ['A', 'C'] })
  assert.deepEqual(loadEliminatedOptions('att-2', storage), {})

  // Un-eliminating a non-eliminated option preserves reference identity
  assert.equal(uneliminateOption(map, 'q1', 'B'), map)

  // Selecting an eliminated option un-eliminates it
  map = uneliminateOption(map, 'q1', 'A')
  assert.deepEqual(map, { q1: ['C'] })

  // Toggling last option removes question key cleanly
  map = toggleEliminatedOption(map, 'q1', 'C')
  assert.deepEqual(map, {})
  saveEliminatedOptions('att-1', map, storage)
  assert.equal(storage.store.has('testtap:eliminated:att-1'), false)

  // Malformed JSON and clear work safely
  storage.setItem('testtap:eliminated:att-bad', '{not-json')
  assert.deepEqual(loadEliminatedOptions('att-bad', storage), {})
  clearEliminatedOptions('att-bad', storage)
  assert.equal(storage.store.has('testtap:eliminated:att-bad'), false)
})

test('marked questions remain readable for Results and bound stored attempts with LRU eviction', () => {
  const storage = memoryStorage()
  assert.ok(MAX_MARKED_ATTEMPTS >= 20)

  // Save 4 attempts with maxAttempts = 3 -> oldest (att-1) gets evicted
  saveMarkedQuestions('att-1', ['q1'], storage, 3)
  saveMarkedQuestions('att-2', ['q2'], storage, 3)
  saveMarkedQuestions('att-3', ['q3'], storage, 3)
  // Refresh att-1 so att-2 becomes the oldest
  saveMarkedQuestions('att-1', ['q1', 'q4'], storage, 3)
  saveMarkedQuestions('att-4', ['q5'], storage, 3)

  assert.deepEqual(loadMarkedQuestions('att-2', storage), [])
  assert.deepEqual(loadMarkedQuestions('att-1', storage), ['q1', 'q4'])
  assert.deepEqual(loadMarkedQuestions('att-3', storage), ['q3'])
  assert.deepEqual(loadMarkedQuestions('att-4', storage), ['q5'])

  // Clearing removes both the attempt key and its index entry
  clearMarkedQuestions('att-3', storage)
  assert.deepEqual(loadMarkedQuestions('att-3', storage), [])

  // Minimal storage without getItem remains backwards-compatible
  const minimal = {
    data: new Map(),
    setItem(k, v) { this.data.set(k, v) },
    removeItem(k) { this.data.delete(k) },
  }
  saveMarkedQuestions('att-min', ['q1', 'q1'], minimal)
  assert.equal(minimal.data.get('testtap:marked:att-min'), '["q1"]')
})

test('overview helpers format math/long stems, map option labels, filter, and summarize accurately', () => {
  assert.equal(formatStemPreview('   '), 'Câu hỏi (xem chi tiết)')
  assert.equal(formatStemPreview('Tính giá trị của $x^2 + 1$\nkhi $x = 2$.'), 'Tính giá trị của x^2 + 1 khi x = 2.')

  const longStem = 'Cho hàm số bậc ba có đồ thị như hình vẽ bên dưới và hãy xác định tổng tất cả các giá trị nguyên dương của tham số thực m thỏa mãn điều kiện bài toán.'
  const truncated = formatStemPreview(longStem, 60)
  assert.ok(truncated.endsWith('…'))
  assert.ok(truncated.length <= 60)

  const questions = [
    { id: 'q1', stem: 'Câu hỏi thứ nhất', options: [{ id: 'opt1' }, { id: 'opt2' }] },
    { id: 'q2', stem: 'Câu hỏi có hình', options: [{ id: 'A' }, { id: 'B' }], assets: [{ id: 'fig-1' }] },
    { id: 'q3', stem: 'Câu hỏi bỏ trống', options: [{ id: 'A' }, { id: 'B' }] },
  ]
  const items = buildOverviewItems(questions, { q1: 'opt2', q2: 'A' }, ['q2', 'q3'], 1)

  assert.equal(items[0].numberLabel, '01')
  assert.equal(items[0].answered, true)
  assert.equal(items[0].chosenLabel, 'B')
  assert.equal(items[0].current, false)

  assert.equal(items[1].numberLabel, '02')
  assert.equal(items[1].chosenLabel, 'A')
  assert.equal(items[1].marked, true)
  assert.equal(items[1].current, true)
  assert.equal(items[1].hasFigures, true)

  assert.equal(items[2].answered, false)
  assert.equal(items[2].chosenLabel, null)
  assert.equal(items[2].marked, true)

  assert.deepEqual(summarizeOverview(items), { total: 3, answered: 2, unanswered: 1, marked: 2 })
  assert.deepEqual(filterOverviewItems(items, 'all').map(i => i.questionId), ['q1', 'q2', 'q3'])
  assert.deepEqual(filterOverviewItems(items, 'unanswered').map(i => i.questionId), ['q3'])
  assert.deepEqual(filterOverviewItems(items, 'marked').map(i => i.questionId), ['q2', 'q3'])
  assert.deepEqual(filterOverviewItems(items, 'answered').map(i => i.questionId), ['q1', 'q2'])
})

test('AnswerSaveQueue handles reverting to in-flight option, multi-question failures, and 409 during retry', async () => {
  const calls = []
  const queue = new AnswerSaveQueue({
    initialAnswers: {},
    save: async (questionId, optionId) => {
      const gate = deferred()
      calls.push({ questionId, optionId, gate })
      await gate.promise
    },
  })

  // Click A (in-flight), click B (queued), click A again (cancels queued B)
  queue.select('q1', 'A')
  queue.select('q1', 'B')
  queue.select('q1', 'A')
  calls[0].gate.resolve({ saved: true })
  await queue.flushForSubmit()
  assert.equal(calls.length, 1)

  // Fail two distinct questions -> plural error message, then 409 during flush retry
  let mode = 'fail'
  let conflicts = 0
  const multi = new AnswerSaveQueue({
    initialAnswers: {},
    save: async () => {
      if (mode === 'fail') throw new Error('Lỗi mạng.')
      const err = new Error('Đã kết thúc.')
      err.status = 409
      throw err
    },
    onConflict: () => { conflicts += 1 },
  })
  multi.select('q1', 'A')
  multi.select('q2', 'B')
  await new Promise(resolve => setTimeout(resolve, 10))
  assert.equal(multi.getSnapshot().failedCount, 2)
  assert.match(multi.getSnapshot().saveError, /Có 2 lựa chọn chưa lưu được/)

  mode = 'conflict'
  const flush = await multi.flushForSubmit()
  assert.deepEqual(flush, { ok: false, conflict: true, failedCount: 0, error: '' })
  assert.equal(conflicts, 1)
  // Calling flushForSubmit again after conflict immediately reports conflict
  assert.equal((await multi.flushForSubmit()).conflict, true)
})

test('eliminated and marked storage helpers safely handle throwing storage and empty updates', () => {
  const broken = {
    getItem() { throw new Error('SecurityError') },
    setItem() { throw new Error('QuotaExceededError') },
    removeItem() { throw new Error('SecurityError') },
  }
  assert.deepEqual(loadEliminatedOptions('att-err', broken), {})
  assert.doesNotThrow(() => saveEliminatedOptions('att-err', { q1: ['A'] }, broken))
  assert.doesNotThrow(() => clearEliminatedOptions('att-err', broken))
  assert.deepEqual(loadMarkedQuestions('att-err', broken), [])
  assert.doesNotThrow(() => saveMarkedQuestions('att-err', ['q1'], broken))
  assert.doesNotThrow(() => clearMarkedQuestions('att-err', broken))

  // Un-eliminating the only option for a question removes the question key
  const single = toggleEliminatedOption({}, 'q1', 'A')
  assert.deepEqual(uneliminateOption(single, 'q1', 'A'), {})

  // Saving empty marked list removes attempt and updates LRU index cleanly
  const storage = memoryStorage()
  storage.setItem('testtap:marked:index', '{corrupt')
  saveMarkedQuestions('att-a', ['q1'], storage)
  saveMarkedQuestions('att-a', [], storage)
  assert.deepEqual(loadMarkedQuestions('att-a', storage), [])
  assert.equal(storage.store.has('testtap:marked:index'), false)
})
