import Icon from '../layout/Icon.jsx'
import { REPORT_TYPES } from './reportTypes.js'

const DEFAULT_CONFIG = {
  reportType: 'SAFETY_SUMMARY',
  outputFormat: 'PDF',
  dateFrom: '',
  dateTo: '',
  siteName: '',
  zoneId: '',
  severity: '',
}

function ReportConfigPanel({
  config = DEFAULT_CONFIG,
  siteOptions = [],
  zoneOptions = [],
  apiConnected = false,
  canGenerate = true,
  isGenerating = false,
  error = '',
  onChange,
  onGenerate,
}) {
  const disabled = !apiConnected || !canGenerate || isGenerating
  const selectedType = REPORT_TYPES.find((item) => item.value === config.reportType) ?? REPORT_TYPES[0]

  function update(patch) {
    onChange?.({ ...config, ...patch })
  }

  return (
    <section aria-labelledby="report-config-title" className="panel reports-config-panel">
      <div className="panel-heading">
        <div>
          <span className="section-kicker">REPORT BUILDER</span>
          <h2 id="report-config-title">Configure report</h2>
          <p className="panel-description">{selectedType.description}</p>
        </div>
        <span className={`demo-chip${!apiConnected ? ' demo-chip-loading' : ''}`}>
          {apiConnected ? (canGenerate ? 'READY' : 'READ ONLY') : 'AWAITING API'}
        </span>
      </div>

      <form
        className="reports-config-form"
        onSubmit={(event) => {
          event.preventDefault()
          if (!disabled) {
            onGenerate?.(config)
          }
        }}
      >
        <div className="reports-config-grid">
          <label className="incident-filter-field" htmlFor="report-type">
            <span>Report type</span>
            <select
              aria-describedby="report-availability-note"
              disabled={disabled}
              id="report-type"
              onChange={(event) => update({ reportType: event.target.value })}
              value={config.reportType}
            >
              {REPORT_TYPES.map((type) => (
                <option key={type.value} value={type.value}>
                  {type.label}
                </option>
              ))}
            </select>
          </label>

          <label className="incident-filter-field" htmlFor="report-format">
            <span>Format</span>
            <select
              aria-describedby="report-availability-note"
              disabled={disabled}
              id="report-format"
              onChange={(event) => update({ outputFormat: event.target.value })}
              value={config.outputFormat ?? 'PDF'}
            >
              <option value="PDF">PDF document</option>
              <option value="CSV">CSV export</option>
            </select>
          </label>

          <label className="incident-filter-field" htmlFor="report-date-from">
            <span>From date</span>
            <input
              aria-describedby="report-availability-note"
              disabled={disabled}
              id="report-date-from"
              onChange={(event) => update({ dateFrom: event.target.value })}
              type="date"
              value={config.dateFrom}
            />
          </label>

          <label className="incident-filter-field" htmlFor="report-date-to">
            <span>To date</span>
            <input
              aria-describedby="report-availability-note"
              disabled={disabled}
              id="report-date-to"
              onChange={(event) => update({ dateTo: event.target.value })}
              type="date"
              value={config.dateTo}
            />
          </label>

          <label className="incident-filter-field" htmlFor="report-site">
            <span>Site (optional)</span>
            {siteOptions.length > 0 ? (
              <select
                aria-describedby="report-availability-note"
                disabled={disabled}
                id="report-site"
                onChange={(event) => update({ siteName: event.target.value })}
                value={config.siteName}
              >
                <option value="">All sites</option>
                {siteOptions.map((site) => (
                  <option key={site} value={site}>{site}</option>
                ))}
              </select>
            ) : (
              <input
                aria-describedby="report-availability-note"
                disabled={disabled}
                id="report-site"
                onChange={(event) => update({ siteName: event.target.value })}
                placeholder="All sites"
                type="text"
                value={config.siteName}
              />
            )}
          </label>

          <label className="incident-filter-field" htmlFor="report-zone">
            <span>Zone (optional)</span>
            <select
              aria-describedby="report-availability-note"
              disabled={disabled}
              id="report-zone"
              onChange={(event) => update({ zoneId: event.target.value })}
              value={config.zoneId}
            >
              <option value="">All zones</option>
              {zoneOptions.map((zone) => (
                <option key={zone.zone_id} value={zone.zone_id}>
                  {zone.name ? `${zone.name} (${zone.zone_id})` : zone.zone_id}
                </option>
              ))}
            </select>
          </label>

          <label className="incident-filter-field" htmlFor="report-severity">
            <span>Severity (optional)</span>
            <select
              aria-describedby="report-availability-note"
              disabled={disabled}
              id="report-severity"
              onChange={(event) => update({ severity: event.target.value })}
              value={config.severity ?? ''}
            >
              <option value="">All severities</option>
              <option value="LOW">LOW</option>
              <option value="MEDIUM">MEDIUM</option>
              <option value="HIGH">HIGH</option>
              <option value="CRITICAL">CRITICAL</option>
            </select>
          </label>
        </div>

        {error && (
          <div className="incident-detail-error" role="alert">
            <div className="incident-detail-error-message">
              <Icon name="warning" size={16} />
              <span>{error}</span>
            </div>
          </div>
        )}

        <div className="reports-config-footer">
          <p className="date-range-caption" id="report-availability-note">
            {!apiConnected
              ? 'Report generation is disabled until backend report endpoints are connected. No fake reports or downloads are produced.'
              : canGenerate
                ? 'Reports include confirmed incidents only and preserve INSUFFICIENT_COVERAGE / INSUFFICIENT_DATA states.'
                : 'Your role has download-only access. Ask an Admin or Safety Officer to generate new reports.'}
          </p>
          <button
            className={`zone-create-button${apiConnected && canGenerate ? ' zone-create-button-enabled' : ''}`}
            disabled={disabled}
            type="submit"
          >
            <Icon name="reports" size={16} />
            <span>{isGenerating ? 'Generating…' : 'Generate Report'}</span>
          </button>
        </div>
      </form>
    </section>
  )
}

export default ReportConfigPanel
