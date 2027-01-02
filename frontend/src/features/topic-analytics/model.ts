import type { CategoryStat, Statistics, WeakArea } from '../../lib/api.ts'
import { SUBJECT_LABELS, topicLabel } from '../../lib/subjects.ts'

export type MasteryLevel = 'weak' | 'improving' | 'strong'

export interface MasteryStatus {
  level: MasteryLevel
  label: string
}

export const CRITICAL_ACCURACY_THRESHOLD = 60
export const WEAK_ACCURACY_THRESHOLD = 80
export const MAX_WEAK_AREAS = 3

export function clampPercent(value: number): number {
  if (!Number.isFinite(value)) return 0
  return Math.min(100, Math.max(0, value))
}

export function classifyMastery(accuracyPercent: number): MasteryStatus {
  if (!Number.isFinite(accuracyPercent) || accuracyPercent < CRITICAL_ACCURACY_THRESHOLD) {
    return { level: 'weak', label: 'Cần củng cố' }
  }
  if (accuracyPercent < WEAK_ACCURACY_THRESHOLD) {
    return { level: 'improving', label: 'Đang cải thiện' }
  }
  return { level: 'strong', label: 'Vững' }
}

export function formatAccuracy(accuracyPercent: number): string {
  return `${clampPercent(accuracyPercent).toLocaleString('vi-VN', { maximumFractionDigits: 1 })}%`
}

export function formatPace(secondsPerQuestion: number | null | undefined): string | null {
  if (secondsPerQuestion == null || !Number.isFinite(secondsPerQuestion) || secondsPerQuestion < 0) {
    return null
  }
  if (secondsPerQuestion === 0) return '0 giây/câu'
  if (secondsPerQuestion < 1) return '<1 giây/câu'
  const rounded = Math.round(secondsPerQuestion)
  if (rounded < 60) return `~${rounded} giây/câu`
  const minutes = Math.floor(rounded / 60)
  const remainder = rounded % 60
  if (remainder === 0) return `~${minutes} phút/câu`
  return `~${minutes} phút ${remainder} giây/câu`
}

export function formatDurationMinutes(durationSeconds: number): string {
  if (!Number.isFinite(durationSeconds) || durationSeconds <= 0) return '1 phút'
  return `${Math.max(1, Math.round(durationSeconds / 60))} phút`
}

export function quickPracticeHref(examId: string): string {
  return `/exams/${encodeURIComponent(examId)}?practice=quick`
}

export function hasTopicAnalytics(data: Pick<Statistics, 'byCategory'> | null | undefined): boolean {
  return Array.isArray(data?.byCategory) && data.byCategory.length > 0
}

export function resolveWeakAreas(
  data: Pick<Statistics, 'byCategory' | 'weakAreas'> | null | undefined,
): WeakArea[] {
  if (Array.isArray(data?.weakAreas)) return data.weakAreas
  if (!Array.isArray(data?.byCategory)) return []
  return data.byCategory
    .filter((item: CategoryStat) => item.totalQuestions > 0 && item.accuracyPercent < WEAK_ACCURACY_THRESHOLD)
    .slice(0, MAX_WEAK_AREAS)
    .map(item => ({ ...item, recommendedExams: [] }))
}

export function safeSubjectTheme(subject?: string): string {
  const normalized = (subject ?? 'english').trim().toLowerCase()
  return Object.hasOwn(SUBJECT_LABELS, normalized) ? normalized : 'default'
}

export function safeSubjectLabel(subject?: string): string {
  const raw = (subject ?? '').trim()
  if (!raw) return SUBJECT_LABELS.english
  const normalized = raw.toLowerCase()
  return Object.hasOwn(SUBJECT_LABELS, normalized)
    ? SUBJECT_LABELS[normalized as keyof typeof SUBJECT_LABELS]
    : raw
}

export function safeCategoryLabel(category?: string): string {
  return topicLabel(category)
}
