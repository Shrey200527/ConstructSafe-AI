function SeverityDistribution({ distribution, total }) {
  return (
    <section className="panel severity-panel" aria-labelledby="severity-title">
      <div className="panel-heading">
        <div>
          <span className="section-kicker">INCIDENT PROFILE</span>
          <h2 id="severity-title">Severity distribution</h2>
          <p className="panel-description">DEMO incident sample by severity</p>
        </div>
        <span className="demo-chip">DEMO</span>
      </div>

      <div className="severity-total">
        <strong>{String(total).padStart(2, '0')}</strong>
        <span>sample incidents in range</span>
      </div>

      <ul className="severity-list">
        {distribution.map((item) => {
          const percentage = total ? Math.round((item.count / total) * 100) : 0

          return (
            <li className="severity-item" key={item.severity}>
              <div className="severity-item-heading">
                <span className={`severity-label severity-label-${item.tone}`}>
                  <span className="severity-dot" aria-hidden="true" />
                  {item.severity}
                </span>
                <span className="severity-count">{item.count}</span>
              </div>
              <div
                aria-label={`${item.severity} severity: ${item.count} of ${total} demo incidents`}
                aria-valuemax="100"
                aria-valuemin="0"
                aria-valuenow={percentage}
                className={`severity-track severity-track-${item.tone}`}
                role="meter"
              >
                <span style={{ width: `${percentage}%` }} />
              </div>
            </li>
          )
        })}
      </ul>

      <p className="severity-note">Illustrative classifications only · not AI-verified</p>
    </section>
  )
}

export default SeverityDistribution