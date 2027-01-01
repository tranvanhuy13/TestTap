import type { ExamFormat } from '../types'

export type SubjectKey =
  | 'english'
  | 'math'
  | 'physics'
  | 'chemistry'
  | 'biology'
  | 'history'
  | 'geography'

export const SUBJECT_KEYS: readonly SubjectKey[] = [
  'english',
  'math',
  'physics',
  'chemistry',
  'biology',
  'history',
  'geography',
]

export const SUBJECT_LABELS: Record<SubjectKey, string> = {
  english: 'Tiếng Anh',
  math: 'Toán',
  physics: 'Vật lý',
  chemistry: 'Hóa học',
  biology: 'Sinh học',
  history: 'Lịch sử',
  geography: 'Địa lý',
}

export const SUBJECT_TOPICS: Record<SubjectKey, { id: string; label: string }[]> = {
  english: [
    { id: 'reading', label: 'Đọc hiểu' },
    { id: 'grammar', label: 'Ngữ pháp' },
    { id: 'vocabulary', label: 'Từ vựng' },
  ],
  math: [
    { id: 'calculus', label: 'Giải tích & Hàm số' },
    { id: 'algebra', label: 'Đại số & Số phức' },
    { id: 'geometry', label: 'Hình học & Oxyz' },
    { id: 'probability', label: 'Tổ hợp & Xác suất' },
  ],
  physics: [
    { id: 'mechanics', label: 'Dao động & Sóng cơ' },
    { id: 'electricity', label: 'Điện xoay chiều & Từ trường' },
    { id: 'optics', label: 'Sóng ánh sáng & Lượng tử' },
    { id: 'nuclear', label: 'Vật lý hạt nhân' },
  ],
  chemistry: [
    { id: 'organic', label: 'Hóa hữu cơ' },
    { id: 'inorganic', label: 'Hóa vô cơ & Kim loại' },
    { id: 'equilibrium', label: 'Điện li & Cân bằng' },
    { id: 'electrochemistry', label: 'Điện hóa & Ăn mòn' },
  ],
  biology: [
    { id: 'genetics', label: 'Di truyền học' },
    { id: 'evolution', label: 'Tiến hóa & Sinh thái' },
  ],
  history: [
    { id: 'vietnam_history', label: 'Lịch sử Việt Nam' },
    { id: 'world_history', label: 'Lịch sử Thế giới' },
  ],
  geography: [
    { id: 'physical_geo', label: 'Địa lý tự nhiên' },
    { id: 'economic_geo', label: 'Địa lý kinh tế - xã hội' },
  ],
}

const TOPIC_LABELS: Record<string, string> = {
  general: 'Tổng hợp',
  ...Object.fromEntries(Object.values(SUBJECT_TOPICS).flat().map(topic => [topic.id, topic.label])),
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

export function topicLabel(topic?: string): string {
  if (!topic) return 'Tổng hợp'
  const normalized = topic.trim().toLowerCase()
  return Object.hasOwn(TOPIC_LABELS, normalized) ? TOPIC_LABELS[normalized] : topic
}

export function subjectTopics(subject?: string): { id: string; label: string }[] {
  const key = subjectTheme(subject)
  if (key === 'default') return []
  return SUBJECT_TOPICS[key]
}

export function examFormatLabel(format?: ExamFormat, durationSeconds?: number): string {
  if (format === 'full_exam') return 'Đề thi thử'
  if (format === 'topic_practice') return 'Chuyên đề'
  if (format === 'quick_drill') return 'Ôn nhanh'
  if (durationSeconds !== undefined && durationSeconds >= 2400) return 'Đề thi thử'
  return 'Ôn nhanh'
}

export function resolveLibrarySubjects(
  exams: { subject?: string }[],
  apiSubjects?: { id: string }[] | null,
): string[] {
  const ordered: string[] = []
  const seen = new Set<string>()
  const push = (value?: string) => {
    const normalized = (value ?? '').trim().toLowerCase()
    if (!normalized || seen.has(normalized)) return
    seen.add(normalized)
    ordered.push(normalized)
  }
  const base = apiSubjects && apiSubjects.length > 0 ? apiSubjects.map(item => item.id) : SUBJECT_KEYS
  for (const id of base) push(id)
  for (const exam of exams) push(exam.subject ?? 'english')
  return ordered
}

export function countExamsBySubject(exams: { subject?: string }[]): Record<string, number> {
  const counts: Record<string, number> = {}
  for (const exam of exams) {
    const key = (exam.subject ?? 'english').trim().toLowerCase() || 'english'
    counts[key] = (counts[key] ?? 0) + 1
  }
  return counts
}
