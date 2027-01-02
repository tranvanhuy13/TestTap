import test from 'node:test'
import assert from 'node:assert/strict'
import { practiceLabel } from '../src/lib/practice.ts'
import {
  fetchWrongQuestions,
  retryWrongByExam,
  retryWrongFromAttempt,
} from '../src/features/wrong-questions/api.ts'
import {
  isWrongQuestionExamGroup,
  isWrongQuestionItem,
  isWrongQuestionsResponse,
  retryWrongButtonLabel,
  timesMissedLabel,
  toggleExpandedExam,
  truncateStem,
  wrongNotebookSummary,
  wrongReasonLabel,
} from '../src/features/wrong-questions/model.ts'

test('practiceLabel formats retry_wrong mode cleanly alongside full and quick modes', () => {
  assert.equal(
    practiceLabel(
      {
        mode: 'retry_wrong',
        durationSeconds: 300,
        originalQuestionCount: 40,
        selectedQuestionCount: 5,
        percentage: 12.5,
        shuffleQuestions: false,
        shuffleOptions: false,
      },
      5,
    ),
    'Ôn câu sai · 5 phút · 5/40 câu',
  )
  assert.equal(
    practiceLabel(
      {
        mode: 'retry_wrong',
        durationSeconds: 45,
        originalQuestionCount: 10,
        selectedQuestionCount: 1,
        percentage: 10,
        shuffleQuestions: false,
        shuffleOptions: false,
      },
      1,
    ),
    'Ôn câu sai · 1 phút · 1/10 câu',
  )
  assert.equal(practiceLabel(undefined, 20), 'Nguyên đề · 20 câu')
})

test('validators accept valid notebook responses and reject incompatible fixture payloads', () => {
  const validItem = {
    questionId: 'q2',
    stem: 'Which sentence is grammatically correct?',
    timesMissed: 2,
    wasUnanswered: false,
  }
  const validGroup = {
    examId: 'eng-1',
    examTitle: 'Đề Anh 1',
    subject: 'english',
    category: 'grammar',
    contentFormat: 'plain',
    wrongCount: 1,
    lastAttemptId: 'att-1',
    lastSubmittedAt: '2026-12-20T05:00:00Z',
    canRetry: true,
    questions: [validItem],
  }
  const validResponse = {
    totalWrongQuestions: 1,
    totalExams: 1,
    availableSubjects: ['english'],
    items: [validGroup],
  }

  assert.equal(isWrongQuestionItem(validItem), true)
  assert.equal(isWrongQuestionExamGroup(validGroup), true)
  assert.equal(isWrongQuestionsResponse(validResponse), true)
  assert.equal(
    isWrongQuestionsResponse({
      totalWrongQuestions: 0,
      totalExams: 0,
      availableSubjects: [],
      items: [],
    }),
    true,
  )

  // Reject synthetic Statistics payload returned by account_ui_acceptance.py fixture server
  assert.equal(
    isWrongQuestionsResponse({
      submittedCount: 24,
      averageScore: 6.25,
      totalSeconds: 7200,
      totalQuestions: 240,
      correctCount: 150,
      incorrectCount: 60,
      unansweredCount: 30,
      availableSubjects: ['english', 'math'],
      bySubject: [],
      recentAttempts: [],
    }),
    false,
  )

  assert.equal(isWrongQuestionsResponse(null), false)
  assert.equal(isWrongQuestionsResponse([]), false)
  assert.equal(isWrongQuestionItem(null), false)
  assert.equal(isWrongQuestionItem({ ...validItem, timesMissed: 0 }), false)
  assert.equal(isWrongQuestionExamGroup(null), false)
  assert.equal(isWrongQuestionExamGroup({ ...validGroup, contentFormat: 'html' }), false)
  assert.equal(isWrongQuestionsResponse({ ...validResponse, totalWrongQuestions: -1 }), false)
})

