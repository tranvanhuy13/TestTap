import { request } from '../../lib/api'
import type { StudyRhythmData, StudyHeartbeat, HeartbeatResult } from './types'

export const fetchStudyRhythm = (year: number | undefined, signal: AbortSignal) => request<StudyRhythmData>(
  `/me/study-rhythm${year === undefined ? '' : `?year=${year}`}`, { signal })

export const sendHeartbeat = (id: string, body: StudyHeartbeat) => request<HeartbeatResult>(
  `/attempts/${encodeURIComponent(id)}/study-heartbeat`, { method: 'POST', body: JSON.stringify(body), keepalive: true, signal: AbortSignal.timeout(4000) })
