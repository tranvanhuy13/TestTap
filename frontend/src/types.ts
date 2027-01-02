export type Category = string
export type ExamFormat = 'full_exam' | 'topic_practice' | 'quick_drill'
export type ContentFormat = 'plain' | 'rich_v1'
export type PracticeMinutes = 10 | 15 | 20 | 30
export interface ExamAsset {
  id: string
  kind?: 'figure' | 'graph' | 'circuit' | 'structure' | 'table'
  mime: string
  url: string
  alt: string
  caption?: string
  width?: number
  height?: number
}
export interface ReferenceSheet {
  title: string
  content: string
}
export interface SubjectTopicMeta {
  id: string
  label: string
}
export interface SubjectMeta {
  id: string
  label: string
  defaultCategory: string
  defaultQuestionCount: number
  defaultDurationSeconds: number
  accent: string
  tint: string
  border: string
  supportsRichMath: boolean
  topics: SubjectTopicMeta[]
}
export interface PracticeOption {
  durationMinutes: PracticeMinutes; targetQuestionCount: number; questionCount: number
  available: boolean; reason?: string
}
export interface Practice {
  mode: 'full' | 'quick' | 'retry_wrong'; durationSeconds: number; originalQuestionCount: number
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
  examFormat?: ExamFormat; topics?: string[]; contentFormat?: ContentFormat
  hasReferenceSheet?: boolean; hasFigures?: boolean
  practiceOptions?: PracticeOption[]; shuffleQuestionsAvailable?: boolean; shuffleOptionsAvailable?: boolean
}
export interface Choice { id: string; text: string; asset?: ExamAsset }
export interface Question {
  id: string; stem: string; options: Choice[]; passage?: string
  passageTitle?: string; passageKind?: string; passageAssets?: ExamAsset[]
  assets?: ExamAsset[]
  formatting?: { stem_underlines?: string[]; option_underlines?: Record<string, string[]> }
}
export interface Attempt {
  accountOwned?: boolean
  practice?: Practice
  contentFormat?: ContentFormat
  referenceSheet?: ReferenceSheet | null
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
  contentFormat?: ContentFormat
  referenceSheet?: ReferenceSheet | null
  gradingStatus?: 'graded' | 'pending_review'
  maxScore?: number
  feedbackPrompt?: FeedbackPrompt
  id: string; exam: Exam; questions: ReviewedQuestion[]; passage: string
  correct: number; incorrect: number; unanswered: number
  elapsedSeconds: number; submittedAt: string
  score?: number
}
