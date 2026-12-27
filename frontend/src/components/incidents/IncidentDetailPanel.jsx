import Icon from '../layout/Icon.jsx'

function formatTimestamp(isoTimestamp) {
  if (!isoTimestamp) {
    return null
  }
  const date = new Date(isoTimestamp)
  if (Number.isNaN(date.getTime())) {
    return null
  }
  return new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone: 'UTC',
  }).format(date)
}

function formatFactorValue(value) {
  if (value === null || value === undefined) {
    return '—'
  }
  if (typeof value === 'object') {
    return JSON.stringify(value)
  }
  return String(value)
}

function IncidentDetailPanel({
  selectedIncident,
  detail,
  loading,
  error,
  onRetry,
  onClose,
  isDemo = false,
}) {
  if (!selectedIncident) {
    return (
      <aside className="panel incident-detail-panel" aria-labelledby="incident-detail-title">
        <div className="panel-heading">
          <div>
            <span className="section-kicker">
              {isDemo ? 'DEMO / SAMPLE INCIDENT' : 'INCIDENT DETAILS'}
            </span>
            <h2 id="incident-detail-title">Select an incident</h2>
            <p className="panel-description">
              {isDemo
                ? 'Choose a DEMO row from the table to inspect illustrative sample details (not stored in the backend database).'
                : 'Choose a row from the table to inspect backend-recorded evidence and metadata.'}
            </p>
          </div>
        </div>
        <p className="incident-detail-empty">
          {isDemo
            ? 'DEMO records are read-only sample data and never call backend endpoints.'
            : 'Incident records are read-only. Status editing, assignment, and notes are not yet available in the API.'}
        </p>
      </aside>
    )
  }

  const createdAt = formatTimestamp(detail?.created_at)
  const factorEntries = detail?.factors && typeof detail.factors === 'object' && !Array.isArray(detail.factors)
    ? Object.entries(detail.factors)
    : []

  return (
    <aside
      aria-labelledby="incident-detail-title"
      aria-live="polite"
      className="panel incident-detail-panel"
    >
      <div className="panel-heading incident-detail-panel-heading">
        <div>
          <span className="section-kicker">INCIDENT DETAILS</span>
          <h2 id="incident-detail-title">{selectedIncident.event}</h2>
          <p className="incident-id">{selectedIncident.incidentId}</p>
        </div>
        {onClose && (
          <button
            aria-label="Close incident details"
            className="incident-detail-close"
            onClick={onClose}
            type="button"
          >
            Close
          </button>
        )}
      </div>

      {loading && (
        <p className="panel-description" role="status">
          Loading incident details…
        </p>
      )}

      {!loading && error && (
        <div className="incident-detail-error" role="alert">
          <div className="incident-detail-error-message">
            <Icon name="warning" size={16} />
            <span>{error}</span>
          </div>
          {onRetry && (
            <button
              className="incident-detail-retry"
              onClick={onRetry}
              type="button"
            >
              Retry
            </button>
          )}
        </div>
      )}

      {detail && !loading && !error && (
        <div className="incident-detail-content">
          {detail.explanation && (
            <div className="incident-detail-block">
              <h3>Explanation</h3>
              <p>{detail.explanation}</p>
            </div>
          )}

          <dl className="selected-video-metadata incident-detail-grid">
            <div>
              <dt>Severity</dt>
              <dd>{detail.severity ?? '—'}</dd>
            </div>
            <div>
              <dt>Status</dt>
              <dd>{detail.status ?? '—'}</dd>
            </div>
            {Number.isFinite(detail.confidence) && (
              <div>
                <dt>Confidence</dt>
                <dd>{Math.round(detail.confidence * 100)}%</dd>
              </div>
            )}
            {detail.zone_id && (
              <div>
                <dt>Zone</dt>
                <dd>{detail.zone_id}</dd>
              </div>
            )}
            {createdAt && (
              <div>
                <dt>Recorded (UTC)</dt>
                <dd>{createdAt}</dd>
              </div>
            )}
            {Number.isFinite(detail.duration_sec) && (
              <div>
                <dt>Duration</dt>
                <dd>{detail.duration_sec.toFixed(2)}s</dd>
              </div>
            )}
            {Number.isFinite(detail.start_timestamp_sec) && (
              <div>
                <dt>Start offset</dt>
                <dd>{detail.start_timestamp_sec.toFixed(2)}s</dd>
              </div>
            )}
            {Number.isFinite(detail.confirmed_timestamp_sec) && (
              <div>
                <dt>Confirmed offset</dt>
                <dd>{detail.confirmed_timestamp_sec.toFixed(2)}s</dd>
              </div>
            )}
            {detail.evidence_frame_index !== null && detail.evidence_frame_index !== undefined && (
              <div>
                <dt>Evidence frame</dt>
                <dd>Frame #{detail.evidence_frame_index}</dd>
              </div>
            )}
            {detail.track_id && (
              <div>
                <dt>Track ID</dt>
                <dd>{detail.track_id}</dd>
              </div>
            )}
            {detail.video_id && (
              <div>
                <dt>Video ID</dt>
                <dd title={detail.video_id}>{detail.video_id}</dd>
              </div>
            )}
            {detail.source_incident_id && (
              <div>
                <dt>Source ID</dt>
                <dd>{detail.source_incident_id}</dd>
              </div>
            )}
          </dl>

          {factorEntries.length > 0 && (
            <div className="incident-detail-block">
              <h3>Factors</h3>
              <dl className="incident-factors-list">
                {factorEntries.map(([key, value]) => (
                  <div key={key}>
                    <dt>{key.replaceAll('_', ' ')}</dt>
                    <dd>{formatFactorValue(value)}</dd>
                  </div>
                ))}
              </dl>
            </div>
          )}

          <p className="table-footnote">
            {detail?.isDemo
              ? 'Read-only incident record. Status edits, assignment, and notes are not currently enabled.'
              : 'Read-only record from GET /api/v1/incidents/{incident_id}. Status edits, assignment, and notes are not supported by the current API.'}
          </p>
        </div>
      )}
    </aside>
  )
}

export default IncidentDetailPanel
