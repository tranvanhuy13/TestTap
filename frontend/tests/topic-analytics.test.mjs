import test from 'node:test'
import assert from 'node:assert/strict'
import { ApiError, requireStatistics } from '../src/lib/api.ts'
import {
  clampPercent,
  classifyMastery,
  formatAccuracy,
  formatDurationMinutes,
  formatPace,
  hasTopicAnalytics,
  quickPracticeHref,
  resolveWeakAreas,
  safeCategoryLabel,
  safeSubjectLabel,
  safeSubjectTheme,
} from '../src/features/topic-analytics/model.ts'

test('classifyMastery classifies accuracy thresholds accurately', () => {
  assert.deepEqual(classifyMastery(0), { level: 'weak', label: 'Cần củng cố' })
  assert.deepEqual(classifyMastery(59.9), { level: 'weak', label: 'Cần củng cố' })
  assert.deepEqual(classifyMastery(Number.NaN), { level: 'weak', label: 'Cần củng cố' })

  assert.deepEqual(classifyMastery(60), { level: 'improving', label: 'Đang cải thiện' })
  assert.deepEqual(classifyMastery(74.5), { level: 'improving', label: 'Đang cải thiện' })
  assert.deepEqual(classifyMastery(79.9), { level: 'improving', label: 'Đang cải thiện' })

  assert.deepEqual(classifyMastery(80), { level: 'strong', label: 'Vững' })
  assert.deepEqual(classifyMastery(95.2), { level: 'strong', label: 'Vững' })
  assert.deepEqual(classifyMastery(100), { level: 'strong', label: 'Vững' })
})

test('formatPace formats seconds/question cleanly and rejects invalid inputs', () => {
  assert.equal(formatPace(null), null)
  assert.equal(formatPace(undefined), null)
  assert.equal(formatPace(-5), null)
  assert.equal(formatPace(Number.NaN), null)
  assert.equal(formatPace(Number.POSITIVE_INFINITY), null)

  assert.equal(formatPace(0), '0 giây/câu')
  assert.equal(formatPace(0.4), '<1 giây/câu')
  assert.equal(formatPace(45), '~45 giây/câu')
  assert.equal(formatPace(44.6), '~45 giây/câu')
  assert.equal(formatPace(59.6), '~1 phút/câu')
  assert.equal(formatPace(60), '~1 phút/câu')
  assert.equal(formatPace(95), '~1 phút 35 giây/câu')
  assert.equal(formatPace(120), '~2 phút/câu')
})

test('quickPracticeHref, clampPercent, formatAccuracy and formatDurationMinutes handle edge cases', () => {
  assert.equal(quickPracticeHref('eng-grammar-01'), '/exams/eng-grammar-01?practice=quick')
  assert.equal(quickPracticeHref('de/co dau cach?x=1'), '/exams/de%2Fco%20dau%20cach%3Fx%3D1?practice=quick')

  assert.equal(clampPercent(-10), 0)
  assert.equal(clampPercent(120), 100)
  assert.equal(clampPercent(Number.NaN), 0)
  assert.equal(clampPercent(66.7), 66.7)

  assert.equal(formatAccuracy(0), '0%')
  assert.equal(formatAccuracy(100), '100%')
  assert.equal(formatDurationMinutes(300), '5 phút')
  assert.equal(formatDurationMinutes(15), '1 phút')
  assert.equal(formatDurationMinutes(0), '1 phút')
})

