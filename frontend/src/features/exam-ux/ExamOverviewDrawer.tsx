import { useEffect, useMemo, useRef, useState } from 'react'
import { Bookmark, CheckCircle2, Image as ImageIcon, X } from 'lucide-react'
import type { Question } from '../../types'
import { buildOverviewItems, filterOverviewItems, summarizeOverview } from './overview'
import type { OverviewFilter } from './overview'

export interface ExamOverviewDrawerProps {
  open: boolean
  examTitle: string
  questions: Question[]
  answers: Record<string, string>
  marked: string[]
  currentIndex: number
  onSelect: (index: number) => void
  onClose: () => void
}

export function ExamOverviewDrawer({
  open,
  examTitle,
  questions,
  answers,
  marked,
  currentIndex,
  onSelect,
  onClose,
}: ExamOverviewDrawerProps) {
  if (!open) return null
  return (
    <ExamOverviewDrawerDialog
      examTitle={examTitle}
      questions={questions}
      answers={answers}
      marked={marked}
      currentIndex={currentIndex}
      onSelect={onSelect}
      onClose={onClose}
    />
  )
}

function ExamOverviewDrawerDialog({
  examTitle,
  questions,
  answers,
  marked,
  currentIndex,
  onSelect,
  onClose,
}: Omit<ExamOverviewDrawerProps, 'open'>) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const currentItemRef = useRef<HTMLButtonElement>(null)
  const [filter, setFilter] = useState<OverviewFilter>('all')

  const items = useMemo(
    () => buildOverviewItems(questions, answers, marked, currentIndex),
    [questions, answers, marked, currentIndex],
  )
  const summary = useMemo(() => summarizeOverview(items), [items])
  const visibleItems = useMemo(() => filterOverviewItems(items, filter), [items, filter])

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (!dialog.open) dialog.showModal()
    currentItemRef.current?.scrollIntoView({ block: 'nearest' })
    return () => {
      if (dialog.open) dialog.close()
    }
  }, [])

  const filters: { id: OverviewFilter; label: string }[] = [
    { id: 'all', label: `Tất cả (${summary.total})` },
    { id: 'unanswered', label: `Chưa làm (${summary.unanswered})` },
    ...(summary.marked > 0 ? [{ id: 'marked' as const, label: `Đã đánh dấu (${summary.marked})` }] : []),
    { id: 'answered', label: `Đã trả lời (${summary.answered})` },
  ]

  return (
    <dialog
      ref={dialogRef}
      className="exam-overview-drawer"
      aria-labelledby="exam-overview-title"
      onCancel={event => {
        event.preventDefault()
        onClose()
      }}
      onClick={event => {
        if (event.target === dialogRef.current) onClose()
      }}
    >
      <div className="exam-overview-head">
        <div>
          <h2 id="exam-overview-title">Tổng quan đề thi</h2>
          <p className="exam-overview-subtitle">
            {examTitle} · <strong>{summary.answered}/{summary.total}</strong> đã trả lời
            {summary.unanswered > 0 ? ` · ${summary.unanswered} chưa làm` : ''}
            {summary.marked > 0 ? ` · ${summary.marked} đánh dấu` : ''}
          </p>
        </div>
        <button type="button" className="icon-button" aria-label="Đóng tổng quan đề" onClick={onClose}>
          <X size={20} />
        </button>
      </div>

      <div className="exam-overview-filters" role="group" aria-label="Lọc danh sách câu hỏi">
        {filters.map(item => (
          <button
            key={item.id}
            type="button"
            className={`exam-overview-filter${filter === item.id ? ' is-selected' : ''}`}
            aria-pressed={filter === item.id}
            onClick={() => setFilter(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {visibleItems.length > 0 ? (
        <ol className="exam-overview-list">
          {visibleItems.map(item => (
            <li key={item.questionId}>
              <button
                ref={item.current ? currentItemRef : undefined}
                type="button"
                className={`exam-overview-item${item.answered ? ' is-answered' : ''}${item.marked ? ' is-marked' : ''}${item.current ? ' is-current' : ''}`}
                aria-current={item.current ? 'step' : undefined}
                onClick={() => {
                  onSelect(item.index)
                  onClose()
                }}
              >
                <span className="exam-overview-num">{item.numberLabel}</span>
                <span className="exam-overview-content">
                  <span className="exam-overview-preview">{item.stemPreview}</span>
                  <span className="exam-overview-badges">
                    {item.answered ? (
                      <span className="exam-overview-badge is-answered">
                        <CheckCircle2 size={11} aria-hidden="true" />
                        Đã chọn {item.chosenLabel}
                      </span>
                    ) : (
                      <span className="exam-overview-badge is-blank">Chưa làm</span>
                    )}
                    {item.marked ? (
                      <span className="exam-overview-badge is-marked">
                        <Bookmark size={11} aria-hidden="true" />
                        Đánh dấu
                      </span>
                    ) : null}
                    {item.hasFigures ? (
                      <span className="exam-overview-badge is-figure">
                        <ImageIcon size={11} aria-hidden="true" />
                        Có hình
                      </span>
                    ) : null}
                    {item.current ? (
                      <span className="exam-overview-badge is-current">Đang xem</span>
                    ) : null}
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ol>
      ) : (
        <div className="exam-overview-empty">
          <p>Không có câu hỏi nào trong nhóm lọc này.</p>
          <button type="button" className="button button-secondary" onClick={() => setFilter('all')}>
            Xem tất cả câu
          </button>
        </div>
      )}
    </dialog>
  )
}
