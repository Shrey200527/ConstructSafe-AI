import { API_BASE_URL, API_V1 } from '../../services/videoAnalysisService.js'

const STATUS_LABELS = {
  connected: 'API connected',
  unavailable: 'Backend unavailable',
  checking: 'Checking backend…',
}

function WorkspaceInfoSection({ backendStatus = 'checking', healthChecking = false, onRetryConnection }) {
  const statusLabel = STATUS_LABELS[backendStatus] ?? STATUS_LABELS.checking

  return (
    <section aria-labelledby="settings-workspace-title" className="panel settings-section">
      <div className="panel-heading">
        <div>
          <span className="section-kicker">WORKSPACE</span>
          <h2 id="settings-workspace-title">Workspace information</h2>
          <p className="panel-description">
            Runtime frontend configuration and backend API reachability
          </p>
        </div>
        <button
          className="incident-filter-button"
          disabled={healthChecking || !onRetryConnection}
          onClick={onRetryConnection}
          type="button"
        >
          {healthChecking ? 'Checking…' : 'Retry health check'}
        </button>
      </div>

      <dl className="settings-kv-grid">
        <div>
          <dt>Application</dt>
          <dd>ConstructSafe AI</dd>
        </div>
        <div>
          <dt>FastAPI status</dt>
          <dd role="status" aria-live="polite">{statusLabel}</dd>
        </div>
        <div>
          <dt>Configured API base URL</dt>
          <dd><code>{API_BASE_URL}</code></dd>
        </div>
        <div>
          <dt>API v1 prefix</dt>
          <dd><code>{API_V1}</code></dd>
        </div>
        <div>
          <dt>Frontend mode</dt>
          <dd>{import.meta.env.MODE}</dd>
        </div>
      </dl>
    </section>
  )
}

export default WorkspaceInfoSection
