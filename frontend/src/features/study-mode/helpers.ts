import type { StudyCheckResponse, StudyCheckReveal, StudySummary } from './types'

export type StudyQuestionState = 'unchecked' | 'correct' | 'incorrect'
export type StudyOptionState = 'idle' | 'correct' | 'incorrect' | 'neutral'
export type StudyShortcutAction =
  | { type: 'navigate'; index: number }
  | { type: 'check'; optionIndex: number }
  | null

const EVIDENCE_URL_PATTERN = /(https?:\/\/[^\s<>]+)/g

export function computeStudySummary(
  totalQuestions: number,
  checks: Record<string, Pick<StudyCheckReveal, 'isCorrect'>>,
): StudySummary {
  const total = Math.max(0, totalQuestions)
  const entries = Object.values(checks)
  const checked = entries.length
  const correct = entries.filter(item => item.isCorrect).length
  const incorrect = checked - correct
  return {
    total,
    checked,
    correct,
    incorrect,
    remaining: Math.max(0, total - checked),
  }
}

export function applyCheckResult(
  totalQuestions: number,
  currentChecks: Record<string, StudyCheckReveal>,
  response: StudyCheckResponse,
): { checks: Record<string, StudyCheckReveal>; summary: StudySummary } {
  const { summary: _serverSummary, ...reveal } = response
  const nextChecks: Record<string, StudyCheckReveal> = {
    ...currentChecks,
    [reveal.questionId]: reveal,
  }
  return {
    checks: nextChecks,
    summary: computeStudySummary(totalQuestions, nextChecks),
  }
}

export function acceptedOptionIds(reveal: Pick<StudyCheckReveal, 'correctOption' | 'correctOptions'>): string[] {
  return reveal.correctOptions && reveal.correctOptions.length > 0
    ? reveal.correctOptions
    : [reveal.correctOption]
}

export function studyQuestionState(
  questionId: string,
  checks: Record<string, Pick<StudyCheckReveal, 'isCorrect'>>,
): StudyQuestionState {
  const reveal = checks[questionId]
  if (!reveal) return 'unchecked'
  return reveal.isCorrect ? 'correct' : 'incorrect'
}

export function studyOptionState(
  optionId: string,
  reveal: Pick<StudyCheckReveal, 'chosenOption' | 'correctOption' | 'correctOptions'> | undefined,
): StudyOptionState {
  if (!reveal) return 'idle'
  if (acceptedOptionIds(reveal).includes(optionId)) return 'correct'
  if (reveal.chosenOption === optionId) return 'incorrect'
  return 'neutral'
}

export function formatStudySummaryLine(summary: StudySummary): string {
  return `Đã kiểm tra ${summary.checked}/${summary.total} · Đúng ${summary.correct} · Sai ${summary.incorrect}`
}

export function studyAccuracyPercent(summary: StudySummary): number {
  if (summary.checked <= 0) return 0
  return Math.round((summary.correct / summary.checked) * 100)
}

export function resolveStudyShortcut(
  key: string,
  optionsCount: number,
  currentIndex: number,
  totalQuestions: number,
  isChecked: boolean,
): StudyShortcutAction {
  if (key === 'ArrowLeft' && currentIndex > 0) {
    return { type: 'navigate', index: currentIndex - 1 }
  }
  if (key === 'ArrowRight' && currentIndex < totalQuestions - 1) {
    return { type: 'navigate', index: currentIndex + 1 }
  }
  if (isChecked) return null
  const digitIndex = ['1', '2', '3', '4'].indexOf(key)
  const letterIndex = ['a', 'b', 'c', 'd'].indexOf(key.toLowerCase())
  const picked = digitIndex >= 0 ? digitIndex : letterIndex
  if (picked >= 0 && picked < optionsCount) {
    return { type: 'check', optionIndex: picked }
  }
  return null
}

export function findNextUncheckedIndex(
  questions: readonly { id: string }[],
  checks: Record<string, unknown>,
  currentIndex: number,
): number {
  const total = questions.length
  if (!total) return -1
  for (let offset = 1; offset <= total; offset += 1) {
    const idx = (currentIndex + offset) % total
    if (!checks[questions[idx].id]) return idx
  }
  return -1
}

export function buildStudyEvidenceHref(rawUrl: string, evidenceText: string, questionIndex: number): string {
  try {
    const parsed = new URL(rawUrl)
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return rawUrl
    if (parsed.hash) return parsed.toString()
    const noteText = evidenceText.replace(EVIDENCE_URL_PATTERN, '').replace(/[:\-–—|()[\]]+/g, ' ').trim()
    const fragmentTarget = noteText.length >= 4 ? noteText.slice(0, 80) : questionIndex >= 0 ? `Câu ${questionIndex + 1}` : ''
    if (!fragmentTarget) return parsed.toString()
    return `${parsed.toString()}#:~:text=${encodeURIComponent(fragmentTarget)}`
  } catch {
    return rawUrl
  }
}
