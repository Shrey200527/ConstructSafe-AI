function SeverityDistribution({ distribution, total, mode = 'demo' }) {
  const isLoading = mode === 'loading'
  const isLive = mode === 'live'

  return (
    <section
      aria-busy={isLoading || undefined}
      aria-labelledby="severity-title"
      className="panel severity-panel"
    >
      <div className="panel-heading">
        <div>
          <span className="section-kicker">INCIDENT PROFILE</span>
          <h2 id="severity-title">Severity distribution</h2>
          <p className="panel-description">
            {isLoading
              ? 'Loading backend severity mix…'
              : isLive
                ? 'Backend severity mix for currently loaded incidents'
                : 'Incident breakdown by severity'}
          </p>
        </div>
        <span className={`demo-chip${isLoading || !isLive ? ' demo-chip-loading' : ''}`}>
          {isLoading ? 'LOADING' : isLive ? 'LIVE' : 'DEMO DATA'}
        </span>
      </div>

      <div className="severity-total">
        <strong>{isLoading ? '—' : String(total).padStart(2, '0')}</strong>
        <span>
          {isLoading
            ? 'loading incidents from backend'
            : isLive
              ? 'currently loaded incidents'
              : 'incidents in range'}
        </span>
      </div>

      <ul className="severity-list">
        {distribution.map((item) => {
          const percentage = !isLoading && total ? Math.round((item.count / total) * 100) : 0

          return (
            <li className="severity-item" key={item.severity}>
              <div className="severity-item-heading">
                <span className={`severity-label severity-label-${item.tone}`}>
                  <span className="severity-dot" aria-hidden="true" />
                  {item.severity}
                </span>
                <span className="severity-count">{isLoading ? '—' : item.count}</span>
              </div>
              <div
                aria-label={isLoading
                  ? `${item.severity} severity: loading`
                  : isLive
                    ? `${item.severity} severity: ${item.count} of ${total} currently loaded backend incidents`
                    : `${item.severity} severity: ${item.count} of ${total} incidents in the selected range`}
                aria-valuemax="100"
                aria-valuemin="0"
                aria-valuenow={isLoading ? undefined : percentage}
                className={`severity-track severity-track-${item.tone}`}
                role="meter"
              >
                <span style={{ width: `${percentage}%` }} />
              </div>
            </li>
          )
        })}
      </ul>

      <p className="severity-note">
        {isLoading
          ? 'Waiting for GET /api/v1/incidents response…'
          : isLive
            ? 'Backend incident classifications · currently loaded records only'
            : 'DEMO / SAMPLE DATA — illustrative severity breakdown'}
      </p>
    </section>
  )
}

export default SeverityDistribution