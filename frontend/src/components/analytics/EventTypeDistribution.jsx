function EventTypeDistribution({
  eventTypeCounts = null,
  status = 'unavailable',
  isDemo = false,
}) {
  const isReady = status === 'ready' && eventTypeCounts && typeof eventTypeCounts === 'object'
  const isLoading = status === 'loading'
  const entries = isReady ? Object.entries(eventTypeCounts) : []
  const total = entries.reduce((sum, [, count]) => sum + (Number(count) || 0), 0)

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
      aria-labelledby="analytics-event-types-title"
      className="panel severity-panel"
    >
      <div className="panel-heading">
        <div>
          <span className="section-kicker">EVENT BREAKDOWN</span>
          <h2 id="analytics-event-types-title">Distribution by event type</h2>
          <p className="panel-description">
            {isDemo
              ? 'Confirmed incidents grouped by event classification'
              : 'Confirmed incidents grouped by backend event classification'}
          </p>
        </div>
        <span className={`demo-chip${isLoading || (!isReady && !isDemo) ? ' demo-chip-loading' : ''}`}>
          {chipLabel}
        </span>
      </div>

      {entries.length > 0 ? (
        <ul className="severity-list">
          {entries.map(([eventType, count]) => {
            const numericCount = Number(count) || 0
            const percentage = total > 0 ? Math.round((numericCount / total) * 100) : 0
            return (
              <li className="severity-item" key={eventType}>
                <div className="severity-item-heading">
                  <span className="severity-label severity-label-medium">
                    {eventType.replaceAll('_', ' ')}
                  </span>
                  <span className="severity-count">{numericCount}</span>
                </div>
                <div
                  aria-label={`${eventType}: ${numericCount} of ${total} confirmed incidents`}
                  aria-valuemax="100"
                  aria-valuemin="0"
                  aria-valuenow={percentage}
                  className="severity-track severity-track-medium"
                  role="meter"
                >
                  <span style={{ width: `${percentage}%` }} />
                </div>
              </li>
            )
          })}
        </ul>
      ) : (
        <div className="analytics-chart-empty" role="status">
          <strong>
            {isLoading
              ? 'Loading event-type counts…'
              : status === 'error'
                ? 'Unable to load event-type counts.'
                : isReady
                  ? 'No event-type records for the selected filters.'
                  : 'Awaiting analytics API'}
          </strong>
          <span>
            PPE compliance percentages are not calculated from confirmed violation counts.
          </span>
        </div>
      )}

      <p className="severity-note">
        {isDemo
          ? 'Counts reflect confirmed incident classifications across monitored zones.'
          : isReady
            ? 'Counts reflect confirmed incidents returned by GET /api/v1/analytics/event-types.'
            : 'Requires backend aggregation endpoint for accurate database-wide totals.'}
      </p>
    </section>
  )
}

export default EventTypeDistribution
