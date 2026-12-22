/** Backend must certify completions and measure active practice, never wall-clock time. */
export interface StudyActivity {
  id: string
  title: string
  activeSeconds: number
  status: 'completed' | 'in-progress' | 'ended'
  validCompletion: boolean
}
export interface StudyDay { date: string; activities: StudyActivity[] }
export interface StudyRhythmData {
  source: 'mock' | 'server'
  today: string
  days: StudyDay[]
  year?: number
  availableYears?: number[]
  summary?: { weekStart: string; weekDays: string[]; learned: number; streak: number; best: number }
}
export type MockScenario = 'populated' | 'empty' | 'error'

export interface StudyHeartbeat { stream: string; sequence: number; activeSeconds: number; inactiveSeconds: number; release: boolean }
export interface HeartbeatResult { accepted: boolean; creditedSeconds: number; reason?: 'busy' | 'duplicate' | 'ended' }
