import { ArrowRight, CheckCircle2, Clock3, Target } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { Statistics } from '../../lib/api'
import {
  clampPercent,
  classifyMastery,
  formatAccuracy,
  formatDurationMinutes,
  formatPace,
  hasTopicAnalytics,
  quickPracticeHref,
  resolveWeakAreas,
  safeCategoryLabel,
  safeSubjectLabel,
  safeSubjectTheme,
} from './model'
import './topic-analytics.css'

export function PaceHighlight({
  avgSecondsPerQuestion,
  totalQuestions,
}: {
  avgSecondsPerQuestion?: number | null
  totalQuestions: number
}) {
  const pace = formatPace(avgSecondsPerQuestion)
  if (!pace) return null
  return (
    <div className="topic-pace-strip" aria-label="Nhịp độ làm bài trung bình">
      <div className="topic-pace-main">
        <Clock3 size={16} aria-hidden="true" />
        <span>Tốc độ làm bài trung bình:</span>
        <strong className="topic-pace-badge">{pace}</strong>
      </div>
      <span className="topic-pace-note">
        Tính trên {totalQuestions.toLocaleString('vi-VN')} câu trong bộ lọc đang xem
      </span>
    </div>
  )
}

export function TopicAnalyticsSection({ data }: { data: Statistics }) {
  if (!hasTopicAnalytics(data)) return null
  const categories = data.byCategory ?? []
  const weakAreas = resolveWeakAreas(data)

  return (
    <div className="topic-analytics-section">
      <section className="topic-block" aria-label="Phân tích theo chuyên đề">
        <div className="topic-block-head">
          <h2>Phân tích theo chuyên đề</h2>
          <p>
            Sắp xếp từ chuyên đề có tỷ lệ đúng thấp nhất để dễ nhận ra mảng cần ưu tiên ôn tập.
          </p>
        </div>

        <ul className="topic-category-list">
          {categories.map(item => {
            const status = classifyMastery(item.accuracyPercent)
            const pace = formatPace(item.avgSecondsPerQuestion)
            const categoryText = safeCategoryLabel(item.category)
            const subjectText = safeSubjectLabel(item.subject)
            const width = clampPercent(item.accuracyPercent)

            return (
              <li
                className="topic-category-item"
                key={`${item.subject}::${item.category}`}
              >
                <div className="topic-category-top">
                  <div className="topic-category-title">
                    <span
                      className="tag subject-tag"
                      data-subject={safeSubjectTheme(item.subject)}
                    >
                      {subjectText}
                    </span>
                    <h3>{categoryText}</h3>
                  </div>

                  <div className="topic-category-right">
                    <strong className="topic-accuracy-value">
                      {formatAccuracy(item.accuracyPercent)}
                    </strong>
                    <span className={`topic-status-pill is-${status.level}`}>
                      {status.label}
                    </span>
                  </div>
                </div>

                <div
                  className="topic-progress-track"
                  role="progressbar"
                  aria-valuenow={Math.round(width)}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-label={`${subjectText} — ${categoryText}: ${formatAccuracy(item.accuracyPercent)}`}
                >
                  <div
                    className={`topic-progress-fill is-${status.level}`}
                    style={{ width: `${width}%` }}
                  />
                </div>

                <div className="topic-category-meta">
                  <span>
                    Đúng {item.correctCount}/{item.totalQuestions} câu
                  </span>
                  {pace ? (
                    <span>
                      <Clock3 size={13} aria-hidden="true" />
                      {pace}
                    </span>
                  ) : null}
                  <span>
                    {item.submittedCount} lượt · TB {item.averageScore.toLocaleString('vi-VN')}/10
                  </span>
                </div>
              </li>
            )
          })}
        </ul>
      </section>

      <section className="topic-block" aria-label="Gợi ý luyện tập mảng yếu">
        <div className="topic-block-head">
          <h2>Gợi ý luyện tập mảng yếu</h2>
          <p>
            Ưu tiên tối đa 3 chuyên đề dưới 80% độ chính xác cùng đề luyện nhanh phù hợp.
          </p>
        </div>

        {weakAreas.length === 0 ? (
          <div className="topic-strong-callout" role="status">
            <div className="topic-strong-body">
              <div className="topic-strong-icon" aria-hidden="true">
                <CheckCircle2 size={22} />
              </div>
              <div>
                <h3>Bạn đang làm vững các chuyên đề đã luyện!</h3>
                <p>
                  Tất cả chuyên đề trong bộ lọc hiện tại đều đạt từ 80% câu đúng trở lên. Hãy tiếp
                  tục giữ nhịp luyện hoặc thử thêm đề mới.
                </p>
              </div>
            </div>
            <Link className="button button-secondary" to="/">
              Khám phá thêm đề
              <ArrowRight size={15} aria-hidden="true" />
            </Link>
          </div>
        ) : (
          <div className="topic-weak-grid">
            {weakAreas.map(area => {
              const status = classifyMastery(area.accuracyPercent)
              const pace = formatPace(area.avgSecondsPerQuestion)
              const categoryText = safeCategoryLabel(area.category)
              const subjectText = safeSubjectLabel(area.subject)

              return (
                <article
                  className={`topic-weak-card is-${status.level}`}
                  key={`${area.subject}::${area.category}`}
                >
                  <div className="topic-weak-card-head">
                    <div className="topic-weak-card-title">
                      <div>
                        <span
                          className="tag subject-tag"
                          data-subject={safeSubjectTheme(area.subject)}
                        >
                          {subjectText}
                        </span>
                      </div>
                      <h3>{categoryText}</h3>
                    </div>
                    <span className={`topic-status-pill is-${status.level}`}>
                      {status.label}
                    </span>
                  </div>

                  <div className="topic-weak-stats">
                    <span>
                      Độ chính xác: <strong>{formatAccuracy(area.accuracyPercent)}</strong> (
                      {area.correctCount}/{area.totalQuestions} câu)
                    </span>
                    {pace ? (
                      <span>
                        Tốc độ: <strong>{pace}</strong>
                      </span>
                    ) : null}
                  </div>

                  {area.recommendedExams.length > 0 ? (
                    <ul className="topic-rec-list" aria-label={`Đề gợi ý cho ${categoryText}`}>
                      {area.recommendedExams.map(exam => (
                        <li className="topic-rec-item" key={exam.id}>
                          <span className="topic-rec-title">{exam.title}</span>
                          <span className="topic-rec-meta">
                            {exam.questionCount} câu · {formatDurationMinutes(exam.durationSeconds)}
                          </span>
                          <Link
                            className="button button-primary topic-rec-cta"
                            to={quickPracticeHref(exam.id)}
                          >
                            Luyện nhanh ngay
                            <ArrowRight size={15} aria-hidden="true" />
                          </Link>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <div className="topic-rec-empty">
                      <p>
                        <Target size={14} aria-hidden="true" /> Chưa có đề luyện đang mở cho chuyên
                        đề này.
                      </p>
                      <Link className="button button-secondary topic-rec-cta" to="/">
                        Xem thư viện đề
                        <ArrowRight size={15} aria-hidden="true" />
                      </Link>
                    </div>
                  )}
                </article>
              )
            })}
          </div>
        )}
      </section>
    </div>
  )
}
