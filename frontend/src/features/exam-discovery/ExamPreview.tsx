import type { Category } from '../../types'

export function ExamPreview({ category }: { category: Category }) {
  const asset = ({ reading: 'reading', grammar: 'grammar', vocabulary: 'vocabulary' } as Record<string, string>)[category] ?? 'reading'
  return <div className="exam-preview"><img src={`/images/exam-previews/${asset}.svg`} width={720} height={300} alt="" loading="lazy" /><span>Minh họa dạng bài</span></div>
}
