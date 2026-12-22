import { test } from 'node:test'
import assert from 'node:assert/strict'
import { ActiveTime } from '../src/features/study-rhythm/activeTime.ts'
import { calendarDays, calendarRange, calendarMonths, completedFor, dateKey, heatLevel, minutesLabel, secondsFor, summarize } from '../src/features/study-rhythm/model.ts'

const day = (date, completed = true, seconds = 900, validCompletion = true) => ({ date, activities: [{ id: date, title: 'Fixture', status: completed ? 'completed' : 'in-progress', activeSeconds: seconds, validCompletion }] })

test('active clock requires interaction, excludes hidden time, cuts off exactly at idle and drops suspended gaps', () => {
  const meter = new ActiveTime(0)
  assert.equal(meter.sample(5000, true), 0)
  meter.interact(5500)
  assert.equal(meter.sample(6000, true), .5)
  assert.equal(meter.sample(10000, false), 0)
  for (let now = 15000; now <= 65000; now += 5000) meter.sample(now, true)
  assert.equal(meter.sample(70000, true), .5)
  assert.equal(meter.active(70000), false)
  assert.equal(meter.inactiveSeconds(70000), 4.5)
  meter.interact(71000)
  assert.equal(meter.sample(72000, true), 1)
  assert.equal(meter.sample(100000, true), 0)
  meter.reset(101000)
  assert.equal(meter.sample(102000, true), 0)
})

test('UTC+7 crosses midnight independently of device timezone; Monday starts the week', () => {
  assert.equal(dateKey(new Date('2026-12-20T16:59:59Z')), '2026-12-20')
  assert.equal(dateKey(new Date('2026-12-20T17:00:00Z')), '2026-12-21')
  assert.equal(summarize([], '2026-12-20').weekStart, '2026-12-14')
  assert.equal(summarize([], '2026-12-21').weekStart, '2026-12-21')
})
test('unfinished and invalid completions record time but do not count as learning days', () => {
  const days = [day('2026-12-14'), day('2026-12-15'), day('2026-12-17'), day('2026-12-19', false), day('2026-12-20')]
  assert.deepEqual([summarize(days, '2026-12-20').learned, summarize(days, '2026-12-20').streak], [4, 1])
  assert.equal(secondsFor(days[3]), 900)
  assert.equal(completedFor(days[3]), 0)
  assert.equal(completedFor(day('2026-12-20', true, 900, false)), 0)
})
test('streak survives today until midnight and then resets; record crosses year boundary', () => {
  const days = [day('2026-12-30'), day('2026-12-31'), day('2027-01-01')]
  assert.equal(summarize(days, '2027-01-02').streak, 3)
  assert.equal(summarize(days, '2027-01-03').streak, 0)
  assert.equal(summarize(days, '2027-01-03').best, 3)
  assert.equal(summarize([...days, day('2027-01-04')], '2027-01-03').best, 3)
})
test('heat thresholds use active seconds and preserve sub-minute activity', () => {
  assert.deepEqual([0, 1, 59, 60, 899, 900, 1799, 1800, 3599, 3600, 7200].map(heatLevel), [0, 1, 1, 1, 1, 2, 2, 3, 3, 4, 4])
  assert.equal(minutesLabel(30), '<1 phút')
  assert.equal(minutesLabel(7200), '120 phút')
})
test('calendar covers leap year, empty state and duplicate completions', () => {
  assert.equal(calendarDays('2028-01-01', '2028-12-31').length, 366)
  assert.equal(summarize([], '2026-12-20').streak, 0)
  assert.equal(summarize([day('2026-12-20'), day('2026-12-20')], '2026-12-20').learned, 1)
})

test('Current includes both anniversary endpoints and clamps February 29', () => {
  assert.deepEqual(calendarRange('2026-12-22', 'current'), { start: '2025-12-22', end: '2026-12-22' })
  assert.deepEqual(calendarRange('2024-02-29', 'current'), { start: '2023-02-28', end: '2024-02-29' })
  assert.equal(calendarDays(...Object.values(calendarRange('2026-12-22', 'current'))).length, 366)
  assert.equal(calendarDays(...Object.values(calendarRange('2025-02-28', 'current'))).length, 367)
})
test('full years retain every month including leap-century rules and no duplicate dates', () => {
  for (const [year, length, february] of [[1900,365,28],[2000,366,29],[2024,366,29],[2025,365,28],[2026,365,28]]) {
    const { start, end } = calendarRange('2026-12-22', String(year))
    const months = calendarMonths(start, end)
    assert.equal(months.length, 12)
    assert.deepEqual(months.map(m=>m.dates.length), [31,february,31,30,31,30,31,31,30,31,30,31])
    const dates = months.flatMap(m=>m.dates)
    assert.equal(dates.length, length)
    assert.equal(new Set(dates).size, length)
    assert.equal(dates[0], `${year}-01-01`)
    assert.equal(dates.at(-1), `${year}-12-31`)
  }
  const months = calendarMonths('2025-12-22', '2026-12-22')
  assert.equal(months.length, 13)
  assert.equal(months[0].dates.length, 10)
  assert.equal(months.at(-1).dates.length, 22)
})
