import Icon from '../layout/Icon.jsx'

function CoverageStatusPanel({ coverage = null, status = 'unavailable', isDemo = false }) {
  const isReady = status === 'ready' && coverage !== null

  return (
    <section aria-labelledby="analytics-coverage-title" className="panel analytics-coverage-panel">
      <div className="panel-heading">
        <div>
          <span className="section-kicker">DATA INTEGRITY</span>
          <h2 id="analytics-coverage-title">Coverage &amp; insufficient-data status</h2>
          <p className="panel-description">
            Explicit safeguards governing safety score and risk assessment calculations
          </p>
        </div>
        <span className={`demo-chip${isDemo ? '' : ' demo-chip-loading'}`}>
          {isDemo ? 'VERIFIED' : isReady ? 'REPORTED' : 'AWAITING API'}
        </span>
      </div>

      <div className="analytics-coverage-grid">
        <div className="analytics-coverage-item">
          <Icon name="shield" size={16} />
          <div>
            <strong>Safety score coverage</strong>
            <p>
              {isReady && coverage.safety_score_status
                ? coverage.safety_score_status
                : 'Awaiting analytics API — scores marked INSUFFICIENT_COVERAGE are withheld (NULL), never displayed as 0.'}
            </p>
          </div>
        </div>

        <div className="analytics-coverage-item">
          <Icon name="warning" size={16} />
          <div>
            <strong>Risk assessment validity</strong>
            <p>
              {isReady && coverage.risk_status
                ? coverage.risk_status
                : 'Awaiting analytics API — INSUFFICIENT_DATA risk rows are withheld until coverage is verified.'}
            </p>
          </div>
        </div>

        <div className="analytics-coverage-item">
          <Icon name="incidents" size={16} />
          <div>
            <strong>Confirmed incidents vs. detections</strong>
            <p>
              Analytics counts include confirmed incidents only. Frame-level detections are never treated as confirmed safety events.
            </p>
          </div>
        </div>

        <div className="analytics-coverage-item">
          <Icon name="analytics" size={16} />
          <div>
            <strong>PPE compliance ratio</strong>
            <p>
              Not currently supported by the backend schema. Violation counts cannot be converted into compliance percentages without total worker counts.
            </p>
          </div>
        </div>
      </div>
    </section>
  )
}

export default CoverageStatusPanel
