export type Category = 'reading' | 'grammar' | 'vocabulary'
export type PracticeMinutes = 10 | 15 | 20 | 30
export interface PracticeOption {
  durationMinutes: PracticeMinutes; targetQuestionCount: number; questionCount: number
  available: boolean; reason?: string
}
export interface Practice {
  mode: 'full' | 'quick'; durationSeconds: number; originalQuestionCount: number
  selectedQuestionCount: number; percentage: number; shuffleQuestions: boolean; shuffleOptions: boolean
}
export interface StartOptions {
  mode: 'full' | 'quick'; durationMinutes?: PracticeMinutes
  shuffleQuestions: boolean; shuffleOptions: boolean; expectedVersion?: number
}
export interface Exam {
  id: string; title: string; category: Category; description: string
  questionCount: number; durationSeconds: number; source: string
  subject?: string; version?: number
  practiceOptions?: PracticeOption[]; shuffleQuestionsAvailable?: boolean; shuffleOptionsAvailable?: boolean
}
export interface Choice { id: string; text: string }
export interface Question {
  id: string; stem: string; options: Choice[]; passage?: string
  formatting?: { stem_underlines?: string[]; option_underlines?: Record<string, string[]> }
}
export interface Attempt {
  accountOwned?: boolean
  practice?: Practice
  id: string; exam: Exam; passage: string; questions: Question[]
  answers: Record<string, string>; startedAt: string; endsAt: string; serverNow?: string; submitted: boolean
}
export interface ReviewedQuestion extends Question {
  correctOption: string; chosenOption: string | null
  correctOptions?: string[]; isCorrect?: boolean
  explanation: string; alternatives: Record<string, string>; evidence: string
}
export type FeedbackContinueIntent = 'definitely' | 'maybe' | 'unsure' | 'no'
export interface FeedbackPrompt {
  eligible: boolean
  promptVersion: string
  reason: string
  nextEligibleAt?: string | null
  minAdditionalAttempts?: number
}
export interface FeedbackSubmitPayload {
  attemptId: string
  rating: number
  criteriaComments?: Record<string, string>
  selectedTags?: string[]
  continueIntent?: FeedbackContinueIntent | null
  comment?: string | null
  email?: string | null
  promptVersion?: string
}
export interface FeedbackSubmitResponse {
  id: string
  saved: boolean
  alreadySubmitted?: boolean
  cooldown: { nextEligibleAt: string; minAdditionalAttempts: number }
}
export interface FeedbackDismissResponse {
  dismissed: boolean
  cooldown: { nextEligibleAt: string; cooldownDays: number; dismissCount: number }
}
export interface Result {
  accountOwned?: boolean
  practice?: Practice
  feedbackPrompt?: FeedbackPrompt
  id: string; exam: Exam; questions: ReviewedQuestion[]; passage: string
  correct: number; incorrect: number; unanswered: number
  elapsedSeconds: number; submittedAt: string
  score?: number
}
