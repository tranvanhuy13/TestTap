import { dateKey } from './model'
import type { MockScenario, StudyRhythmData } from './types'

// No real adapter yet: /me/statistics only reports wall-clock elapsed time on
// submitted attempts, without certified completions or per-day active practice.
export async function loadStudyRhythm(scenario: MockScenario, signal: AbortSignal): Promise<StudyRhythmData> {
  await new Promise<void>((resolve, reject) => {
    const abort = () => { clearTimeout(timer); reject(new DOMException('Aborted', 'AbortError')) }
    const timer = setTimeout(() => { signal.removeEventListener('abort', abort); resolve() }, 350)
    if (signal.aborted) abort()
    else signal.addEventListener('abort', abort, { once: true })
  })
  if (scenario === 'error') throw new Error('Lỗi tải dữ liệu minh họa. Bạn có thể thử lại hoặc chọn trạng thái khác.')
  const { createFixture } = await import('./fixture')
  return createFixture(dateKey(new Date()), scenario === 'empty')
}
