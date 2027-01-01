import test from 'node:test'
import assert from 'node:assert/strict'
import {
  extractExamYear,
  filterAndSortLibraryExams,
  formatExamSource,
  getCardDescription,
  isInternalQaExam,
  matchesCategoryFilter,
} from '../src/lib/library.ts'

const sampleExams = [
  {
    id: 'thpt-english-2024-401',
    title: 'THPT 2024 — Tiếng Anh — Mã đề 401',
    category: 'reading',
    description: 'THPT 2024 — Tiếng Anh — Mã đề 401',
    questionCount: 50,
    durationSeconds: 3600,
    source: 'User-provided four exam pages and answer-key image',
    subject: 'english',
  },
  {
    id: 'qa-google-statistics-ec605c5670',
    title: 'QA thống kê — bài tự biên soạn',
    category: 'reading',
    description: 'QA thống kê — bài tự biên soạn',
    questionCount: 1,
    durationSeconds: 600,
    source: 'Self-authored fixture in this JSON; page references simulate a future PDF.',
    subject: 'english',
  },
  {
    id: 'thpt-english-2023-401',
    title: 'THPT 2023 — Tiếng Anh — Mã đề 401',
    category: 'reading',
    description: 'Đề thi chính thức THPT Quốc gia 2023',
    questionCount: 50,
    durationSeconds: 3600,
    source: 'Bộ GD&ĐT 2023',
    subject: 'english',
  },
]

test('isInternalQaExam detects QA fixtures by id, title, or fixture source', () => {
  assert.equal(isInternalQaExam(sampleExams[1]), true)
  assert.equal(isInternalQaExam(sampleExams[0]), false)
  assert.equal(isInternalQaExam(sampleExams[2]), false)
})

test('formatExamSource replaces internal English dev metadata and long URLs with concise Vietnamese labels', () => {
  assert.equal(formatExamSource(sampleExams[0].source), 'Nguồn: Đề luyện tập TestTap')
  assert.equal(formatExamSource(sampleExams[1].source), 'Nguồn: Đề luyện tập TestTap')
  assert.equal(formatExamSource(sampleExams[2].source), 'Bộ GD&ĐT 2023')
  assert.equal(
    formatExamSource('https://xaydungchinhsach.chinhphu.vn/de-tham-khao-thi-tot-nghiep-thpt-mon-tieng-anh-tu-nam-2025-119241018160057549.htm'),
    'Nguồn: xaydungchinhsach.chinhphu.vn',
  )
  assert.equal(formatExamSource('   '), '')
})

test('getCardDescription suppresses duplicate title text', () => {
  assert.equal(getCardDescription(sampleExams[0]), '')
  assert.equal(getCardDescription(sampleExams[2]), 'Đề thi chính thức THPT Quốc gia 2023')
})

test('extractExamYear extracts 4-digit exam year from title or id', () => {
  assert.equal(extractExamYear(sampleExams[0]), '2024')
  assert.equal(extractExamYear(sampleExams[2]), '2023')
  assert.equal(extractExamYear(sampleExams[1]), null)
})

test('matchesCategoryFilter allows comprehensive English THPT exams to match grammar and vocabulary', () => {
  assert.equal(matchesCategoryFilter(sampleExams[0], 'reading'), true)
  assert.equal(matchesCategoryFilter(sampleExams[0], 'grammar'), true)
  assert.equal(matchesCategoryFilter(sampleExams[0], 'vocabulary'), true)
  assert.equal(matchesCategoryFilter({ title: 'Bài đọc ngắn', subject: 'english', category: 'reading', questionCount: 5 }, 'grammar'), false)
})

test('filterAndSortLibraryExams excludes QA fixtures and supports year and category filters', () => {
  const allPublic = filterAndSortLibraryExams(sampleExams, {
    search: '', subject: '', category: '', duration: 'all', year: '', sort: 'default',
  })
  assert.deepEqual(allPublic.map(e => e.id), ['thpt-english-2024-401', 'thpt-english-2023-401'])

  const only2024 = filterAndSortLibraryExams(sampleExams, {
    search: '', subject: '', category: 'grammar', duration: 'all', year: '2024', sort: 'default',
  })
  assert.deepEqual(only2024.map(e => e.id), ['thpt-english-2024-401'])

  const qaOnly = filterAndSortLibraryExams([sampleExams[1]], {
    search: '', subject: '', category: '', duration: 'all', year: '', sort: 'default',
  })
  assert.deepEqual(qaOnly.map(e => e.id), ['qa-google-statistics-ec605c5670'])

  const mathExam = {
    id: 'thpt-math-2024-102',
    title: 'Đề chính thức mã 102',
    category: 'calculus',
    description: '50 câu trắc nghiệm',
    questionCount: 50,
    durationSeconds: 5400,
    source: 'Bộ GD&ĐT 2024',
    subject: 'math',
  }
  const matchedBySubjectLabel = filterAndSortLibraryExams([...sampleExams, mathExam], {
    search: 'toán', subject: '', category: '', duration: 'all', year: '', sort: 'default',
  })
  assert.deepEqual(matchedBySubjectLabel.map(e => e.id), ['thpt-math-2024-102'])
})
