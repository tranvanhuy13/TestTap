import { test } from 'node:test'
import assert from 'node:assert/strict'
import { ActiveTime } from '../src/features/study-rhythm/activeTime.ts'
import { calendarDays, completedFor, dateKey, heatLevel, minutesLabel, secondsFor, summarize } from '../src/features/study-rhythm/model.ts'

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