test('display helpers format labels, summaries, stem truncation and expand toggles', () => {
  assert.equal(retryWrongButtonLabel(0), '')
  assert.equal(retryWrongButtonLabel(-2), '')
  assert.equal(retryWrongButtonLabel(4), 'Làm lại 4 câu sai')
  assert.equal(wrongReasonLabel(true), 'Bỏ trống')
  assert.equal(wrongReasonLabel(false), 'Làm sai')
  assert.equal(timesMissedLabel(1), 'Sai 1 lần')
  assert.equal(timesMissedLabel(3), 'Sai 3 lần')
  assert.equal(wrongNotebookSummary({ totalWrongQuestions: 7, totalExams: 2 }), '7 câu cần ôn · 2 đề')
  assert.equal(truncateStem('  Câu   hỏi\nngắn  ', 50), 'Câu hỏi ngắn')
  assert.equal(truncateStem('abcdefghij', 6), 'abcde…')

  const s0 = new Set(['exam-1'])
  const s1 = toggleExpandedExam(s0, 'exam-2')
  assert.deepEqual([...s1], ['exam-1', 'exam-2'])
  assert.deepEqual([...s0], ['exam-1'])
  const s2 = toggleExpandedExam(s1, 'exam-1')
  assert.deepEqual([...s2], ['exam-2'])
})

test('fetchWrongQuestions returns validated payload on 200 and falls back to null silently on errors or legacy responses', async () => {
  const originalFetch = globalThis.fetch
  const requestedUrls = []
  try {
    globalThis.fetch = async (url) => {
      requestedUrls.push(String(url))
      return new Response(
        JSON.stringify({
          totalWrongQuestions: 1,
          totalExams: 1,
          availableSubjects: ['math'],
          items: [
            {
              examId: 'math-1',
              examTitle: 'Đề Toán',
              subject: 'math',
              category: 'calculus',
              wrongCount: 1,
              lastAttemptId: 'a1',
              lastSubmittedAt: '2026-12-20T05:00:00Z',
              canRetry: true,
              questions: [{ questionId: 'q1', stem: 'Tính đạo hàm', timesMissed: 1, wasUnanswered: false }],
            },
          ],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      )
    }
    const ok = await fetchWrongQuestions('math')
    assert.equal(requestedUrls[0], '/api/me/wrong-questions?subject=math')
    assert.equal(ok?.totalWrongQuestions, 1)

    // 404 returns null without throwing
    globalThis.fetch = async () => new Response(JSON.stringify({ message: 'Not found' }), { status: 404 })
    assert.equal(await fetchWrongQuestions(''), null)

    // 200 with legacy Statistics payload returns null without throwing
    globalThis.fetch = async () =>
      new Response(JSON.stringify({ submittedCount: 5, availableSubjects: ['english'] }), { status: 200 })
    assert.equal(await fetchWrongQuestions(''), null)

    // Malformed JSON body returns null
    globalThis.fetch = async () => new Response('<html>not json</html>', { status: 200 })
    assert.equal(await fetchWrongQuestions(''), null)

    // Network/abort rejection returns null
    globalThis.fetch = async () => {
      throw new TypeError('network down')
    }
    assert.equal(await fetchWrongQuestions(''), null)
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('retryWrongFromAttempt and retryWrongByExam post to the expected endpoints', async () => {
  const originalFetch = globalThis.fetch
  const calls = []
  try {
    globalThis.fetch = async (url, init) => {
      calls.push({ url: String(url), method: init?.method, body: init?.body })
      return new Response(JSON.stringify({ id: 'new-attempt-1', questions: [] }), {
        status: 201,
        headers: { 'Content-Type': 'application/json' },
      })
    }
    const a1 = await retryWrongFromAttempt('att/123')
    assert.equal(a1.id, 'new-attempt-1')
    assert.deepEqual(calls[0], {
      url: '/api/attempts/att%2F123/retry-wrong',
      method: 'POST',
      body: undefined,
    })

    const a2 = await retryWrongByExam('exam-9')
    assert.equal(a2.id, 'new-attempt-1')
    assert.deepEqual(calls[1], {
      url: '/api/me/wrong-questions/retry',
      method: 'POST',
      body: JSON.stringify({ examId: 'exam-9' }),
    })
  } finally {
    globalThis.fetch = originalFetch
  }
})
