/** Backend must certify completions and measure active practice, never wall-clock time. */
export interface StudyActivity {
  id: string
  title: string
  activeSeconds: number
  status: 'completed' | 'in-progress'
  validCompletion: boolean
}
export interface StudyDay { date: string; activities: StudyActivity[] }
export interface StudyRhythmData {
  source: 'mock'
  today: string
  days: StudyDay[]
}
export type MockScenario = 'populated' | 'empty' | 'error'
