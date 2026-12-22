import { useCallback, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { Link } from 'react-router-dom'
import { CalendarDays, Check, Clock3, Flame, Users } from 'lucide-react'
import { ErrorState } from '../../components/UI'
import { ReportLoading } from '../../components/ReportLoading'
import { useResource } from '../../lib/useResource'
import { calendarDays, completedFor, heatLevel, minutesLabel, secondsFor, shiftDay, summarize, weekday } from './model'
import { loadStudyRhythm } from './service'
import type { MockScenario, StudyRhythmData } from './types'
import './study-rhythm.css'

const weekdays = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN']
const longDate = (date: string) => new Intl.DateTimeFormat('vi-VN', { dateStyle: 'full', timeZone: 'UTC' }).format(new Date(`${date}T00:00:00Z`))

export function StudyRhythm() {
  const [mock, setMock] = useState(false)
  const [scenario, setScenario] = useState<MockScenario>('populated')
  return <section className="study-rhythm" aria-label="Nhịp học">
    {!mock ? <div className="rhythm-card rhythm-unavailable"><CalendarDays size={28} aria-hidden="true" /><h2>Nhịp học của bạn</h2><p>Chưa có dữ liệu Nhịp học từ API. Thống kê hiện tại chưa có thời gian làm bài chủ động và bài đang làm theo ngày.</p><p>Bạn có thể xem bản minh họa giao diện, tách biệt với thống kê tài khoản.</p><button className="button button-secondary" onClick={() => setMock(true)}>Xem bản minh họa</button></div> : <>
      <div className="rhythm-demo"><div><strong>Chế độ mock · Dữ liệu minh họa</strong><p>Không phải thống kê tài khoản của bạn. Không ghi nhận hoạt động hoặc lưu thay đổi.</p></div><label>Trạng thái minh họa<select value={scenario} onChange={event => setScenario(event.target.value as MockScenario)}><option value="populated">Có dữ liệu</option><option value="empty">Chưa có dữ liệu</option><option value="error">Lỗi tải</option></select></label><button className="button button-ghost" onClick={() => setMock(false)}>Đóng minh họa</button></div>
      <MockRhythm key={scenario} scenario={scenario} />
    </>}
  </section>
}

function MockRhythm({ scenario }: { scenario: MockScenario }) {
  const loader = useCallback((signal: AbortSignal) => loadStudyRhythm(scenario, signal), [scenario])
  const { data, error, retry } = useResource(loader)
  return error ? <ErrorState message={error} retry={retry} /> : !data ? <ReportLoading /> : <RhythmContent data={data} />
}

function RhythmContent({ data }: { data: StudyRhythmData }) {
  const { today, days } = data
  const summary = summarize(days, today)
  const currentYear = Number(today.slice(0, 4))
  const [year, setYear] = useState(currentYear)
  const [quarter, setQuarter] = useState(Math.ceil(Number(today.slice(5, 7)) / 3))
  const [selected, setSelected] = useState(today)
  const byDate = new Map(days.map(day => [day.date, day]))
  const yearDays = days.filter(day => day.date.startsWith(String(year)) && day.date <= today)
  const totalSeconds = yearDays.reduce((total, day) => total + secondsFor(day), 0)
  const totalCompleted = yearDays.reduce((total, day) => total + completedFor(day), 0)
  const chosen = byDate.get(selected)
  const chosenActivities = chosen?.activities ?? []
  const todayDay = byDate.get(today)
  const hasData = days.some(day => day.activities.length > 0)
  const detailRef = useRef<HTMLElement>(null)
  function selectDay(date: string) { setSelected(date) }
  function changeYear(value: number) {
    setYear(value)
    setQuarter(value === currentYear ? Math.ceil(Number(today.slice(5, 7)) / 3) : 1)
    setSelected(value === currentYear ? today : `${value}-01-01`)
  }
  return <>
    <div className="rhythm-metrics" aria-label="Chỉ số Nhịp học minh họa">
      {[
        { label: 'Ngày học tuần này', value: `${summary.learned} ngày`, note: 'Thứ Hai – Chủ nhật · Tuần hiện tại', icon: CalendarDays },
        { label: 'Bài hoàn thành', value: `${totalCompleted.toLocaleString('vi-VN')} bài`, note: `Bài hợp lệ · Năm ${year}`, icon: Check },
        { label: 'Streak hiện tại', value: `${summary.streak} ngày`, note: 'Theo bài hoàn thành · Hiện tại', icon: Flame },
        { label: 'Tổng thời gian học', value: `${Math.floor(totalSeconds / 3600).toLocaleString('vi-VN')} giờ`, note: `${Math.floor(totalSeconds % 3600 / 60)} phút · Năm ${year}`, icon: Clock3 },
      ].map(({ label, value, note, icon: Icon }, index) => <div className={`rhythm-card ${index < 2 ? 'rhythm-priority' : ''}`} key={label}><span><Icon size={16} aria-hidden="true" />{label}</span><strong>{value}</strong><small>{note}</small></div>)}
    </div>
    {!hasData ? <div className="rhythm-empty"><h2>Mỗi bài hoàn thành là một bước tiến</h2><p>Chưa có hoạt động trong bộ dữ liệu minh họa này. Hoàn thành một bài luyện hợp lệ để ghi nhận ngày học.</p><Link className="button button-primary" to="/">Chọn bài luyện tập</Link></div> : null}
    <section className="rhythm-week" aria-labelledby="week-title"><div><h2 id="week-title">Tuần này bạn đã học {summary.learned} ngày</h2><p className="rhythm-secondary">Streak: {summary.streak} ngày · Kỷ lục: {summary.best} ngày</p><div className="rhythm-week-days">{summary.weekDays.map((date, index) => <div key={date}><span>{weekdays[index]}</span><button disabled={date > today} className={completedFor(byDate.get(date)) ? 'is-complete' : ''} aria-label={`${longDate(date)}: ${completedFor(byDate.get(date))} bài hoàn thành`} aria-pressed={selected === date} onClick={() => { selectDay(date); detailRef.current?.focus() }}>{date.slice(-2)}{completedFor(byDate.get(date)) ? <Check size={12} aria-hidden="true" /> : null}</button></div>)}</div><p className="rhythm-secondary">Dấu ✓: ngày có ít nhất một bài hoàn thành hợp lệ.</p></div><div><p><strong>Hôm nay: {minutesLabel(secondsFor(todayDay))} · {completedFor(todayDay)} bài hoàn thành</strong></p><p>Một bài vừa sức, một bước tiến. Nghỉ một ngày không xóa lịch sử học.</p><Link className="button button-primary" to="/">Chọn bài luyện tập</Link><p className="rhythm-secondary">Bài minh họa đang làm không mở được thành lượt làm thật.</p></div></section>
    <section className="rhythm-card rhythm-calendar" aria-labelledby="calendar-title"><div className="rhythm-calendar-heading"><div><h2 id="calendar-title">Lịch học của bạn</h2><p>{minutesLabel(totalSeconds)} làm bài trong năm {year} · Bao gồm thời gian bài đang làm</p></div><label>Năm<select value={year} onChange={event => changeYear(Number(event.target.value))}>{[currentYear, currentYear - 1].map(value => <option key={value} value={value}>{value}</option>)}</select></label><label className="rhythm-quarter">Quý<select value={quarter} onChange={event => { const next = Number(event.target.value); setQuarter(next); setSelected(`${year}-${String((next - 1) * 3 + 1).padStart(2, '0')}-01`) }}>{[1, 2, 3, 4].map(value => <option key={value} value={value} disabled={year === currentYear && value > Math.ceil(Number(today.slice(5, 7)) / 3)}>Quý {value}</option>)}</select></label></div>
      <div className="rhythm-year-view"><HeatCalendar start={`${year}-01-01`} end={`${year}-12-31`} today={today} selected={selected} byDate={byDate} onSelect={selectDay} /></div>
      <div className="rhythm-quarter-view"><HeatCalendar key={`${year}-${quarter}`} start={`${year}-${String((quarter - 1) * 3 + 1).padStart(2, '0')}-01`} end={shiftDay(quarter === 4 ? `${year + 1}-01-01` : `${year}-${String(quarter * 3 + 1).padStart(2, '0')}-01`, -1)} today={today} selected={selected} byDate={byDate} onSelect={selectDay} /></div>
      <ul className="rhythm-legend" aria-label="Thời gian học theo màu">{['0 phút', '1–14 phút', '15–29 phút', '30–59 phút', '≥60 phút'].map((label, level) => <li key={label}><i className={`heat-level-${level}`} aria-hidden="true" />{label}</li>)}</ul><p>Màu chỉ thể hiện thời gian làm bài, không đánh giá chất lượng học. Hoạt động dưới 1 phút dùng mức màu đầu.</p><p>Ngày tương lai để trống. Chạm hoặc chọn ngày; dùng phím mũi tên để di chuyển, Home/End để đến đầu/cuối tuần, Enter/Space để xem.</p>
    </section>
    <div className="rhythm-details"><section ref={detailRef} tabIndex={-1} className="rhythm-card" aria-labelledby="day-title"><div aria-live="polite" aria-atomic="true"><h2 id="day-title">{longDate(selected)}</h2><strong className="rhythm-day-time">{minutesLabel(secondsFor(chosen))} làm bài</strong><p>{completedFor(chosen)} bài hoàn thành hợp lệ · {chosenActivities.filter(item => item.status === 'in-progress').length} bài đang làm</p></div>{!chosenActivities.length ? <p>Chưa có hoạt động làm bài trong ngày này.</p> : <ul className="rhythm-activities">{chosenActivities.map(item => <li key={item.id}><strong>{item.title}</strong><span>{minutesLabel(item.activeSeconds)} · {item.status === 'completed' ? item.validCompletion ? 'Đã hoàn thành hợp lệ' : 'Chưa đủ điều kiện ghi nhận ngày học' : 'Đang làm'}</span></li>)}</ul>}<p className="rhythm-duet"><Users size={17} aria-hidden="true" />Duet <span>Sắp ra mắt</span></p></section><section className="rhythm-card rhythm-rules"><h2>Hai cách ghi nhận riêng biệt</h2><p><strong>Ngày học và streak:</strong> hoàn thành ít nhất một bài luyện hợp lệ, do server xác nhận.</p><p><strong>Thời gian học:</strong> thời gian làm bài chủ động, gồm cả bài đang làm. Chỉ mở website, xem thư viện hoặc kết quả không được tính.</p><p>Ngày có màu chưa chắc đã tăng streak. Hôm nay chưa hoàn thành bài vẫn giữ chuỗi kết thúc hôm qua đến hết ngày.</p><p>Ngày theo UTC+7 · Tuần từ thứ Hai đến Chủ nhật. Áp dụng cho cả người dùng và admin theo tài khoản cá nhân.</p></section></div>
  </>
}

function HeatCalendar({ start, end, today, selected, byDate, onSelect }: { start: string; end: string; today: string; selected: string; byDate: Map<string, StudyRhythmData['days'][number]>; onSelect: (date: string) => void }) {
  const dates = calendarDays(start, end)
  const offset = weekday(start)
  const columns = Math.ceil((dates.length + offset) / 7)
  const last = end < today ? end : today
  const [focused, setFocused] = useState('')
  const active = focused >= start && focused <= last ? focused : selected >= start && selected <= last ? selected : start
  const refs = useRef(new Map<string, HTMLButtonElement>())
  function navigate(event: KeyboardEvent<HTMLButtonElement>, date: string) {
    const delta = ({ ArrowUp: -1, ArrowDown: 1, ArrowLeft: -7, ArrowRight: 7, Home: -weekday(date), End: 6 - weekday(date) } as Record<string, number>)[event.key]
    if (delta === undefined) return
    event.preventDefault()
    const next = shiftDay(date, delta)
    const target = next < start ? start : next > last ? last : next
    setFocused(target); refs.current.get(target)?.focus()
  }
  return <div className="rhythm-heat-scroll"><div className="rhythm-months" style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}>{dates.filter(date => date.endsWith('-01')).map(date => <span key={date} style={{ gridColumn: Math.floor((dates.indexOf(date) + offset) / 7) + 1 }}>Th {Number(date.slice(5, 7))}</span>)}</div><div className="rhythm-heat-layout"><div className="rhythm-day-labels" aria-hidden="true">{weekdays.map(day => <span key={day}>{day}</span>)}</div><div className="rhythm-heat" role="group" aria-label="Lịch thời gian làm bài theo ngày" style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}>{Array.from({ length: offset }, (_, index) => <span key={`pad-${index}`} />)}{dates.map(date => {
    const seconds = secondsFor(byDate.get(date))
    return <button key={date} ref={node => { if (node) refs.current.set(date, node); else refs.current.delete(date) }} type="button" disabled={date > today} tabIndex={date === active ? 0 : -1} aria-pressed={selected === date} aria-controls="day-title" aria-label={`${longDate(date)}: ${minutesLabel(seconds)}, ${completedFor(byDate.get(date))} bài hoàn thành hợp lệ`} className={`heat-level-${heatLevel(seconds)} ${selected === date ? 'heat-selected' : ''}`} onFocus={() => setFocused(date)} onKeyDown={event => navigate(event, date)} onClick={() => onSelect(date)} title={`${longDate(date)} · ${minutesLabel(seconds)}`} />
  })}</div></div></div>
}
