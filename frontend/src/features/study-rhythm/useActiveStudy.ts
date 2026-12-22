import { useEffect, useRef, useState } from 'react'
import { ApiError } from '../../lib/api'
import { ActiveTime } from './activeTime'
import { sendHeartbeat } from './api'

export function useActiveStudy(id: string, enabled: boolean) {
  const [status, setStatus] = useState('Thời gian học bắt đầu khi bạn tương tác trong bài.')
  const flushRef = useRef<() => Promise<void>>(async () => {})
  useEffect(() => {
    if (!enabled) return
    let stream = crypto.randomUUID()
    const meter = new ActiveTime(performance.now())
    let sequence = 0, disposed = false, stopped = false, acquired = false
    let inFlight: Promise<void> | null = null
    const visible = () => document.visibilityState === 'visible' && document.hasFocus() && navigator.onLine
    let wasVisible = visible()
    const update = (message: string) => { if (!disposed) setStatus(message) }
    async function send(seconds: number, release: boolean, inactiveSeconds: number) {
      try {
        const result = await sendHeartbeat(id, { stream, sequence: sequence++, activeSeconds: seconds, inactiveSeconds, release })
        acquired = result.accepted && !release
        if (result.reason === 'ended') stopped = true
        if (!result.accepted) meter.reset(performance.now())
        if (result.reason === 'duplicate') { stream = crypto.randomUUID(); sequence = 0 }
        update(result.reason === 'busy' ? 'Một tab khác đang ghi thời gian. Tiếp tục tương tác để thử lại.'
          : result.reason === 'ended' ? 'Bài đã kết thúc.'
          : release ? 'Đã tạm dừng đo thời gian học.' : 'Đang ghi thời gian học chủ động.')
      } catch (error) {
        acquired = false
        meter.reset(performance.now())
        if (error instanceof ApiError && [401, 404].includes(error.status)) stopped = true
        update('Chưa ghi được thời gian học. Khoảng mất kết nối không được cộng bù.')
      } finally {
        // A released stream is permanently retired, even if its ACK was lost.
        if (release) { stream = crypto.randomUUID(); sequence = 0 }
      }
    }
    function pump(release = false, finalVisible = wasVisible): Promise<void> {
      const now = performance.now()
      const seconds = meter.sample(now, finalVisible && navigator.onLine)
      if (stopped || inFlight) return inFlight ?? Promise.resolve()
      if (!navigator.onLine || (!meter.active(now) && !acquired)) return Promise.resolve()
      const pause = release || !meter.active(now) || !visible()
      inFlight = send(seconds, pause, meter.inactiveSeconds(now)).finally(() => { inFlight = null })
      return inFlight
    }
    const flush = async () => {
      // Serialize a terminal packet behind any heartbeat before grading/unmount.
      if (inFlight) await inFlight
      await pump(true)
      meter.reset(performance.now())
    }
    flushRef.current = flush
    function interact(event: Event) {
      if (!event.isTrusted || !visible() || stopped) return
      const now = performance.now()
      const starting = !meter.active(now)
      meter.interact(now)
      wasVisible = true
      if (starting) void pump()
    }
    function visibility() {
      const next = visible()
      if (!next) { void flush(); meter.reset(performance.now()) }
      else meter.reset(performance.now())
      wasVisible = next
    }
    const events = ['pointerdown', 'pointermove', 'keydown', 'wheel', 'touchstart']
    for (const event of events) window.addEventListener(event, interact, { passive: true })
    for (const event of ['blur', 'focus', 'online', 'offline', 'pagehide']) window.addEventListener(event, visibility)
    document.addEventListener('visibilitychange', visibility)
    const interval = window.setInterval(() => { void pump(false, visible()) }, 5000)
    return () => {
      disposed = true
      window.clearInterval(interval)
      for (const event of events) window.removeEventListener(event, interact)
      for (const event of ['blur', 'focus', 'online', 'offline', 'pagehide']) window.removeEventListener(event, visibility)
      document.removeEventListener('visibilitychange', visibility)
      void flush()
      flushRef.current = async () => {}
    }
  }, [id, enabled])
  return { status, flush: () => flushRef.current() }
}
