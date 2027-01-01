import type { Category } from '../../types'
import { subjectLabel, subjectTheme } from '../../lib/subjects'

const SUBJECT_PREVIEW_ASSETS = new Set(['math', 'physics', 'chemistry'])

export function ExamPreview({ category, subject }: { category: Category; subject?: string }) {
  const theme = subjectTheme(subject)
  const asset = SUBJECT_PREVIEW_ASSETS.has(theme)
    ? theme
    : ({ reading: 'reading', grammar: 'grammar', vocabulary: 'vocabulary' } as Record<string, string>)[category] ?? 'reading'
  const caption = SUBJECT_PREVIEW_ASSETS.has(theme) ? `Minh họa môn ${subjectLabel(subject)}` : 'Minh họa dạng bài'
  return <div className="exam-preview"><img src={`/images/exam-previews/${asset}.svg`} width={720} height={300} alt="" loading="lazy" /><span>{caption}</span></div>
}
