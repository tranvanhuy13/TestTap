export const FEEDBACK_STORAGE_KEY = 'testtap.feedback.cooldown.v1'
export const FEEDBACK_MAX_COMMENT = 300

export interface FeedbackCriterion {
  id: 'ui_experience' | 'exam_quality' | 'explanation_clarity' | 'overall_satisfaction'
  label: string
  placeholder: string
}

export const FEEDBACK_CRITERIA: FeedbackCriterion[] = [
  {
    id: 'ui_experience',
    label: 'Giao diện & trải nghiệm làm bài',
    placeholder: 'Nhận xét về bố cục, nút bấm, thao tác chuyển câu…',
  },
  {
    id: 'exam_quality',
    label: 'Chất lượng đề thi',
    placeholder: 'Nhận xét về độ rõ ràng, độ khó hoặc nội dung câu hỏi…',
  },
  {
    id: 'explanation_clarity',
    label: 'Đáp án & lời giải',
    placeholder: 'Nhận xét về độ chính xác, mức độ chi tiết của lời giải…',
  },
  {
    id: 'overall_satisfaction',
    label: 'Góp ý thêm khác',
    placeholder: 'Mong muốn cải thiện hoặc đề xuất thêm tính năng…',
  },
]

export const STAR_LABELS: Record<number, string> = {
  1: 'Rất tệ',
  2: 'Chưa tốt',
  3: 'Bình thường',
  4: 'Tốt',
  5: 'Rất hài lòng',
}

export type CriteriaComments = Partial<Record<FeedbackCriterion['id'], string>>

export function cleanCriteriaComments(comments: CriteriaComments): Record<string, string> {
  const cleaned: Record<string, string> = {}
  for (const criterion of FEEDBACK_CRITERIA) {
    const raw = comments[criterion.id]
    if (typeof raw === 'string') {
      const trimmed = raw.trim().slice(0, FEEDBACK_MAX_COMMENT)
      if (trimmed) cleaned[criterion.id] = trimmed
    }
  }
  return cleaned
}

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export function isValidOptionalEmail(value: string): boolean {
  const trimmed = value.trim()
  if (!trimmed) return true
  return trimmed.length <= 254 && EMAIL_PATTERN.test(trimmed)
}

export interface LocalCooldownState {
  status: 'submitted' | 'dismissed'
  nextEligibleAt: string
  dismissCount?: number
}

export interface StorageLike {
  getItem(key: string): string | null
  setItem(key: string, value: string): void
}

export function isLocallyCooledDown(storage: StorageLike | null, nowMs = Date.now()): boolean {
  if (!storage) return false
  try {
    const raw = storage.getItem(FEEDBACK_STORAGE_KEY)
    if (!raw) return false
    const parsed = JSON.parse(raw) as Partial<LocalCooldownState>
    if (typeof parsed.nextEligibleAt !== 'string') return false
    const nextMs = Date.parse(parsed.nextEligibleAt)
    return Number.isFinite(nextMs) && nowMs < nextMs
  } catch {
    return false
  }
}

export function recordLocalCooldown(storage: StorageLike | null, state: LocalCooldownState): void {
  if (!storage) return
  try {
    storage.setItem(FEEDBACK_STORAGE_KEY, JSON.stringify({
      status: state.status,
      nextEligibleAt: state.nextEligibleAt,
      ...(typeof state.dismissCount === 'number' ? { dismissCount: state.dismissCount } : {}),
    }))
  } catch {
    // Ignore storage quota/privacy mode errors; server cooldown still applies.
  }
}
