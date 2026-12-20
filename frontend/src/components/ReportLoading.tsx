export function ReportLoading() {
  return <div className="report-loading" role="status">
    <p>Đang tải kết quả…</p>
    <div className="report-loading-summary" aria-hidden="true">{[0, 1, 2, 3].map(item => <div key={item} />)}</div>
    <div className="report-loading-chart" aria-hidden="true" />
  </div>
}
