import test from 'node:test'
import assert from 'node:assert/strict'
import {
  SUBJECT_KEYS,
  SUBJECT_LABELS,
  countExamsBySubject,
  resolveLibrarySubjects,
  subjectLabel,
  subjectTheme,
} from '../src/lib/subjects.ts'

test('subjectTheme maps all 7 supported subjects and normalizes case', () => {
  for (const key of Object.keys(SUBJECT_LABELS)) {
    assert.equal(subjectTheme(key), key)
    assert.equal(subjectTheme(`  ${key.toUpperCase()}  `), key)
  }
  assert.equal(subjectTheme(undefined), 'english')
  assert.equal(subjectTheme('informatics'), 'default')
})

test('subjectLabel returns Vietnamese labels and falls back for unknown subjects', () => {
  assert.equal(subjectLabel('english'), 'Tiếng Anh')
  assert.equal(subjectLabel('math'), 'Toán')
  assert.equal(subjectLabel('physics'), 'Vật lý')
  assert.equal(subjectLabel('chemistry'), 'Hóa học')
  assert.equal(subjectLabel('biology'), 'Sinh học')
  assert.equal(subjectLabel('history'), 'Lịch sử')
  assert.equal(subjectLabel('geography'), 'Địa lý')
  assert.equal(subjectLabel(undefined), 'Tiếng Anh')
  assert.equal(subjectLabel('Tin học'), 'Tin học')
})

test('resolveLibrarySubjects keeps all supported subjects visible even when only English exams exist', () => {
  const onlyEnglish = [{ subject: 'english' }, { subject: 'english' }]
  assert.deepEqual(resolveLibrarySubjects(onlyEnglish, null), [...SUBJECT_KEYS])
  assert.deepEqual(
    resolveLibrarySubjects([...onlyEnglish, { subject: 'informatics' }], [{ id: 'english' }, { id: 'math' }]),
    ['english', 'math', 'informatics'],
  )
})

test('countExamsBySubject counts exams per normalized subject', () => {
  assert.deepEqual(
    countExamsBySubject([{ subject: 'english' }, { subject: 'MATH' }, { subject: undefined }]),
    { english: 2, math: 1 },
  )
})
