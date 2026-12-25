export type Category = 'reading' | 'grammar' | 'vocabulary'
export interface Exam {
  id: string; title: string; category: Category; description: string
  questionCount: number; durationSeconds: number; source: string
  subject?: string; version?: number
}
export interface Choice { id: string; text: string }
export interface Question {
  id: string; stem: string; options: Choice[]; passage?: string
  formatting?: { stem_underlines?: string[]; option_underlines?: Record<string, string[]> }
}
export interface Attempt {
  accountOwned?: boolean
  id: string; exam: Exam; passage: string; questions: Question[]
  answers: Record<string, string>; startedAt: string; endsAt: string; serverNow?: string; submitted: boolean
}
export interface ReviewedQuestion extends Question {
  correctOption: string; chosenOption: string | null
  correctOptions?: string[]; isCorrect?: boolean
  explanation: string; alternatives: Record<string, string>; evidence: string
}
export interface Result {
  accountOwned?: boolean
  id: string; exam: Exam; questions: ReviewedQuestion[]; passage: string
  correct: number; incorrect: number; unanswered: number
  elapsedSeconds: number; submittedAt: string
  score?: number
}
