import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, BookOpenCheck } from 'lucide-react'
import type { Exam } from '../../types'
import { createStudySession } from './api'
import './study-mode.css'

export function StudyModeEntry({ exam, disabled = false }: { exam: Exam; disabled?: boolean }) {
  const canShuffleQuestions = exam.shuffleQuestionsAvailable === true
  const canShuffleOptions = exam.shuffleOptionsAvailable === true
  const [shuffleQuestions, setShuffleQuestions] = useState(false)
  const [shuffleOptions, setShuffleOptions] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const lock = useRef(false)
  const navigate = useNavigate()

  async function startStudy() {
    if (lock.current || disabled || exam.questionCount <= 0) return
    lock.current = true
    setBusy(true)
    setError('')
    try {
      const session = await createStudySession({
        examId: exam.id,
        shuffleQuestions: canShuffleQuestions && shuffleQuestions,
        shuffleOptions: canShuffleOptions && shuffleOptions,
      })
      navigate(`/study/${session.id}`)
    } catch (failure) {
      setError((failure as Error).message)
      lock.current = false
      setBusy(false)
    }
  }

  return (
    <section className="study-entry" aria-labelledby="study-mode-heading">
      <div className="study-entry-card">
        <div className="study-entry-kicker">
          <BookOpenCheck size={14} aria-hidden="true" />
          HỌC CHẬM · HIỂU SÂU
        </div>
        <h3 id="study-mode-heading">Luyện chấm ngay từng câu</h3>
        <p className="study-entry-desc">
          Không bấm giờ · Xem đáp án &amp; lời giải ngay sau khi chọn · Không tính vào thống kê thi thử
        </p>
        <div className="study-entry-shuffle" role="group" aria-label="Tùy chọn trộn cho chế độ luyện từng câu">
          <label>
            <input
              type="checkbox"
              checked={canShuffleQuestions && shuffleQuestions}
              disabled={disabled || busy || !canShuffleQuestions}
              onChange={event => setShuffleQuestions(event.target.checked)}
            />
            <span>Trộn thứ tự câu</span>
          </label>
          <label>
            <input
              type="checkbox"
              checked={canShuffleOptions && shuffleOptions}
              disabled={disabled || busy || !canShuffleOptions}
              onChange={event => setShuffleOptions(event.target.checked)}
            />
            <span>Đảo thứ tự đáp án</span>
          </label>
        </div>
        {error ? (
          <p className="inline-error" role="alert">
            {error}
          </p>
        ) : null}
        <button
          type="button"
          className="button button-secondary full-width study-entry-button"
          disabled={disabled || busy || exam.questionCount <= 0}
          onClick={() => void startStudy()}
        >
          {busy ? 'Đang mở chế độ luyện…' : 'Bắt đầu luyện từng câu'}
          <ArrowRight size={16} aria-hidden="true" />
        </button>
      </div>
    </section>
  )
}
