const WIDTH = 640
const HEIGHT = 210
const PAD = { top: 20, right: 20, bottom: 34, left: 40 }

function buildPolylinePoints(series, maxValue) {
  const plotW = WIDTH - PAD.left - PAD.right
  const plotH = HEIGHT - PAD.top - PAD.bottom
  return series
    .map((point, index) => {
      const x = series.length === 1
        ? PAD.left + plotW / 2
        : PAD.left + (index / (series.length - 1)) * plotW
      const y = PAD.top + plotH - (point.value / maxValue) * plotH
      return `${x.toFixed(1)},${y.toFixed(1)}`
    })
    .join(' ')
}

function buildAreaPath(series, maxValue) {
  if (series.length === 0) {
    return ''
  }
  const plotW = WIDTH - PAD.left - PAD.right
  const plotH = HEIGHT - PAD.top - PAD.bottom
  const baseY = PAD.top + plotH
  const coords = series.map((point, index) => {
    const x = series.length === 1
      ? PAD.left + plotW / 2
      : PAD.left + (index / (series.length - 1)) * plotW
    const y = PAD.top + plotH - (point.value / maxValue) * plotH
    return [x, y]
  })
  const firstX = coords[0][0].toFixed(1)
  const lastX = coords[coords.length - 1][0].toFixed(1)
  const line = coords.map(([x, y]) => `L${x.toFixed(1)},${y.toFixed(1)}`).join(' ')
  return `M${firstX},${baseY.toFixed(1)} ${line} L${lastX},${baseY.toFixed(1)} Z`
}

function IncidentTrendChart({
  incidentSeries = [],
  safetyScoreSeries = [],
  bucket = 'day',
  status = 'unavailable',
  isDemo = false,
}) {
  const isReady = status === 'ready'
  const isLoading = status === 'loading'
  const validIncidents = isReady
    ? incidentSeries.filter((p) => typeof p?.value === 'number' && Number.isFinite(p.value))
    : []
  const validScores = isReady
    ? safetyScoreSeries.filter((p) => typeof p?.value === 'number' && Number.isFinite(p.value))
    : []

  const maxIncidents = Math.max(1, ...validIncidents.map((p) => p.value))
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
      aria-labelledby="analytics-trends-title"
      className="panel analytics-trends-panel"
    >
      <div className="panel-heading">
        <div>
          <span className="section-kicker">{`TIME SERIES · ${bucket.toUpperCase()}`}</span>
          <h2 id="analytics-trends-title">Incident &amp; safety score trends</h2>
          <p className="panel-description">
            Confirmed incidents and coverage-verified safety score snapshots over time
          </p>
        </div>
        <span className={`demo-chip${isLoading || (!isReady && !isDemo) ? ' demo-chip-loading' : ''}`}>
          {chipLabel}
        </span>
      </div>

      <div className="analytics-charts-stack">
        <div className="analytics-chart-block">
          <div className="analytics-chart-header">
            <h3>Confirmed incidents</h3>
            <span>{validIncidents.length > 0 ? `${validIncidents.length} time buckets` : 'No series data'}</span>
          </div>

          {validIncidents.length > 0 ? (
            <svg
              aria-labelledby="incident-trend-svg-title incident-trend-svg-desc"
              className="analytics-svg"
              role="img"
              viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
            >
              <title id="incident-trend-svg-title">Confirmed incident trend chart</title>
              <desc id="incident-trend-svg-desc">
                {`${validIncidents.length} ${bucket} buckets showing confirmed incident counts.`}
              </desc>
              <line
                className="analytics-axis"
                x1={PAD.left}
                x2={WIDTH - PAD.right}
                y1={HEIGHT - PAD.bottom}
                y2={HEIGHT - PAD.bottom}
              />
              <polyline
                className="analytics-line-incidents"
                fill="none"
                points={buildPolylinePoints(validIncidents, maxIncidents)}
                strokeWidth="2.5"
              />
            </svg>
          ) : (
            <div className="analytics-chart-empty" role="status">
              <strong>
                {isLoading
                  ? 'Loading incident trend data…'
                  : status === 'error'
                    ? 'Unable to load incident trend data.'
                    : isReady
                      ? 'No confirmed incidents recorded for the selected period.'
                      : 'Awaiting analytics API'}
              </strong>
              <span>
                No fabricated chart points are displayed. Raw frame detections are never plotted as incidents.
              </span>
            </div>
          )}
        </div>

        <div className="analytics-chart-block">
          <div className="analytics-chart-header">
            <h3>Safety score trend (0–100)</h3>
            <span>
              {validScores.length > 0
                ? `${validScores.length} verified snapshots`
                : 'Withheld when coverage is insufficient'}
            </span>
          </div>

          {validScores.length > 0 ? (
            <svg
              aria-labelledby="score-trend-svg-title score-trend-svg-desc"
              className="analytics-svg"
              role="img"
              viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
            >
              <title id="score-trend-svg-title">Safety score trend area chart</title>
              <desc id="score-trend-svg-desc">
                {`${validScores.length} coverage-verified safety score snapshots on a 0 to 100 scale.`}
              </desc>
              <line
                className="analytics-axis"
                x1={PAD.left}
                x2={WIDTH - PAD.right}
                y1={HEIGHT - PAD.bottom}
                y2={HEIGHT - PAD.bottom}
              />
              <path className="analytics-area-score" d={buildAreaPath(validScores, 100)} />
              <polyline
                className="analytics-line-score"
                fill="none"
                points={buildPolylinePoints(validScores, 100)}
                strokeWidth="2.5"
              />
            </svg>
          ) : (
            <div className="analytics-chart-empty" role="status">
              <strong>
                {isLoading
                  ? 'Loading safety score trend data…'
                  : status === 'error'
                    ? 'Unable to load safety score trend data.'
                    : isReady
                      ? 'No verified safety scores available for the selected period.'
                      : 'Awaiting analytics API'}
              </strong>
              <span>
                Snapshots marked INSUFFICIENT_COVERAGE are withheld and never plotted as score 0.
              </span>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}

export default IncidentTrendChart
