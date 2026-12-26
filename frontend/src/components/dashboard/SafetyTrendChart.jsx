const chartBounds = {
  left: 48,
  right: 752,
  top: 20,
  bottom: 200,
}

const yTicks = [80, 85, 90, 95, 100]

function formatShortDate(date) {
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(`${date}T00:00:00Z`))
}

function SafetyTrendChart({ data = [], rangeDays, mode = 'demo' }) {
  const isLive = mode === 'live'
  const isDemo = mode === 'demo'
  const safeData = Array.isArray(data)
    ? data.filter((item) => item && typeof item.compliance === 'number' && Number.isFinite(item.compliance))
    : []
  const chartWidth = chartBounds.right - chartBounds.left
  const chartHeight = chartBounds.bottom - chartBounds.top
  const points = safeData.map((item, index) => {
    const progress = safeData.length > 1 ? index / (safeData.length - 1) : 0.5

    return {
      ...item,
      x: chartBounds.left + progress * chartWidth,
      y: chartBounds.top + ((100 - item.compliance) / 20) * chartHeight,
    }
  })
  const linePath = points
    .map((point, index) => `${index === 0 ? 'M' : 'L'} ${point.x.toFixed(1)} ${point.y.toFixed(1)}`)
    .join(' ')
  const firstPoint = points[0]
  const lastPoint = points[points.length - 1]
  const areaPath = firstPoint && lastPoint
    ? `${linePath} L ${lastPoint.x.toFixed(1)} ${chartBounds.bottom} L ${firstPoint.x.toFixed(1)} ${chartBounds.bottom} Z`
    : ''
  const average = safeData.length
    ? safeData.reduce((sum, item) => sum + item.compliance, 0) / safeData.length
    : null
  const labelIndexes = [...new Set([
    0,
    Math.floor((points.length - 1) / 3),
    Math.floor(((points.length - 1) * 2) / 3),
    points.length - 1,
  ])].filter((index) => index >= 0)

  return (
    <section className="panel trend-panel" aria-labelledby="trend-title">
      <div className="panel-heading trend-heading">
        <div>
          <span className="section-kicker">SAFETY PERFORMANCE</span>
          <h2 id="trend-title">Safety trend</h2>
          <p className="panel-description">
            {isLive
              ? 'Coverage-verified safety scores from backend analytics'
              : isDemo
                ? 'Illustrative PPE compliance over time (DEMO sample data)'
                : 'No verified safety score trend available'}
          </p>
        </div>
        <span className={`demo-chip${!isLive && !isDemo ? ' demo-chip-loading' : ''}`}>
          {isLive ? 'LIVE' : isDemo ? 'DEMO' : 'NO DATA'}
        </span>
      </div>

      <div className="trend-summary">
        <strong>{average !== null ? `${average.toFixed(1)}%` : '—'}</strong>
        <span>
          {isLive
            ? 'average verified safety score'
            : isDemo
              ? 'average sample compliance'
              : 'withheld — no verified trend data'}
        </span>
      </div>

      <figure className="trend-figure">
        <svg
          aria-describedby="trend-chart-description"
          aria-labelledby="trend-chart-title"
          className="trend-chart"
          preserveAspectRatio="xMidYMid meet"
          role="img"
          viewBox="0 0 780 238"
        >
          <title id="trend-chart-title">DEMO PPE compliance trend for the past {rangeDays} days</title>
          <desc id="trend-chart-description">
            A sample line chart of daily PPE compliance percentages. These values are illustrative and are not AI detections.
          </desc>
          <defs>
            <linearGradient id="trend-area-fill" x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" stopColor="#e99542" stopOpacity="0.2" />
              <stop offset="100%" stopColor="#e99542" stopOpacity="0.01" />
            </linearGradient>
          </defs>
          {yTicks.map((tick) => {
            const y = chartBounds.top + ((100 - tick) / 20) * chartHeight

            return (
              <g key={tick}>
                <line
                  className="trend-grid-line"
                  x1={chartBounds.left}
                  x2={chartBounds.right}
                  y1={y}
                  y2={y}
                />
                <text className="trend-axis-label" textAnchor="end" x="38" y={y + 3}>
                  {tick}%
                </text>
              </g>
            )
          })}
          {areaPath && <path className="trend-area" d={areaPath} />}
          {linePath && <path className="trend-line" d={linePath} />}
          {lastPoint && (
            <>
              <circle className="trend-endpoint-halo" cx={lastPoint.x} cy={lastPoint.y} r="7" />
              <circle className="trend-endpoint" cx={lastPoint.x} cy={lastPoint.y} r="3.5" />
            </>
          )}
          {labelIndexes.map((index) => {
            const point = points[index]

            return point ? (
              <text
                className="trend-axis-label trend-date-label"
                key={point.date}
                textAnchor={index === 0 ? 'start' : index === points.length - 1 ? 'end' : 'middle'}
                x={point.x}
                y="225"
              >
                {formatShortDate(point.date)}
              </text>
            ) : null
          })}
        </svg>
        <figcaption className="trend-legend">
          <span className="legend-line" aria-hidden="true" />
          <span>{isLive ? 'LIVE · Verified safety score' : isDemo ? 'DEMO · PPE compliance' : 'Unavailable'}</span>
          <span className="trend-range">Past {rangeDays} days</span>
        </figcaption>
      </figure>
    </section>
  )
}

export default SafetyTrendChart