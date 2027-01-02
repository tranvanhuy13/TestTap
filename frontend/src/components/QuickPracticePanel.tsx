import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, Clock3, Shuffle } from 'lucide-react'
import { api, ApiError } from '../lib/api'
import { StudyModeEntry } from '../features/study-mode/StudyModeEntry'
import type { Exam, PracticeMinutes } from '../types'

export function QuickPracticePanel({ exam, preferQuick, refresh }: { exam: Exam; preferQuick: boolean; refresh: () => void }) {
  const options = (exam.practiceOptions ?? []).filter(option => option.durationMinutes * 60 < exam.durationSeconds)
  const firstQuick = options.find(option => option.available)?.durationMinutes ?? null
  const initialMinutes = preferQuick ? firstQuick : null
  const [minutes, setMinutes] = useState<PracticeMinutes | null>(initialMinutes)
  const [shuffleQuestions, setShuffleQuestions] = useState(initialMinutes !== null && exam.shuffleQuestionsAvailable === true)
  const [shuffleOptions, setShuffleOptions] = useState(initialMinutes !== null && exam.shuffleOptionsAvailable === true)
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [stale, setStale] = useState(false)
  const navigate = useNavigate()
  const heading = useRef<HTMLHeadingElement>(null)
  const lock = useRef(false)
  useEffect(() => { if (preferQuick) heading.current?.focus() }, [preferQuick])
  const selected = options.find(option => option.durationMinutes === minutes)
  const count = minutes === null ? exam.questionCount : selected?.questionCount ?? 0
  const percentage = exam.questionCount ? Math.round(count / exam.questionCount * 1000) / 10 : 0
  function choose(value: PracticeMinutes | null) {
    setMinutes(value)
    setShuffleQuestions(value !== null && exam.shuffleQuestionsAvailable === true)
    setShuffleOptions(value !== null && exam.shuffleOptionsAvailable === true)
    setError('')
  }
  async function start() {
    if (lock.current || stale || minutes !== null && !selected?.available) return
    lock.current = true; setBusy(true); setError('')
    try {
      const attempt = await api.start(exam.id, {
        mode: minutes === null ? 'full' : 'quick',
        ...(minutes === null ? {} : { durationMinutes: minutes }),
        shuffleQuestions, shuffleOptions, expectedVersion: exam.version,
      })
      navigate(`/attempts/${attempt.id}`)
    } catch (failure) {
      setError((failure as Error).message)
      if (failure instanceof ApiError && failure.status === 409) setStale(true)
      lock.current = false; setBusy(false)
    }
  }
  return <aside className="start-panel quick-practice-panel" aria-labelledby="practice-heading">
    <div className="practice-kicker"><Clock3 size={16} aria-hidden="true" />THEO NHỊP CỦA BẠN</div>
    <h2 id="practice-heading" tabIndex={-1} ref={heading}>Chọn thời gian luyện</h2>
    <p>Không cần đăng nhập. Đồng hồ bắt đầu khi máy chủ tạo lượt làm.</p>
    <fieldset className="practice-duration" disabled={busy || stale}>
      <legend>Thời lượng làm bài</legend>
      <label className={`practice-duration-option practice-full${minutes === null ? ' selected' : ''}`}>
        <input type="radio" name="practice-duration" value="full" checked={minutes === null} onChange={() => choose(null)} />
        <span><strong>Nguyên đề</strong><small>{exam.durationSeconds / 60} phút · {exam.questionCount} câu</small></span>
      </label>
      <div className="practice-duration-grid">{options.map(option => <label key={option.durationMinutes} className={`practice-duration-option${minutes === option.durationMinutes ? ' selected' : ''}${!option.available ? ' unavailable' : ''}`}>
        <input type="radio" name="practice-duration" value={option.durationMinutes} checked={minutes === option.durationMinutes} disabled={!option.available} aria-describedby={!option.available ? `practice-reason-${option.durationMinutes}` : undefined} onChange={() => choose(option.durationMinutes)} />
        <span><strong>{option.durationMinutes} phút</strong><small>{option.available ? `${option.questionCount} câu` : 'Chưa phù hợp'}</small></span>
      </label>)}</div>
    </fieldset>
    {options.filter(option => !option.available).map(option => <p className="practice-availability" key={option.durationMinutes} id={`practice-reason-${option.durationMinutes}`}><strong>{option.durationMinutes} phút:</strong> {option.reason || 'Nhóm câu nhỏ nhất cần thời lượng dài hơn.'}</p>)}
    {!options.length ? <p className="practice-availability">{exam.practiceOptions ? 'Đề này chưa có mốc luyện ngắn hơn phù hợp. Bạn vẫn có thể làm nguyên đề.' : 'Luyện nhanh chưa khả dụng cho đề này. Bạn vẫn có thể làm nguyên đề.'}</p> : null}
    <div className="practice-preview" aria-live="polite" aria-atomic="true"><strong>{minutes ?? exam.durationSeconds / 60} phút · {count}/{exam.questionCount} câu</strong><span>{percentage.toLocaleString('vi-VN')}% đề gốc{minutes !== null ? ' · Chọn câu ngẫu nhiên' : ''}</span></div>
    {minutes !== null ? <p className="practice-group-note">Giữ nguyên nhóm câu dùng chung đoạn đọc. Số câu được tính theo thời lượng đề gốc và có thể làm tròn theo nhóm.</p> : null}
    <fieldset className="practice-shuffle" disabled={busy || stale}>
      <legend><Shuffle size={15} aria-hidden="true" />Cách sắp xếp</legend>
      <label><input type="checkbox" checked={shuffleQuestions} disabled={exam.shuffleQuestionsAvailable !== true} onChange={event => setShuffleQuestions(event.target.checked)} /><span>Trộn thứ tự câu hỏi</span></label>
      <label><input type="checkbox" checked={shuffleOptions} disabled={exam.shuffleOptionsAvailable !== true} onChange={event => setShuffleOptions(event.target.checked)} /><span>Đảo thứ tự đáp án</span></label>
    </fieldset>
    {exam.shuffleQuestionsAvailable !== true || exam.shuffleOptionsAvailable !== true ? <p className="practice-availability">Chỉ bật trộn cho nội dung đã được duyệt phù hợp. Mục bị khóa sẽ giữ thứ tự gốc để bảo toàn ý nghĩa.</p> : null}
    <p className="practice-fixed-note">Bộ câu và thứ tự được giữ nguyên khi tải lại trang. Đáp án và lời giải chỉ hiện sau khi nộp.</p>
    {error ? <p className="inline-error" role="alert">{error}</p> : null}
    {stale ? <button className="button button-secondary full-width" onClick={refresh}>Tải lại cấu hình đề</button> : <button className="button button-primary full-width" onClick={() => void start()} disabled={busy || count === 0}>{busy ? 'Đang mở bài…' : minutes === null ? 'Bắt đầu làm bài' : 'Bắt đầu luyện nhanh'}<ArrowRight size={17} aria-hidden="true" /></button>}
    <StudyModeEntry exam={exam} disabled={busy || stale} />
  </aside>
}
