export type SubjectKey =
  | 'english'
  | 'math'
  | 'physics'
  | 'chemistry'
  | 'biology'
  | 'history'
  | 'geography'

export const SUBJECT_LABELS: Record<SubjectKey, string> = {
  english: 'Tiếng Anh',
  math: 'Toán',
  physics: 'Vật lý',
  chemistry: 'Hóa học',
  biology: 'Sinh học',
  history: 'Lịch sử',
  geography: 'Địa lý',
}

export function subjectTheme(subject?: string): SubjectKey | 'default' {
  const normalized = (subject ?? 'english').trim().toLowerCase()
  if (normalized in SUBJECT_LABELS) return normalized as SubjectKey
  return 'default'
}

export function subjectLabel(subject?: string): string {
  const raw = (subject ?? 'english').trim()
  const normalized = raw.toLowerCase()
  if (normalized in SUBJECT_LABELS) return SUBJECT_LABELS[normalized as SubjectKey]
  return raw || SUBJECT_LABELS.english
}
