function isSafeDownloadUrl(rawUrl) {
  if (typeof rawUrl !== 'string') {
    return false
  }
  const trimmed = rawUrl.trim()
  if (!trimmed) {
    return false
  }
  if (trimmed.startsWith('/') && !trimmed.startsWith('//')) {
    return true
  }
  try {
    const parsed = new URL(trimmed)
    return parsed.protocol === 'https:' || parsed.protocol === 'http:'
  } catch {
    return false
  }
}

function isExternalUrl(rawUrl) {
  if (typeof rawUrl !== 'string') {
    return false
  }
  return /^https?:\/\//i.test(rawUrl.trim())
}

function formatGeneratedAt(isoTimestamp) {
  if (!isoTimestamp) {
    return '—'
  }
  const date = new Date(isoTimestamp)
  if (Number.isNaN(date.getTime())) {
    return isoTimestamp
  }
  return new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone: 'UTC',
  }).format(date)
}

function formatStatusLabel(status) {
  const map = {
    QUEUED: 'Queued',
    GENERATING: 'Generating',
    COMPLETED: 'Completed',
    FAILED: 'Failed',
  }
  return map[status] ?? status ?? '—'
}

function ReportHistoryTable({
  reports = [],
  status = 'unavailable',
  onDownloadReport,
  downloadingId = null,
  isDemo = false,
}) {
  const isReady = status === 'ready'
  const isLoading = status === 'loading'
  const chipLabel = isDemo
    ? 'ACTIVE'
    : isLoading
      ? 'LOADING'
      : status === 'error'
        ? 'ERROR'
        : isReady
          ? 'LIVE'
          : 'AWAITING API'

  return (
    <section
      aria-busy={isLoading || undefined}
      aria-labelledby="report-history-title"
      className="panel incident-panel"
    >
      <div className="panel-heading">
        <div>
          <span className="section-kicker">GENERATED ARTIFACTS</span>
          <h2 id="report-history-title">Report history</h2>
          <p className="panel-description">
            Generated safety reports and export records
          </p>
        </div>
        <span className={`demo-chip${isLoading || (!isReady && !isDemo) ? ' demo-chip-loading' : ''}`}>
          {chipLabel}
        </span>
      </div>

      <div
        aria-label="Report history table; scroll horizontally to see all columns on narrow screens"
        className="incident-table-wrap"
        role="region"
        tabIndex={0}
      >
        <table className="incident-table">
          <thead>
            <tr>
              <th scope="col">Report</th>
              <th scope="col">Type</th>
              <th scope="col">Scope / Range</th>
              <th scope="col">Generated (UTC)</th>
              <th scope="col">Status</th>
              <th scope="col">Download</th>
            </tr>
          </thead>
          <tbody>
            {isLoading && (
              <tr>
                <td className="incident-location" colSpan={6} role="status">
                  Loading report history…
                </td>
              </tr>
            )}
            {!isLoading && (!isReady || reports.length === 0) && (
              <tr>
                <td className="incident-location" colSpan={6}>
                  {status === 'error'
                    ? 'Unable to load report history from the backend API.'
                    : isReady
                      ? 'No reports have been generated yet.'
                      : 'Awaiting reports API — no historical reports exist yet and no mock entries are shown.'}
                </td>
              </tr>
            )}
            {!isLoading && isReady && reports.map((report) => {
              const reportKey = report.report_id ?? report.id
              const safeUrl = isSafeDownloadUrl(report.download_url)
              const canDownload = report.status === 'COMPLETED' && safeUrl
              const external = canDownload && isExternalUrl(report.download_url)
              const isDownloading = downloadingId === reportKey
              const scopeLabel = report.scope_label
                ?? (report.filters?.site_name || report.filters?.zone_id || report.output_format || 'All data')
              return (
                <tr key={reportKey}>
                  <td>
                    <span className="incident-event">{report.title ?? reportKey}</span>
                    <span className="incident-id">{reportKey}</span>
                  </td>
                  <td className="incident-location">{report.report_type ?? '—'}</td>
                  <td className="incident-location">{scopeLabel}</td>
                  <td className="incident-location">{formatGeneratedAt(report.created_at)}</td>
                  <td className="incident-location">{formatStatusLabel(report.status)}</td>
                  <td>
                    {canDownload && onDownloadReport ? (
                      <button
                        className="incident-filter-button reports-download-link"
                        disabled={isDownloading}
                        onClick={() => onDownloadReport(report)}
                        type="button"
                      >
                        {isDownloading ? 'Downloading…' : `Download${report.output_format ? ` (${report.output_format})` : ''}`}
                      </button>
                    ) : canDownload ? (
                      <a
                        className="incident-filter-button reports-download-link"
                        download
                        href={report.download_url.trim()}
                        rel={external ? 'noopener noreferrer' : undefined}
                      >
                        Download
                      </a>
                    ) : (
                      <span className="reports-download-unavailable">Unavailable</span>
                    )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      <p className="table-footnote">
        Downloads appear only after backend confirmation supplies a valid file URL.
      </p>
    </section>
  )
}

export default ReportHistoryTable
