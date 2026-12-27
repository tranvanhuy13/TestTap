import type { FeedbackContinueIntent } from '../types'

export const FEEDBACK_STORAGE_KEY = 'testtap.feedback.cooldown.v1'
export const FEEDBACK_MAX_TAGS = 3
export const FEEDBACK_MAX_COMMENT = 300

export interface FeedbackTagOption {
  id: string
  label: string
}

export const STAR_LABELS: Record<number, string> = {
  1: 'Chưa tốt — cần cải thiện nhiều',
  2: 'Dưới kỳ vọng',
  3: 'Bình thường',
  4: 'Tốt, dễ sử dụng',
  5: 'Rất hài lòng',
}

export const POSITIVE_TAG_OPTIONS: FeedbackTagOption[] = [
  { id: 'clean_ui', label: 'Giao diện làm bài dễ nhìn' },
  { id: 'smooth_timer_nav', label: 'Đồng hồ và chuyển câu mượt' },
  { id: 'clear_explanations', label: 'Lời giải chi tiết, dễ hiểu' },
  { id: 'thpt_aligned', label: 'Nội dung đề sát đề THPT' },
  { id: 'guest_friendly', label: 'Không cần đăng nhập vẫn làm được' },
]

export const NEGATIVE_TAG_OPTIONS: FeedbackTagOption[] = [
  { id: 'content_or_key_issue', label: 'Đề hoặc đáp án có lỗi / khó hiểu' },
  { id: 'brief_explanations', label: 'Lời giải chưa đủ chi tiết' },
  { id: 'ui_interaction_issue', label: 'Giao diện khó thao tác / bị che' },
  { id: 'slow_or_network_error', label: 'Tải chậm hoặc lỗi kết nối' },
  { id: 'hard_to_find_exam', label: 'Khó tìm đề phù hợp' },
]

export const CONTINUE_INTENT_OPTIONS: { id: FeedbackContinueIntent; label: string }[] = [
  { id: 'definitely', label: 'Chắc chắn có' },
  { id: 'maybe', label: 'Có thể' },
  { id: 'unsure', label: 'Chưa rõ' },
  { id: 'no', label: 'Không' },
]

export function tagOptionsForRating(rating: number): FeedbackTagOption[] {
  return rating >= 4 ? POSITIVE_TAG_OPTIONS : NEGATIVE_TAG_OPTIONS
}

export function filterTagsForRating(rating: number, selected: string[]): string[] {
  const allowed = new Set(tagOptionsForRating(rating).map(item => item.id))
  return selected.filter(id => allowed.has(id)).slice(0, FEEDBACK_MAX_TAGS)
}

export function toggleTagSelection(selected: string[], tagId: string, max = FEEDBACK_MAX_TAGS): string[] {
  if (selected.includes(tagId)) return selected.filter(item => item !== tagId)
  if (selected.length >= max) return selected
  return [...selected, tagId]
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
