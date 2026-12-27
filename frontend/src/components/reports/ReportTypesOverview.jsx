import { REPORT_TYPES } from './reportTypes.js'

function ReportTypesOverview({ apiConnected = false }) {
  return (
    <section aria-labelledby="report-types-title" className="panel reports-types-panel">
      <div className="panel-heading">
        <div>
          <span className="section-kicker">
            {apiConnected ? 'AVAILABLE CATEGORIES' : 'PLANNED CATEGORIES'}
          </span>
          <h2 id="report-types-title">Report categories</h2>
          <p className="panel-description">
            {apiConnected
              ? 'Backend-supported PDF and CSV report generation from persisted records'
              : 'Structured interfaces awaiting backend generation and storage endpoints'}
          </p>
        </div>
        <span className={`demo-chip${!apiConnected ? ' demo-chip-loading' : ''}`}>
          {apiConnected ? 'AVAILABLE' : 'PLANNED'}
        </span>
      </div>

      <div className="reports-types-grid">
        {REPORT_TYPES.map((type) => (
          <article className="reports-type-card" key={type.value}>
            <div className="reports-type-card-header">
              <h3>{type.label}</h3>
              <span className={`demo-chip${!apiConnected ? ' demo-chip-loading' : ''}`}>
                {apiConnected ? 'READY' : 'AWAITING API'}
              </span>
            </div>
            <p>{type.description}</p>
          </article>
        ))}
      </div>
    </section>
  )
}

export default ReportTypesOverview
