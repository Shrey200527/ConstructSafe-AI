function formatDetailTimestamp(isoTimestamp) {
  const date = new Date(isoTimestamp)
  if (Number.isNaN(date.getTime())) {
    return '—'
  }
  return new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone: 'UTC',
  }).format(date)
}

function IncidentList({ incidents, mode = 'demo', selectedIncident = null, detail = null, detailLoading = false, onSelectIncident }) {
  const isLive = mode === 'live'
  const formatIncidentDate = (date) => new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(`${date}T00:00:00Z`))

  return (
    <section className="panel incident-panel" aria-labelledby="incidents-title">
      <div className="panel-heading">
        <div>
          <span className="section-kicker">REVIEW QUEUE</span>
          <h2 id="incidents-title">Recent incidents</h2>
          <p className="panel-description">
            {isLive ? 'Confirmed incidents from the backend API' : 'DEMO records · illustrative event classifications'}
          </p>
        </div>
        <span className="demo-chip">{isLive ? 'LIVE' : 'DEMO'}</span>
      </div>

      <div
        aria-label="Recent incidents table; scroll horizontally to see all columns on narrow screens"
        className="incident-table-wrap"
        role="region"
        tabIndex={0}
      >
        <table className="incident-table">
          <thead>
            <tr>
              <th scope="col">Event</th>
              <th scope="col">Location</th>
              <th scope="col">Reported</th>
              <th scope="col">Severity</th>
              <th scope="col">Priority</th>
              <th scope="col">Status</th>
            </tr>
          </thead>
          <tbody>
            {incidents.length === 0 && (
              <tr>
                <td className="incident-location" colSpan={6}>
                  {isLive ? 'No confirmed incidents stored yet.' : 'No incidents in the selected range.'}
                </td>
              </tr>
            )}
            {incidents.map((incident) => {
              const isSelected = selectedIncident?.incidentId === incident.incidentId
              return (
                <tr
                  className={isSelected ? 'incident-row-selected' : undefined}
                  key={incident.id}
                  onClick={isLive && onSelectIncident ? () => onSelectIncident(incident) : undefined}
                  style={isLive && onSelectIncident ? { cursor: 'pointer' } : undefined}
                >
                  <td>
                    <span className="incident-event">{incident.event}</span>
                    <span className="incident-id">{incident.id}</span>
                  </td>
                  <td className="incident-location">{incident.location}</td>
                  <td className="incident-time">
                    <span className="incident-date">{formatIncidentDate(incident.date)}</span>
                    <span className="incident-time-value">{incident.time}</span>
                  </td>
                  <td>
                    <span className={`incident-pill severity-pill severity-${incident.severityTone}`}>
                      <span className="pill-dot" aria-hidden="true" />
                      {incident.severity}
                    </span>
                  </td>
                  <td>
                    <span className={`incident-pill priority-pill priority-${incident.priorityTone}`}>
                      <span className="pill-dot" aria-hidden="true" />
                      {incident.priority}
                    </span>
                  </td>
                  <td>
                    <span className={`incident-pill status-pill status-${incident.statusTone}`}>
                      <span className="pill-dot" aria-hidden="true" />
                      {incident.status}
                    </span>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      {isLive && selectedIncident && (
        <div className="incident-detail" aria-live="polite">
          <div className="incident-detail-heading">
            <strong>{selectedIncident.event}</strong>
            <span className="incident-id">{selectedIncident.incidentId}</span>
          </div>
          {detailLoading && <p className="panel-description">Loading incident details…</p>}
          {detail && !detailLoading && (
            <dl className="selected-video-metadata">
              <div>
                <dt>Explanation</dt>
                <dd>{detail.explanation}</dd>
              </div>
              <div>
                <dt>Severity / confidence</dt>
                <dd>{detail.severity} · {Math.round((detail.confidence ?? 0) * 100)}%</dd>
              </div>
              <div>
                <dt>Recorded</dt>
                <dd>{formatDetailTimestamp(detail.created_at)}</dd>
              </div>
              <div>
                <dt>Duration</dt>
                <dd>{detail.duration_sec?.toFixed(2) ?? '—'}s</dd>
              </div>
              <div>
                <dt>Zone</dt>
                <dd>{detail.zone_id ?? 'Unassigned'}</dd>
              </div>
            </dl>
          )}
        </div>
      )}

      <p className="table-footnote">
        {isLive ? 'Confirmed incidents retrieved from GET /api/v1/incidents' : 'Sample incident records · not generated by AI'}
      </p>
    </section>
  )
}

export default IncidentList
