import type { Category, Exam } from '../types'
import { subjectLabel, topicLabel } from './subjects.ts'

const INTERNAL_QA_ID_PATTERN = /^qa[-_]/i
const INTERNAL_QA_TITLE_PATTERN = /^qa\b/i
const INTERNAL_SOURCE_PATTERN = /self-authored fixture|user-provided|simulate a future pdf/i
const EXAM_YEAR_PATTERN = /\b(20\d{2})\b/

export function isInternalQaExam(exam: Pick<Exam, 'id' | 'title' | 'source'>): boolean {
  if (INTERNAL_QA_ID_PATTERN.test(exam.id.trim())) return true
  if (INTERNAL_QA_TITLE_PATTERN.test(exam.title.trim())) return true
  return /self-authored fixture/i.test(exam.source ?? '')
}

export function formatExamSource(source: string): string {
  const trimmed = (source ?? '').trim()
  if (!trimmed) return ''
  if (INTERNAL_SOURCE_PATTERN.test(trimmed)) return 'Nguồn: Đề luyện tập TestTap'
  if (/^https?:\/\//i.test(trimmed)) {
    try {
      const host = new URL(trimmed).hostname.replace(/^www\./i, '')
      if (host) return `Nguồn: ${host}`
    } catch {
      // Keep trimmed text if URL parsing fails.
    }
  }
  return trimmed
}

export function getCardDescription(exam: Pick<Exam, 'title' | 'description'>): string {
  const description = (exam.description ?? '').trim()
  if (!description) return ''
  if (description.toLocaleLowerCase('vi') === exam.title.trim().toLocaleLowerCase('vi')) return ''
  return description
}

export function extractExamYear(exam: Pick<Exam, 'id' | 'title'>): string | null {
  const fromTitle = exam.title.match(EXAM_YEAR_PATTERN)
  if (fromTitle) return fromTitle[1]
  const fromId = exam.id.match(EXAM_YEAR_PATTERN)
  return fromId ? fromId[1] : null
}

export function isComprehensiveEnglishThptExam(exam: Pick<Exam, 'title' | 'subject' | 'questionCount'>): boolean {
  const subject = (exam.subject ?? 'english').toLocaleLowerCase('vi')
  if (subject !== 'english') return false
  return exam.questionCount >= 40 || /\bthpt\b/i.test(exam.title)
}

export function matchesCategoryFilter(
  exam: Pick<Exam, 'title' | 'subject' | 'category' | 'questionCount' | 'topics'>,
  selectedCategory: string,
): boolean {
  if (!selectedCategory) return true
  if (exam.category === selectedCategory) return true
  if (exam.topics?.includes(selectedCategory)) return true
  if (isComprehensiveEnglishThptExam(exam)) {
    return (['reading', 'grammar', 'vocabulary'] as Category[]).includes(selectedCategory as Category)
  }
  return false
}

export interface LibraryFilterState {
  search: string
  subject: string
  category: string
  duration: string
  year: string
  sort: string
}

export function selectPublicExams<T extends Pick<Exam, 'id' | 'title' | 'source'>>(exams: T[]): T[] {
  const realExams = exams.filter(exam => !isInternalQaExam(exam))
  return realExams.length > 0 ? realExams : exams
}

function matchesDurationFilter(durationSeconds: number, duration: string): boolean {
  if (duration === 'quick') return durationSeconds <= 900
  if (duration === 'medium') return durationSeconds > 900 && durationSeconds <= 3000
  if (duration === 'long') return durationSeconds > 3000
  return true
}

export function filterAndSortLibraryExams(exams: Exam[], filters: LibraryFilterState): Exam[] {
  const query = filters.search.trim().toLocaleLowerCase('vi')
  const visible = selectPublicExams(exams).filter(exam => {
    if (filters.subject && (exam.subject ?? 'english') !== filters.subject) return false
    if (!matchesCategoryFilter(exam, filters.category)) return false
    if (filters.year && extractExamYear(exam) !== filters.year) return false
    if (!matchesDurationFilter(exam.durationSeconds, filters.duration)) return false
    if (query) {
      const subjectText = `${exam.subject ?? 'english'} ${subjectLabel(exam.subject)}`
      const topicText = `${exam.category} ${topicLabel(exam.category)} ${(exam.topics ?? []).map(topicLabel).join(' ')}`
      const haystack = `${exam.title} ${exam.description} ${subjectText} ${topicText}`.toLocaleLowerCase('vi')
      if (!haystack.includes(query)) return false
    }
    return true
  })
  if (filters.sort === 'shortest') {
    return [...visible].sort((a, b) => a.durationSeconds - b.durationSeconds)
  }
  return visible
}