test('requireStatistics remains backwards compatible with legacy responses lacking topic analytics fields', () => {
  const legacyStatistics = {
    submittedCount: 24,
    averageScore: 6.25,
    totalSeconds: 7200,
    totalQuestions: 240,
    correctCount: 150,
    incorrectCount: 60,
    unansweredCount: 30,
    availableSubjects: ['english', 'math'],
    bySubject: [{ subject: 'english', submittedCount: 24, averageScore: 6.25 }],
    recentAttempts: [{ id: 'synthetic-1', title: 'Bài luyện tổng hợp 1', score: 6, submittedAt: '2026-12-18T05:00:00Z' }],
  }

  const accepted = requireStatistics(legacyStatistics)
  assert.equal(accepted, legacyStatistics)
  assert.equal(hasTopicAnalytics(legacyStatistics), false)
  assert.deepEqual(resolveWeakAreas(legacyStatistics), [])
  assert.equal(formatPace(legacyStatistics.avgSecondsPerQuestion), null)

  assert.throws(
    () => requireStatistics({ ...legacyStatistics, incorrectCount: undefined }),
    error => error instanceof ApiError && error.status === 502,
  )
  assert.throws(
    () => requireStatistics({ ...legacyStatistics, availableSubjects: undefined }),
    error => error instanceof ApiError && error.status === 502,
  )
})

test('hasTopicAnalytics and resolveWeakAreas handle empty, enriched, all-strong and fallback payloads', () => {
  assert.equal(hasTopicAnalytics(null), false)
  assert.equal(hasTopicAnalytics(undefined), false)
  assert.equal(hasTopicAnalytics({ byCategory: [] }), false)

  const categories = [
    {
      subject: 'english', category: 'grammar', submittedCount: 2, totalQuestions: 10,
      correctCount: 4, incorrectCount: 5, unansweredCount: 1, accuracyPercent: 40,
      averageScore: 4, avgSecondsPerQuestion: 42.5,
    },
    {
      subject: 'math', category: 'calculus', submittedCount: 1, totalQuestions: 10,
      correctCount: 7, incorrectCount: 3, unansweredCount: 0, accuracyPercent: 70,
      averageScore: 7, avgSecondsPerQuestion: 55,
    },
    {
      subject: 'english', category: 'reading', submittedCount: 1, totalQuestions: 10,
      correctCount: 9, incorrectCount: 1, unansweredCount: 0, accuracyPercent: 90,
      averageScore: 9, avgSecondsPerQuestion: 38,
    },
  ]

  assert.equal(hasTopicAnalytics({ byCategory: categories }), true)
  // Explicit empty weakAreas (all strong) is preserved
  assert.deepEqual(resolveWeakAreas({ byCategory: [categories[2]], weakAreas: [] }), [])
  // Explicit weakAreas with recommendations are returned directly
  const explicitWeak = [{
    ...categories[0],
    recommendedExams: [{
      id: 'eng-g-1', title: 'Đề ngữ pháp 1', subject: 'english',
      category: 'grammar', questionCount: 20, durationSeconds: 900,
    }],
  }]
  assert.deepEqual(resolveWeakAreas({ byCategory: categories, weakAreas: explicitWeak }), explicitWeak)
  // Fallback when byCategory exists without weakAreas
  const derived = resolveWeakAreas({ byCategory: categories })
  assert.deepEqual(derived.map(item => item.category), ['grammar', 'calculus'])
  assert.deepEqual(derived[0].recommendedExams, [])
})

test('safeSubjectLabel, safeSubjectTheme and safeCategoryLabel guard against inherited Object keys', () => {
  assert.equal(safeSubjectLabel('english'), 'Tiếng Anh')
  assert.equal(safeSubjectLabel('MATH'), 'Toán')
  assert.equal(safeSubjectLabel('__proto__'), '__proto__')
  assert.equal(safeSubjectLabel('toString'), 'toString')
  assert.equal(safeSubjectLabel('constructor'), 'constructor')

  assert.equal(safeSubjectTheme('physics'), 'physics')
  assert.equal(safeSubjectTheme('toString'), 'default')
  assert.equal(safeSubjectTheme('__proto__'), 'default')

  assert.equal(safeCategoryLabel('grammar'), 'Ngữ pháp')
  assert.equal(safeCategoryLabel('calculus'), 'Giải tích & Hàm số')
  assert.equal(safeCategoryLabel('general'), 'Tổng hợp')
  assert.equal(safeCategoryLabel('toString'), 'toString')
})
