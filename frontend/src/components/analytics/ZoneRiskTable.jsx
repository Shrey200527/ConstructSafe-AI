function formatRiskScore(row) {
  if (
    row.risk_level === 'INSUFFICIENT_DATA'
    || row.risk_score === null
    || row.risk_score === undefined
  ) {
    return 'Withheld'
  }
  return Number(row.risk_score).toFixed(2)
}

function formatSafetyScore(row) {
  if (
    row.safety_score_status === 'INSUFFICIENT_COVERAGE'
    || row.safety_score === null
    || row.safety_score === undefined
  ) {
    return 'Withheld'
  }
  return Number(row.safety_score).toFixed(1)
}

function ZoneRiskTable({ zones = [], status = 'unavailable', isDemo = false }) {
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
      aria-labelledby="analytics-zone-risk-title"
      className="panel incident-panel"
    >
      <div className="panel-heading">
        <div>
          <span className="section-kicker">ZONE PERFORMANCE</span>
          <h2 id="analytics-zone-risk-title">Zone risk &amp; safety performance</h2>
          <p className="panel-description">
            Per-zone confirmed incidents, safety score status, and rule-based recurring risk
          </p>
        </div>
        <span className={`demo-chip${isLoading || (!isReady && !isDemo) ? ' demo-chip-loading' : ''}`}>
          {chipLabel}
        </span>
      </div>

      <div
        aria-label="Zone risk performance table; scroll horizontally to see all columns on narrow screens"
        className="incident-table-wrap"
        role="region"
        tabIndex={0}
      >
        <table className="incident-table">
          <thead>
            <tr>
              <th scope="col">Zone</th>
              <th scope="col">Confirmed Incidents</th>
              <th scope="col">Safety Score</th>
              <th scope="col">Risk Level</th>
              <th scope="col">Risk Score</th>
              <th scope="col">Coverage</th>
            </tr>
          </thead>
          <tbody>
            {isLoading && (
              <tr>
                <td className="incident-location" colSpan={6} role="status">
                  Loading zone risk performance…
                </td>
              </tr>
            )}
            {!isLoading && (!isReady || zones.length === 0) && (
              <tr>
                <td className="incident-location" colSpan={6}>
                  {status === 'error'
                    ? 'Unable to load zone risk performance.'
                    : isReady
                      ? 'No zone risk assessments available for the selected filters.'
                      : 'Awaiting analytics API — zone risk aggregations are not yet connected.'}
                </td>
              </tr>
            )}
            {!isLoading && isReady && zones.map((row) => (
              <tr key={row.zone_id}>
                <td>
                  <span className="incident-event">{row.name ?? row.zone_id}</span>
                  <span className="incident-id">{row.zone_id}</span>
                </td>
                <td className="incident-location">{row.incident_count ?? '—'}</td>
                <td className="incident-location">{formatSafetyScore(row)}</td>
                <td className="incident-location">{row.risk_level ?? '—'}</td>
                <td className="incident-location">{formatRiskScore(row)}</td>
                <td className="incident-location">
                  {row.coverage_verified === true
                    ? 'Verified'
                    : row.coverage_verified === false
                      ? 'Insufficient'
                      : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="table-footnote">
        {isDemo
          ? 'Per-zone safety performance across configured construction site boundaries.'
          : 'Sentinel risk scopes ("ALL", "UNASSIGNED") and INSUFFICIENT_DATA rows are never coerced to zero.'}
      </p>
    </section>
  )
}

export default ZoneRiskTable
