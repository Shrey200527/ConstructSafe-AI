import Icon from '../layout/Icon.jsx'

function ZoneTable({
  zones = [],
  status = 'unavailable', // unavailable | loading | ready | error
  canManage = false,
  onEditZone,
  onDeactivateZone,
  deactivatingId = null,
  isDemo = false,
}) {
  const isReady = status === 'ready'
  const isLoading = status === 'loading'
  const chipLabel = isDemo
    ? 'DEMO DATA'
    : isLoading
      ? 'LOADING'
      : status === 'error'
        ? 'ERROR'
        : isReady
          ? 'LIVE API'
          : 'AWAITING API'

  return (
    <section
      aria-busy={isLoading || undefined}
      aria-labelledby="zone-table-title"
      className="panel incident-panel"
    >
      <div className="panel-heading">
        <div>
          <span className="section-kicker">CONFIGURED ZONES</span>
          <h2 id="zone-table-title">Safety zones</h2>
          <p className="panel-description">
            {isDemo
              ? 'Configured monitoring and restricted-zone polygons across active sites.'
              : isReady
                ? 'Normalized monitoring and restricted-zone polygons persisted in the backend.'
                : 'Zone records will appear here once backend endpoints are integrated.'}
          </p>
        </div>
        <span className={`demo-chip${isDemo || !isReady ? ' demo-chip-loading' : ''}`}>{chipLabel}</span>
      </div>

      <div
        aria-label="Safety zones table; scroll horizontally to see all columns on narrow screens"
        className="incident-table-wrap"
        role="region"
        tabIndex={0}
      >
        <table className="incident-table zone-table">
          <thead>
            <tr>
              <th scope="col">Zone ID</th>
              <th scope="col">Zone Name</th>
              <th scope="col">Zone Type</th>
              <th scope="col">Criticality</th>
              <th scope="col">Status</th>
              <th scope="col">Actions</th>
            </tr>
          </thead>
          <tbody>
            {isLoading && (
              <tr>
                <td className="incident-location" colSpan={6} role="status">
                  Loading configured zones…
                </td>
              </tr>
            )}
            {!isLoading && zones.length === 0 && (
              <tr>
                <td colSpan={6}>
                  <div className="zone-empty-state" role="status" aria-live="polite">
                    <span className="zone-empty-icon">
                      <Icon name="zones" size={22} />
                    </span>
                    <div>
                      <h3>
                        {status === 'error'
                          ? 'Unable to load zones'
                          : isReady
                            ? 'No zones match the current filters'
                            : 'No zones are currently available'}
                      </h3>
                      <p>
                        {status === 'error'
                          ? 'The backend Zone API request failed. Verify the server connection and try again.'
                          : isReady
                            ? 'Create a safety zone or adjust your search and filter criteria.'
                            : 'Zone listing, creation, editing, and deactivation are awaiting backend Zone API integration.'}
                      </p>
                    </div>
                  </div>
                </td>
              </tr>
            )}
            {!isLoading && zones.map((zone) => {
              const rowKey = zone.id ?? zone.zone_id
              const isDeactivating = deactivatingId === zone.id
              return (
                <tr key={rowKey}>
                  <td><code>{zone.zone_id}</code></td>
                  <td>{zone.name}</td>
                  <td>{zone.zone_type}</td>
                  <td>
                    <span className={`incident-pill severity-pill severity-${(zone.criticality ?? 'low').toLowerCase()}`}>
                      <span className="pill-dot" aria-hidden="true" />
                      {zone.criticality}
                    </span>
                  </td>
                  <td>
                    <span className={`incident-pill status-pill status-${zone.is_active ? 'resolved' : 'review'}`}>
                      <span className="pill-dot" aria-hidden="true" />
                      {zone.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </td>
                  <td>
                    <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                      <button
                        aria-label={`Edit zone ${zone.name || zone.zone_id}`}
                        className="incident-filter-button"
                        disabled={!canManage || !onEditZone}
                        onClick={canManage && onEditZone ? () => onEditZone(zone) : undefined}
                        type="button"
                      >
                        Edit
                      </button>
                      {canManage && zone.is_active && onDeactivateZone && (
                        <button
                          aria-label={`Deactivate zone ${zone.name || zone.zone_id}`}
                          className="incident-filter-button"
                          disabled={isDeactivating}
                          onClick={() => onDeactivateZone(zone)}
                          type="button"
                        >
                          {isDeactivating ? 'Deactivating…' : 'Deactivate'}
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      <p className="table-footnote">
        {isDemo
          ? 'Deactivating a zone preserves historical incident and safety-score links.'
          : isReady
            ? 'Deactivating a zone preserves historical incident and safety-score links.'
            : 'Backend Zone API endpoints are not yet connected.'}
      </p>
    </section>
  )
}

export default ZoneTable
