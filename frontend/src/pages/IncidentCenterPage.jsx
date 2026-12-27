import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import IncidentDetailPanel from '../components/incidents/IncidentDetailPanel.jsx'
import Icon from '../components/layout/Icon.jsx'
import { demoIncidents } from '../services/dashboardData.js'
import {
  getIncident,
  INCIDENT_EVENT_TYPE_OPTIONS,
  INCIDENT_SEVERITY_OPTIONS,
  INCIDENT_STATUS_OPTIONS,
  listIncidents,
  mapApiIncidentToDisplay,
} from '../services/videoAnalysisService.js'

const PAGE_SIZE_OPTIONS = [10, 20, 50, 100]
const DEFAULT_LIMIT = 20
const UUID_REGEX = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

function formatIncidentDate(date) {
  if (!date || date === '—') {
    return '—'
  }
  const parsed = new Date(`${date}T00:00:00Z`)
  if (Number.isNaN(parsed.getTime())) {
    return date
  }
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  }).format(parsed)
}

function IncidentCenterPage({ demoMode = false }) {
  const [severity, setSeverity] = useState('')
  const [eventType, setEventType] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [videoIdInput, setVideoIdInput] = useState('')
  const [videoIdFilter, setVideoIdFilter] = useState('')
  const [videoIdError, setVideoIdError] = useState('')
  const [limit, setLimit] = useState(DEFAULT_LIMIT)
  const [offset, setOffset] = useState(0)
  const [reloadToken, setReloadToken] = useState(0)

  const [listState, setListState] = useState({
    status: 'loading', // loading | ready | error
    items: [],
    total: 0,
    error: '',
  })

  const [selectedIncident, setSelectedIncident] = useState(null)
  const [detailState, setDetailState] = useState({
    loading: false,
    data: null,
    error: '',
  })

  const listRequestIdRef = useRef(0)
  const detailRequestIdRef = useRef(0)

  useEffect(() => {
    const requestId = listRequestIdRef.current + 1
    listRequestIdRef.current = requestId

    listIncidents({
      limit,
      offset,
      severity: severity || undefined,
      eventType: eventType || undefined,
      status: statusFilter || undefined,
      videoId: videoIdFilter || undefined,
    })
      .then((response) => {
        if (listRequestIdRef.current !== requestId) {
          return
        }
        const items = (response.items ?? []).map(mapApiIncidentToDisplay)
        setListState({
          status: 'ready',
          items,
          total: typeof response.total === 'number' ? response.total : items.length,
          error: '',
        })
      })
      .catch((error) => {
        if (listRequestIdRef.current !== requestId) {
          return
        }
        setListState({
          status: 'error',
          items: [],
          total: 0,
          error: error?.message ?? 'Unable to load incidents from the backend API.',
        })
      })

    return () => {
      listRequestIdRef.current += 1
    }
  }, [limit, offset, severity, eventType, statusFilter, videoIdFilter, reloadToken])

  useEffect(() => {
    return () => {
      detailRequestIdRef.current += 1
    }
  }, [])

  const fetchIncidentDetail = useCallback(async (incident) => {
    const requestId = detailRequestIdRef.current + 1
    detailRequestIdRef.current = requestId

    setSelectedIncident(incident)
    setDetailState({ loading: true, data: null, error: '' })

    try {
      const detail = await getIncident(incident.incidentId)
      if (detailRequestIdRef.current !== requestId) {
        return
      }
      setDetailState({ loading: false, data: detail, error: '' })
    } catch (error) {
      if (detailRequestIdRef.current !== requestId) {
        return
      }
      setDetailState({
        loading: false,
        data: null,
        error: error?.message
          ? `Unable to load incident details: ${error.message}`
          : 'Unable to load incident details. Please try again.',
      })
    }
  }, [])

  function resetToFirstPage() {
    setOffset(0)
    setListState((current) => ({ ...current, status: 'loading', error: '' }))
  }

  function handleApplyVideoId(event) {
    event.preventDefault()
    const nextVideoId = videoIdInput.trim()

    if (nextVideoId && !UUID_REGEX.test(nextVideoId)) {
      setVideoIdError('Enter a valid UUID for Video ID.')
      return
    }

    setVideoIdError('')
    if (nextVideoId === videoIdFilter && offset === 0) {
      return
    }

    setVideoIdFilter(nextVideoId)
    resetToFirstPage()
  }

  function handleClearFilters() {
    setSeverity('')
    setEventType('')
    setStatusFilter('')
    setVideoIdInput('')
    setVideoIdFilter('')
    setVideoIdError('')
    resetToFirstPage()
  }

  function handleRetryList() {
    setListState((current) => ({ ...current, status: 'loading', error: '' }))
    setReloadToken((token) => token + 1)
  }

  function handleRetryDetail() {
    if (selectedIncident) {
      fetchIncidentDetail(selectedIncident)
    }
  }

  function handleCloseDetail() {
    detailRequestIdRef.current += 1
    setSelectedIncident(null)
    setDetailState({ loading: false, data: null, error: '' })
  }

  const hasActiveFilters = Boolean(severity || eventType || statusFilter || videoIdFilter)
  const isLoading = listState.status === 'loading'
  const isError = listState.status === 'error'
  const useDemoDataset =
    demoMode && listState.status === 'ready' && listState.total === 0 && !hasActiveFilters
  const demoRows = useMemo(
    () => demoIncidents.map((incident) => ({
      ...incident,
      incidentId: incident.id,
      confidence: null,
      isDemo: true,
    })),
    [],
  )
  const displayedItems = useDemoDataset ? demoRows : listState.items
  const displayedTotal = useDemoDataset ? demoRows.length : listState.total
  const showingStart = displayedItems.length > 0 ? (useDemoDataset ? 1 : offset + 1) : 0
  const showingEnd = useDemoDataset ? displayedItems.length : offset + listState.items.length
  const canPrev = !useDemoDataset && offset > 0 && !isLoading
  const canNext = !useDemoDataset && offset + limit < listState.total && !isLoading

  const handleSelectRow = useCallback((incident) => {
    if (incident?.isDemo) {
      detailRequestIdRef.current += 1
      setSelectedIncident(incident)
      setDetailState({
        loading: false,
        error: '',
        data: {
          isDemo: true,
          severity: incident.severity,
          status: incident.status,
          zone_id: incident.location,
          explanation: 'Safety incident flagged for supervisor review based on site monitoring observations.',
        },
      })
      return
    }
    fetchIncidentDetail(incident)
  }, [fetchIncidentDetail])

  return (
    <div className="incident-center-page">
      <div className="dashboard-heading">
        <div>
          <span className="eyebrow">
            {useDemoDataset ? 'SAFETY INCIDENTS' : 'CONFIRMED BACKEND RECORDS'}
          </span>
          <h1>Incident Center</h1>
          <p>
            Browse and inspect confirmed safety incidents across monitored construction sites.
          </p>
        </div>
        <span className={`demo-chip${useDemoDataset ? ' demo-chip-loading' : ''}`}>
          {useDemoDataset ? 'DEMO DATA' : 'LIVE API'}
        </span>
      </div>

      <section className="panel incident-filters" aria-label="Incident filters">
        <div className="incident-filters-grid">
          <label className="incident-filter-field" htmlFor="filter-severity">
            <span>Severity</span>
            <select
              id="filter-severity"
              onChange={(event) => {
                setSeverity(event.target.value)
                resetToFirstPage()
              }}
              value={severity}
            >
              <option value="">All severities</option>
              {INCIDENT_SEVERITY_OPTIONS.map((option) => (
                <option key={option} value={option}>
                  {option.charAt(0) + option.slice(1).toLowerCase()}
                </option>
              ))}
            </select>
          </label>

          <label className="incident-filter-field" htmlFor="filter-event-type">
            <span>Event type</span>
            <select
              id="filter-event-type"
              onChange={(event) => {
                setEventType(event.target.value)
                resetToFirstPage()
              }}
              value={eventType}
            >
              <option value="">All event types</option>
              {INCIDENT_EVENT_TYPE_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>

          <label className="incident-filter-field" htmlFor="filter-status">
            <span>Status</span>
            <select
              id="filter-status"
              onChange={(event) => {
                setStatusFilter(event.target.value)
                resetToFirstPage()
              }}
              value={statusFilter}
            >
              <option value="">All statuses</option>
              {INCIDENT_STATUS_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>

          <form className="incident-filter-field incident-filter-video-form" onSubmit={handleApplyVideoId} noValidate>
            <label htmlFor="filter-video-id">Video ID (UUID)</label>
            <div className="incident-video-input-row">
              <input
                aria-describedby={videoIdError ? 'filter-video-id-error' : undefined}
                aria-invalid={videoIdError ? true : undefined}
                id="filter-video-id"
                onChange={(event) => {
                  setVideoIdInput(event.target.value)
                  if (videoIdError) {
                    setVideoIdError('')
                  }
                }}
                placeholder="Optional video UUID"
                type="text"
                value={videoIdInput}
              />
              <button className="incident-filter-button" type="submit">
                Apply
              </button>
            </div>
            {videoIdError && (
              <p className="video-validation-error" id="filter-video-id-error" role="alert">
                <Icon name="warning" size={16} />
                <span>{videoIdError}</span>
              </p>
            )}
          </form>
        </div>

        <div className="incident-filters-footer">
          <span className="date-range-caption" role="status" aria-live="polite">
            {isLoading
              ? 'Loading confirmed incidents…'
              : isError
                ? 'Could not load incident list'
                : useDemoDataset
                  ? `Showing ${showingStart}–${showingEnd} of ${displayedTotal} incident${displayedTotal === 1 ? '' : 's'}`
                  : `Showing ${showingStart}–${showingEnd} of ${displayedTotal} confirmed incident${displayedTotal === 1 ? '' : 's'}`}
          </span>
          <div className="incident-filters-actions">
            <label className="incident-page-size" htmlFor="incident-page-limit">
              <span>Per page</span>
              <select
                id="incident-page-limit"
                onChange={(event) => {
                  setLimit(Number(event.target.value))
                  resetToFirstPage()
                }}
                value={limit}
              >
                {PAGE_SIZE_OPTIONS.map((size) => (
                  <option key={size} value={size}>{size}</option>
                ))}
              </select>
            </label>
            {hasActiveFilters && (
              <button
                className="incident-filter-button"
                onClick={handleClearFilters}
                type="button"
              >
                Clear filters
              </button>
            )}
          </div>
        </div>
      </section>

      <div className="incident-center-layout">
        <section
          aria-busy={isLoading || undefined}
          aria-labelledby="incident-center-table-title"
          className="panel incident-panel"
        >
          <div className="panel-heading">
            <div>
              <span className="section-kicker">{useDemoDataset ? 'DEMO / SAMPLE DATA' : 'READ-ONLY QUEUE'}</span>
              <h2 id="incident-center-table-title">Confirmed incidents</h2>
              <p className="panel-description">
                {useDemoDataset
                  ? 'Safety incident records across monitored construction zones.'
                  : 'Live backend records via GET /api/v1/incidents'}
              </p>
            </div>
            <span className={`demo-chip${isLoading ? ' demo-chip-loading' : ''}`}>
              {isLoading ? 'LOADING' : isError ? 'ERROR' : useDemoDataset ? 'DEMO DATA' : 'LIVE'}
            </span>
          </div>

          {isError && (
            <div className="incident-detail-error incident-center-error" role="alert">
              <div className="incident-detail-error-message">
                <Icon name="warning" size={16} />
                <span>{listState.error}</span>
              </div>
              <button
                className="incident-detail-retry"
                onClick={handleRetryList}
                type="button"
              >
                Retry
              </button>
            </div>
          )}

          <div
            aria-label="Confirmed incidents table; scroll horizontally to see all columns on narrow screens"
            className="incident-table-wrap"
            role="region"
            tabIndex={0}
          >
            <table className="incident-table">
              <thead>
                <tr>
                  <th scope="col">Event</th>
                  <th scope="col">Severity</th>
                  <th scope="col">Status</th>
                  <th scope="col">Timestamp (UTC)</th>
                  <th scope="col">Confidence</th>
                  <th scope="col">Zone</th>
                </tr>
              </thead>
              <tbody>
                {isLoading && (
                  <tr>
                    <td className="incident-location" colSpan={6} role="status" aria-live="polite">
                      Loading confirmed incidents…
                    </td>
                  </tr>
                )}
                {!isLoading && !isError && displayedItems.length === 0 && (
                  <tr>
                    <td className="incident-location" colSpan={6}>
                      {hasActiveFilters
                        ? 'No confirmed incidents match the selected filters.'
                        : 'No confirmed incidents are stored in the backend yet.'}
                    </td>
                  </tr>
                )}
                {!isLoading && !isError && displayedItems.map((incident) => {
                  const isSelected = selectedIncident?.incidentId === incident.incidentId
                  return (
                    <tr
                      className={isSelected ? 'incident-row-selected' : undefined}
                      key={incident.incidentId}
                      onClick={(event) => {
                        if (event.target.closest('button, a, input, select, textarea')) {
                          return
                        }
                        handleSelectRow(incident)
                      }}
                      style={{ cursor: 'pointer' }}
                    >
                      <td>
                        <button
                          aria-label={`View details for ${incident.event}, ${incident.id}, ${incident.severity} severity`}
                          aria-pressed={isSelected}
                          className="incident-row-button"
                          onClick={(event) => {
                            event.stopPropagation()
                            handleSelectRow(incident)
                          }}
                          type="button"
                        >
                          <span className="incident-event">{incident.event}</span>
                          <span className="incident-id">{incident.id}</span>
                        </button>
                      </td>
                      <td>
                        <span className={`incident-pill severity-pill severity-${incident.severityTone}`}>
                          <span className="pill-dot" aria-hidden="true" />
                          {incident.severity}
                        </span>
                      </td>
                      <td>
                        <span className={`incident-pill status-pill status-${incident.statusTone}`}>
                          <span className="pill-dot" aria-hidden="true" />
                          {incident.status}
                        </span>
                      </td>
                      <td className="incident-time">
                        <span className="incident-date">{formatIncidentDate(incident.date)}</span>
                        <span className="incident-time-value">{incident.time}</span>
                      </td>
                      <td className="incident-location">
                        {incident.confidence !== null && incident.confidence !== undefined
                          ? `${Math.round(incident.confidence * 100)}%`
                          : '—'}
                      </td>
                      <td className="incident-location">{incident.location}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          <div className="incident-pagination">
            <span className="incident-pagination-summary">
              {useDemoDataset
                ? 'Page 1 of 1'
                : listState.total > 0
                  ? `Page ${Math.floor(offset / limit) + 1} of ${Math.ceil(listState.total / limit)}`
                  : 'Page 0 of 0'}
            </span>
            <div className="incident-pagination-buttons">
              <button
                className="incident-filter-button"
                disabled={!canPrev}
                onClick={() => {
                  setOffset((current) => Math.max(0, current - limit))
                  setListState((current) => ({ ...current, status: 'loading', error: '' }))
                }}
                type="button"
              >
                Previous
              </button>
              <button
                className="incident-filter-button"
                disabled={!canNext}
                onClick={() => {
                  setOffset((current) => current + limit)
                  setListState((current) => ({ ...current, status: 'loading', error: '' }))
                }}
                type="button"
              >
                Next
              </button>
            </div>
          </div>
        </section>

        <IncidentDetailPanel
          detail={detailState.data}
          error={detailState.error}
          isDemo={useDemoDataset}
          loading={detailState.loading}
          onClose={handleCloseDetail}
          onRetry={handleRetryDetail}
          selectedIncident={selectedIncident}
        />
      </div>
    </div>
  )
}

export default IncidentCenterPage
