const STATUS_LABELS = {
  connected: 'Reachable (GET /health OK)',
  unavailable: 'Unavailable',
  checking: 'Checking…',
}

function SystemStatusSection({ backendStatus = 'checking' }) {
  const services = [
    {
      name: 'FastAPI Backend (/health)',
      status: STATUS_LABELS[backendStatus] ?? STATUS_LABELS.checking,
      note: 'Reachability only; does not confirm worker availability.',
    },
    {
      name: 'AI Processing Worker',
      status: 'Not reported by API',
      note: 'No dedicated worker health endpoint exists in the current API.',
    },
    {
      name: 'Confirmed Incidents API',
      status: 'Read-only (/api/v1/incidents)',
      note: 'No status-edit, assignment, or notes mutation endpoint yet.',
    },
    {
      name: 'Zone Configuration API',
      status: 'Available (/api/v1/zones)',
      note: 'CRUD and server-side normalized polygon validation connected.',
    },
    {
      name: 'Safety Analytics & Reports APIs',
      status: 'Available (/api/v1/analytics, /api/v1/reports)',
      note: 'Live DB-backed aggregations plus PDF and CSV report generation/downloads.',
    },
  ]

  return (
    <section aria-labelledby="settings-system-title" className="panel settings-section">
      <div className="panel-heading">
        <div>
          <span className="section-kicker">SYSTEM HEALTH</span>
          <h2 id="settings-system-title">Service availability</h2>
          <p className="panel-description">
            Honest status of connected and planned ConstructSafe AI services
          </p>
        </div>
      </div>

      <ul className="settings-service-list">
        {services.map((service) => (
          <li className="settings-service-item" key={service.name}>
            <div>
              <strong>{service.name}</strong>
              <p>{service.note}</p>
            </div>
            <span className="settings-service-status">{service.status}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default SystemStatusSection
