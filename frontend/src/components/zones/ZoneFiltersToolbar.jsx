function ZoneFiltersToolbar({
  apiConnected = false,
  filters = { search: '', zoneType: '', criticality: '', isActive: '' },
  onChange,
  onReset,
}) {
  const disabled = !apiConnected

  function update(patch) {
    onChange?.({ ...filters, ...patch })
  }

  return (
    <section className="panel zone-toolbar" aria-label="Zone search and filters">
      <div className="zone-toolbar-grid">
        <label className="incident-filter-field" htmlFor="zone-search-input">
          <span>Search zones</span>
          <input
            aria-describedby="zone-toolbar-note"
            disabled={disabled}
            id="zone-search-input"
            onChange={(event) => update({ search: event.target.value })}
            placeholder="Zone ID or name"
            readOnly={disabled}
            type="search"
            value={filters.search}
          />
        </label>

        <label className="incident-filter-field" htmlFor="zone-filter-type">
          <span>Zone type</span>
          <input
            aria-describedby="zone-toolbar-note"
            disabled={disabled}
            id="zone-filter-type"
            onChange={(event) => update({ zoneType: event.target.value })}
            placeholder="e.g. RESTRICTED"
            readOnly={disabled}
            type="text"
            value={filters.zoneType}
          />
        </label>

        <label className="incident-filter-field" htmlFor="zone-filter-criticality">
          <span>Criticality</span>
          <select
            aria-describedby="zone-toolbar-note"
            disabled={disabled}
            id="zone-filter-criticality"
            onChange={(event) => update({ criticality: event.target.value })}
            value={filters.criticality}
          >
            <option value="">All levels</option>
            <option value="LOW">LOW</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="HIGH">HIGH</option>
            <option value="CRITICAL">CRITICAL</option>
          </select>
        </label>

        <label className="incident-filter-field" htmlFor="zone-filter-status">
          <span>Status</span>
          <select
            aria-describedby="zone-toolbar-note"
            disabled={disabled}
            id="zone-filter-status"
            onChange={(event) => update({ isActive: event.target.value })}
            value={filters.isActive}
          >
            <option value="">All statuses</option>
            <option value="true">Active</option>
            <option value="false">Inactive</option>
          </select>
        </label>
      </div>

      <div className="reports-config-footer">
        <p className="zone-toolbar-note" id="zone-toolbar-note">
          {apiConnected
            ? 'Filters query the backend Zone API directly.'
            : 'Search and filtering will activate once the backend Zone API is connected.'}
        </p>
        {apiConnected && onReset && (
          <button className="incident-filter-button" onClick={onReset} type="button">
            Reset filters
          </button>
        )}
      </div>
    </section>
  )
}

export default ZoneFiltersToolbar
