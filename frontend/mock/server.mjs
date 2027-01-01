import { createServer } from 'node:http'
import { randomUUID } from 'node:crypto'
import { exams, publicExam, publicQuestions } from './fixtures.mjs'
import { configure, practiceOptions } from './practice.mjs'

// Loopback development simulator, not the Python backend or a production auth system.
export function createMockServer({ now = () => Date.now(), catalog = exams } = {}) {
  const sessions = new Set()
  const attempts = new Map()
  return createServer(async (req, res) => {
    const send = (status, payload) => {
      res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' })
      res.end(JSON.stringify(payload))
    }
    try {
      const path = new URL(req.url, 'http://localhost').pathname
      let session = /(?:^|;\s*)testtap_demo=([a-f0-9-]+)/.exec(req.headers.cookie ?? '')?.[1]
      if (!session || !sessions.has(session)) {
        session = randomUUID()
        sessions.add(session)
        res.setHeader('Set-Cookie', `testtap_demo=${session}; HttpOnly; SameSite=Strict; Path=/`)
      }
      if (req.method === 'GET' && path === '/api/exams') return send(200, catalog.map(publicExam))
      const examMatch = /^\/api\/exams\/([a-z0-9-]+)$/.exec(path)
      if (req.method === 'GET' && examMatch) {
        const exam = catalog.find(item => item.id === examMatch[1])
        return exam ? send(200, { ...publicExam(exam), practiceOptions: practiceOptions(exam), shuffleQuestionsAvailable: true, shuffleOptionsAvailable: true }) : send(404, { message: 'Không tìm thấy bài luyện tập.' })
      }
      let body = {}
      if (req.method === 'POST' || req.method === 'PUT') {
        let raw = ''
        for await (const chunk of req) {
          raw += chunk
          if (raw.length > 10_000) return send(413, { message: 'Dữ liệu quá lớn.' })
        }
        body = raw ? JSON.parse(raw) : {}
        if (!body || typeof body !== 'object' || Array.isArray(body)) return send(400, { message: 'Dữ liệu không hợp lệ.' })
      }
      if (req.method === 'POST' && path === '/api/attempts') {
        const exam = catalog.find(item => item.id === body.examId)
        if (!exam) return send(404, { message: 'Không tìm thấy bài luyện tập.' })
        if (body.expectedVersion !== undefined && body.expectedVersion !== 1) return send(409, { message: 'Phiên bản đề đã thay đổi. Vui lòng xem lại cấu hình.' })
        const configuration = configure(exam, body)
        if (!configuration) return send(422, { message: 'Cấu hình luyện tập không hợp lệ.' })
        const attempt = { id: randomUUID(), owner: session, exam, ...configuration, answers: {}, startedAt: now(), endsAt: now() + configuration.practice.durationSeconds * 1000, result: null }
        attempts.set(attempt.id, attempt)
        return send(201, toPublic(attempt))
      }
      const match = /^\/api\/attempts\/([a-f0-9-]+)(?:\/(answers|submit|result))?$/.exec(path)
      if (!match) return send(404, { message: 'Không tìm thấy API mẫu.' })
      const attempt = attempts.get(match[1])
      if (!attempt || attempt.owner !== session) return send(404, { message: 'Phiên làm bài không còn trên API mẫu. Hãy bắt đầu bài mới.' })
      // The server, rather than the browser clock, decides expiry.
      if (now() >= attempt.endsAt && !attempt.result) grade(attempt)
      if (req.method === 'GET' && !match[2]) return send(200, toPublic(attempt))
      if (req.method === 'PUT' && match[2] === 'answers') {
        if (attempt.result) return send(409, { message: 'Lượt làm đã kết thúc. Hãy xem kết quả.' })
        const question = attempt.questions.find(item => item.id === body.questionId)
        if (!question?.options.some(option => option.id === body.optionId)) return send(400, { message: 'Câu hỏi hoặc lựa chọn không hợp lệ.' })
        attempt.answers[question.id] = body.optionId
        return send(200, { saved: true })
      }
      if (req.method === 'POST' && match[2] === 'submit') return send(200, grade(attempt))
      if (req.method === 'GET' && match[2] === 'result') return attempt.result ? send(200, attempt.result) : send(409, { message: 'Bài chưa nộp. Đáp án chưa được mở.' })
      return send(405, { message: 'Thao tác không được hỗ trợ.' })
    } catch (error) {
      return send(error instanceof SyntaxError ? 400 : 500, { message: error instanceof SyntaxError ? 'JSON không hợp lệ.' : 'API mẫu gặp lỗi. Hãy thử lại.' })
    }
  })
  function grade(attempt) {
    if (attempt.result) return attempt.result
    const reviewed = attempt.questions.map(question => ({ ...question, chosenOption: attempt.answers[question.id] ?? null }))
    const correct = reviewed.filter(question => question.chosenOption === question.correctOption).length
    const unanswered = reviewed.filter(question => !question.chosenOption).length
    attempt.result = {
      id: attempt.id, exam: publicExam(attempt.exam), questions: reviewed, passage: attempt.exam.passage, practice: attempt.practice,
      contentFormat: attempt.exam.contentFormat ?? 'plain',
      referenceSheet: attempt.exam.referenceSheet ?? null,
      gradingStatus: 'graded', maxScore: 10,
      correct, unanswered, incorrect: reviewed.length - correct - unanswered,
      score: Math.round(1000 * correct / reviewed.length) / 100,
      elapsedSeconds: Math.max(0, Math.floor((Math.min(now(), attempt.endsAt) - attempt.startedAt) / 1000)),
      submittedAt: new Date(Math.min(now(), attempt.endsAt)).toISOString(),
    }
    return attempt.result
  }
  function toPublic(attempt) {
    return {
      id: attempt.id, exam: publicExam(attempt.exam), passage: attempt.exam.passage,
      contentFormat: attempt.exam.contentFormat ?? 'plain',
      referenceSheet: attempt.exam.referenceSheet ?? null,
      questions: publicQuestions({ questions: attempt.questions }), practice: attempt.practice,
      answers: attempt.answers, startedAt: new Date(attempt.startedAt).toISOString(), endsAt: new Date(attempt.endsAt).toISOString(), serverNow: new Date(now()).toISOString(), submitted: Boolean(attempt.result),
    }
  }
}
