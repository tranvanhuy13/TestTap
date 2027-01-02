import test from 'node:test'
import assert from 'node:assert/strict'
import { remapOptionReferences } from '../src/lib/practice.ts'
import {
  acceptedOptionIds,
  applyCheckResult,
  buildStudyEvidenceHref,
  computeStudySummary,
  findNextUncheckedIndex,
  formatStudySummaryLine,
  resolveStudyShortcut,
  studyAccuracyPercent,
  studyOptionState,
  studyQuestionState,
} from '../src/features/study-mode/helpers.ts'

test('computeStudySummary and applyCheckResult track checked, correct, incorrect, and remaining counts', () => {
  const initial = computeStudySummary(4, {})
  assert.deepEqual(initial, { total: 4, checked: 0, correct: 0, incorrect: 0, remaining: 4 })
  assert.equal(formatStudySummaryLine(initial), 'Đã kiểm tra 0/4 · Đúng 0 · Sai 0')
  assert.equal(studyAccuracyPercent(initial), 0)

  const step1 = applyCheckResult(4, {}, {
    questionId: 'q1',
    chosenOption: 'B',
    correctOption: 'B',
    correctOptions: ['B'],
    isCorrect: true,
    explanation: 'Đáp án B đúng.',
    alternatives: { A: 'Sai.' },
    evidence: 'Căn cứ 1.',
    summary: { total: 4, checked: 1, correct: 1, incorrect: 0, remaining: 3 },
  })
  assert.deepEqual(step1.summary, { total: 4, checked: 1, correct: 1, incorrect: 0, remaining: 3 })
  assert.equal(formatStudySummaryLine(step1.summary), 'Đã kiểm tra 1/4 · Đúng 1 · Sai 0')
  assert.equal(studyAccuracyPercent(step1.summary), 100)
  assert.equal('summary' in step1.checks.q1, false)

  const step2 = applyCheckResult(4, step1.checks, {
    questionId: 'q2',
    chosenOption: 'A',
    correctOption: 'C',
    correctOptions: ['C'],
    isCorrect: false,
    explanation: 'Đáp án C đúng.',
    alternatives: { A: 'Phương án A chưa đúng.' },
    evidence: 'Căn cứ 2.',
    summary: { total: 4, checked: 2, correct: 1, incorrect: 1, remaining: 2 },
  })
  assert.deepEqual(step2.summary, { total: 4, checked: 2, correct: 1, incorrect: 1, remaining: 2 })
  assert.equal(formatStudySummaryLine(step2.summary), 'Đã kiểm tra 2/4 · Đúng 1 · Sai 1')
  assert.equal(studyAccuracyPercent(step2.summary), 50)
})

test('studyQuestionState and studyOptionState classify unchecked, correct, incorrect, and multi-answer questions', () => {
  const checks = {
    q1: {
      questionId: 'q1',
      chosenOption: 'C',
      correctOption: 'A',
      correctOptions: ['A', 'C'],
      isCorrect: true,
      explanation: 'Cả A và C đều đúng.',
      alternatives: {},
      evidence: 'Nguồn.',
    },
    q2: {
      questionId: 'q2',
      chosenOption: 'D',
      correctOption: 'B',
      correctOptions: ['B'],
      isCorrect: false,
      explanation: 'B đúng.',
      alternatives: {},
      evidence: 'Nguồn.',
    },
  }
  assert.equal(studyQuestionState('q1', checks), 'correct')
  assert.equal(studyQuestionState('q2', checks), 'incorrect')
  assert.equal(studyQuestionState('q3', checks), 'unchecked')

  assert.deepEqual(acceptedOptionIds(checks.q1), ['A', 'C'])
  assert.equal(studyOptionState('A', undefined), 'idle')
  assert.equal(studyOptionState('A', checks.q1), 'correct')
  assert.equal(studyOptionState('C', checks.q1), 'correct')
  assert.equal(studyOptionState('B', checks.q1), 'neutral')

  assert.equal(studyOptionState('B', checks.q2), 'correct')
  assert.equal(studyOptionState('D', checks.q2), 'incorrect')
  assert.equal(studyOptionState('A', checks.q2), 'neutral')
})

test('resolveStudyShortcut maps A-D / 1-4 for unchecked questions and ArrowLeft/ArrowRight for navigation', () => {
  assert.deepEqual(resolveStudyShortcut('a', 4, 0, 5, false), { type: 'check', optionIndex: 0 })
  assert.deepEqual(resolveStudyShortcut('D', 4, 0, 5, false), { type: 'check', optionIndex: 3 })
  assert.deepEqual(resolveStudyShortcut('2', 4, 0, 5, false), { type: 'check', optionIndex: 1 })
  assert.equal(resolveStudyShortcut('4', 3, 0, 5, false), null)
  assert.equal(resolveStudyShortcut('a', 4, 0, 5, true), null)
  assert.equal(resolveStudyShortcut('1', 4, 0, 5, true), null)

  assert.equal(resolveStudyShortcut('ArrowLeft', 4, 0, 5, false), null)
  assert.deepEqual(resolveStudyShortcut('ArrowRight', 4, 0, 5, false), { type: 'navigate', index: 1 })
  assert.deepEqual(resolveStudyShortcut('ArrowLeft', 4, 2, 5, true), { type: 'navigate', index: 1 })
  assert.equal(resolveStudyShortcut('ArrowRight', 4, 4, 5, true), null)
})

test('findNextUncheckedIndex scans forward, wraps around, and returns -1 when complete', () => {
  const qs = [{ id: 'q1' }, { id: 'q2' }, { id: 'q3' }]
  assert.equal(findNextUncheckedIndex(qs, { q1: true }, 0), 1)
  assert.equal(findNextUncheckedIndex(qs, { q2: true, q3: true }, 1), 0)
  assert.equal(findNextUncheckedIndex(qs, { q1: true, q2: true, q3: true }, 0), -1)
  assert.equal(findNextUncheckedIndex([], {}, 0), -1)
})

test('buildStudyEvidenceHref preserves hashes, appends text fragments for http/https, and rejects non-http protocols', () => {
  assert.equal(
    buildStudyEvidenceHref('https://example.test/doc', 'Cấu trúc bị động https://example.test/doc', 0),
    'https://example.test/doc#:~:text=C%E1%BA%A5u%20tr%C3%BAc%20b%E1%BB%8B%20%C4%91%E1%BB%99ng',
  )
  assert.equal(
    buildStudyEvidenceHref('https://example.test/doc#section-2', 'Nguồn https://example.test/doc#section-2', 0),
    'https://example.test/doc#section-2',
  )
  assert.equal(
    buildStudyEvidenceHref('javascript:alert(1)', 'javascript:alert(1)', 0),
    'javascript:alert(1)',
  )
})

test('study mode explanations remap option letter references accurately under shuffled options', () => {
  const shuffledOptions = [
    { id: 'D', text: 'Fourth' },
    { id: 'B', text: 'Second' },
    { id: 'A', text: 'First' },
    { id: 'C', text: 'Third' },
  ]
  assert.equal(
    remapOptionReferences('Đáp án D chính xác vì hợp ngữ cảnh; phương án B sai thì.', shuffledOptions),
    'Đáp án A chính xác vì hợp ngữ cảnh; phương án B sai thì.',
  )
  assert.equal(
    remapOptionReferences('Lựa chọn C không khớp chủ ngữ.', shuffledOptions),
    'Lựa chọn D không khớp chủ ngữ.',
  )
})
