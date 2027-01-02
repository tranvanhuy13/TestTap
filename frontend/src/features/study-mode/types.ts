import type { ContentFormat, Exam, Question, ReferenceSheet } from '../../types'

export interface StudySummary {
  total: number
  checked: number
  correct: number
  incorrect: number
  remaining: number
}

export interface StudyCheckReveal {
  questionId: string
  chosenOption: string
  correctOption: string
  correctOptions: string[]
  isCorrect: boolean
  explanation: string
  alternatives: Record<string, string>
  evidence: string
  checkedAt?: string
}

export interface StudyCheckResponse extends StudyCheckReveal {
  summary: StudySummary
}

export interface StudySession {
  id: string
  exam: Exam
  passage: string
  contentFormat?: ContentFormat
  referenceSheet?: ReferenceSheet | null
  questions: Question[]
  checks: Record<string, StudyCheckReveal>
  summary: StudySummary
  shuffleQuestions: boolean
  shuffleOptions: boolean
  createdAt: string
  accountOwned?: boolean
}

export interface CreateStudySessionPayload {
  examId: string
  shuffleQuestions?: boolean
  shuffleOptions?: boolean
  questionCount?: number | null
}
