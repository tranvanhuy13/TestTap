import test from 'node:test'
import assert from 'node:assert/strict'
import { optionLabel, practiceLabel, remapOptionReferences } from '../src/lib/practice.ts'

const quick = {
  mode: 'quick', durationSeconds: 1200, originalQuestionCount: 40,
  selectedQuestionCount: 16, percentage: 40, shuffleQuestions: true, shuffleOptions: true,
}

test('shuffled option IDs keep A/B/C/D labels in display order and stable values for saving', () => {
  const options = [{ id: 'D' }, { id: 'A' }, { id: 'C' }, { id: 'B' }]
  const displayed = options.map((option, index) => ({ value: option.id, label: optionLabel(index) }))
  assert.deepEqual(displayed, [
    { value: 'D', label: 'A' }, { value: 'A', label: 'B' },
    { value: 'C', label: 'C' }, { value: 'B', label: 'D' },
  ])
  const chosenId = 'A', acceptedIds = ['D', 'B']
  assert.equal(displayed.find(option => option.value === chosenId).label, 'B')
  assert.deepEqual(displayed.filter(option => acceptedIds.includes(option.value)).map(option => option.label), ['A', 'D'])
  assert.deepEqual(options.map(option => option.id), ['D', 'A', 'C', 'B'])
})

test('remapOptionReferences updates Vietnamese option letter references to match shuffled display order', () => {
  const shuffled = [
    { id: 'C', text: 'Option 3' },
    { id: 'A', text: 'Option 1' },
    { id: 'D', text: 'Option 4' },
    { id: 'B', text: 'Option 2' },
  ]
  assert.equal(
    remapOptionReferences('Bài nói ăn cá có hóa chất có thể bị bệnh; phương án C nói không có nguy cơ là sai.', shuffled),
    'Bài nói ăn cá có hóa chất có thể bị bệnh; phương án A nói không có nguy cơ là sai.',
  )
  assert.equal(
    remapOptionReferences('Đáp án B đúng, còn lựa chọn D sai.', shuffled),
    'Đáp án D đúng, còn lựa chọn C sai.',
  )
  const unshuffled = [
    { id: 'A', text: '1' }, { id: 'B', text: '2' }, { id: 'C', text: '3' }, { id: 'D', text: '4' },
  ]
  assert.equal(remapOptionReferences('Phương án C đúng.', unshuffled), 'Phương án C đúng.')
})

test('legacy attempts and explicit full attempts remain labelled as whole exams', () => {
  assert.equal(practiceLabel(undefined, 40), 'Nguyên đề · 40 câu')
  assert.equal(practiceLabel({ ...quick, mode: 'full', durationSeconds: 3000, selectedQuestionCount: 40, percentage: 100 }, 40), 'Nguyên đề · 40 câu')
})

test('quick summaries use actual selected count and selected time instead of original exam totals', () => {
  assert.equal(practiceLabel(quick, 40), 'Luyện nhanh · 20 phút · 16/40 câu')
  assert.equal(practiceLabel({ ...quick, durationSeconds: 600, selectedQuestionCount: 6, percentage: 15 }, 40), 'Luyện nhanh · 10 phút · 6/40 câu')
})

test('mode labels do not depend on whether shuffled ordering was allowed', () => {
  assert.equal(practiceLabel({ ...quick, shuffleQuestions: false, shuffleOptions: false }, 16), practiceLabel(quick, 16))
})
