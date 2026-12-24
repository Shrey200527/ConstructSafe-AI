function AnalyticsFilterBar({
  filters = { dateFrom: '', dateTo: '', zoneId: '', bucket: 'day' },
  zoneOptions = [],
  apiConnected = false,
  onChange,
  onReset,
}) {
  const disabled = !apiConnected

  function update(patch) {
    onChange?.({ ...filters, ...patch })
  }

  return (
    <section className="panel analytics-filters" aria-label="Safety analytics filters">
      <div className="analytics-filters-grid">
        <label className="incident-filter-field" htmlFor="analytics-date-from">
          <span>From date</span>
          <input
            aria-describedby={disabled ? 'analytics-filters-note' : undefined}
            disabled={disabled}
            id="analytics-date-from"
            onChange={(event) => update({ dateFrom: event.target.value })}
            type="date"
            value={filters.dateFrom}
          />
        </label>

        <label className="incident-filter-field" htmlFor="analytics-date-to">
          <span>To date</span>
          <input
            aria-describedby={disabled ? 'analytics-filters-note' : undefined}
            disabled={disabled}
            id="analytics-date-to"
            onChange={(event) => update({ dateTo: event.target.value })}
            type="date"
            value={filters.dateTo}
          />
        </label>

        <label className="incident-filter-field" htmlFor="analytics-zone">
          <span>Zone</span>
          <select
            aria-describedby={disabled ? 'analytics-filters-note' : undefined}
            disabled={disabled}
            id="analytics-zone"
            onChange={(event) => update({ zoneId: event.target.value })}
            value={filters.zoneId}
          >
            <option value="">All zones</option>
            {zoneOptions.map((zone) => (
              <option key={zone.zone_id} value={zone.zone_id}>
                {zone.name ? `${zone.name} (${zone.zone_id})` : zone.zone_id}
              </option>
            ))}
          </select>
        </label>

        <label className="incident-filter-field" htmlFor="analytics-bucket">
          <span>Aggregation</span>
          <select
            aria-describedby={disabled ? 'analytics-filters-note' : undefined}
            disabled={disabled}
            id="analytics-bucket"
            onChange={(event) => update({ bucket: event.target.value })}
            value={filters.bucket}
          >
            <option value="day">Daily</option>
            <option value="week">Weekly</option>
            <option value="month">Monthly</option>
          </select>
        </label>
      </div>

      <div className="analytics-filters-footer">
        <span className="date-range-caption" id="analytics-filters-note">
          {disabled
            ? 'Filters are disabled until backend analytics aggregation endpoints are available.'
            : 'Filters apply to confirmed incidents, safety score snapshots, and risk assessments.'}
        </span>
        <button
          className="incident-filter-button"
          disabled={disabled}
          onClick={onReset}
          type="button"
        >
          Reset filters
        </button>
      </div>
    </section>
  )
}

export default AnalyticsFilterBar
