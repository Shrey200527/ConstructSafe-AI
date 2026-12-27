import { useCallback, useEffect, useRef, useState } from 'react'
import Icon from '../components/layout/Icon.jsx'
import ZoneFiltersToolbar from '../components/zones/ZoneFiltersToolbar.jsx'
import ZoneForm from '../components/zones/ZoneForm.jsx'
import ZoneSummaryCards from '../components/zones/ZoneSummaryCards.jsx'
import ZoneTable from '../components/zones/ZoneTable.jsx'
import { demoZones } from '../services/dashboardData.js'
import {
  ApiError,
  createZone,
  deactivateZone,
  listZones,
  updateZone,
} from '../services/videoAnalysisService.js'

const PAGE_SIZE = 20
const DEFAULT_FILTERS = Object.freeze({
  search: '',
  zoneType: '',
  criticality: '',
  isActive: '',
})

function ZoneConfigurationPage({
  onDirtyChange,
  userRole = 'SAFETY_OFFICER',
  liveMode = false,
  demoMode = false,
}) {
  const canManageZones = userRole === 'ADMIN' || userRole === 'SAFETY_OFFICER'
  const [view, setView] = useState('list') // list | create | edit
  const [editingZone, setEditingZone] = useState(null)
  const [isFormDirty, setIsFormDirty] = useState(false)

  const [filters, setFilters] = useState(DEFAULT_FILTERS)
  const [offset, setOffset] = useState(0)
  const [zones, setZones] = useState([])
  const [total, setTotal] = useState(0)
  const [status, setStatus] = useState(liveMode ? 'loading' : 'unavailable')
  const [errorMessage, setErrorMessage] = useState('')
  const [actionError, setActionError] = useState('')
  const [deactivatingId, setDeactivatingId] = useState(null)
  const [reloadTick, setReloadTick] = useState(0)
  const requestIdRef = useRef(0)

  const isFormView = view === 'create' || view === 'edit'

  useEffect(() => {
    onDirtyChange?.(isFormView && isFormDirty)
  }, [isFormView, isFormDirty, onDirtyChange])

  useEffect(() => {
    return () => {
      onDirtyChange?.(false)
    }
  }, [onDirtyChange])

  useEffect(() => {
    if (!liveMode) {
      return undefined
    }
    const requestId = requestIdRef.current + 1
    requestIdRef.current = requestId

    const isActiveParam =
      filters.isActive === 'true' ? true : filters.isActive === 'false' ? false : undefined

    listZones({
      search: filters.search,
      zoneType: filters.zoneType,
      criticality: filters.criticality || undefined,
      isActive: isActiveParam,
      limit: PAGE_SIZE,
      offset,
    })
      .then((data) => {
        if (requestIdRef.current !== requestId) {
          return
        }
        setZones(Array.isArray(data?.items) ? data.items : [])
        setTotal(Number.isFinite(data?.total) ? data.total : 0)
        setStatus('ready')
      })
      .catch((err) => {
        if (requestIdRef.current !== requestId) {
          return
        }
        setStatus('error')
        setErrorMessage(
          err instanceof ApiError ? err.message : 'Failed to load zones from the backend.',
        )
      })

    return () => {
      requestIdRef.current += 1
    }
  }, [liveMode, filters, offset, reloadTick])

  function confirmLeaveForm() {
    if (!isFormView || !isFormDirty) {
      return true
    }
    return window.confirm('Discard unsaved zone changes?')
  }

  const handleForceReturnToList = useCallback(() => {
    setIsFormDirty(false)
    setEditingZone(null)
    setActionError('')
    setView('list')
  }, [])

  function handleOpenCreate() {
    if (!canManageZones || !confirmLeaveForm()) {
      return
    }
    setIsFormDirty(false)
    setEditingZone(null)
    setActionError('')
    setView('create')
  }

  function handleOpenEdit(zone) {
    if (!canManageZones || !confirmLeaveForm()) {
      return
    }
    setIsFormDirty(false)
    setEditingZone(zone)
    setActionError('')
    setView('edit')
  }

  function handleReturnToList() {
    if (!confirmLeaveForm()) {
      return
    }
    handleForceReturnToList()
  }

  async function handleSubmitZone(payload) {
    setActionError('')
    try {
      if (view === 'edit' && editingZone?.id) {
        const { zone_id: _ignored, ...updatePayload } = payload
        void _ignored
        await updateZone(editingZone.id, updatePayload)
      } else {
        await createZone(payload)
      }
      setIsFormDirty(false)
      setEditingZone(null)
      setView('list')
      setReloadTick((t) => t + 1)
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Failed to save zone.'
      setActionError(msg)
      throw err
    }
  }

  async function handleDeactivateZone(zone) {
    if (!canManageZones || !zone?.id) {
      return
    }
    if (!window.confirm(`Deactivate zone "${zone.name || zone.zone_id}"?`)) {
      return
    }
    setDeactivatingId(zone.id)
    setActionError('')
    try {
      await deactivateZone(zone.id)
      setReloadTick((t) => t + 1)
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Failed to deactivate zone.')
    } finally {
      setDeactivatingId(null)
    }
  }

  const hasActiveFilters = Boolean(
    filters.search || filters.zoneType || filters.criticality || filters.isActive,
  )
  const useDemoZones =
    demoMode && status === 'ready' && total === 0 && !hasActiveFilters
  const displayedZones = useDemoZones ? demoZones : zones
  const displayedTotal = useDemoZones ? demoZones.length : total
  const hasPrev = !useDemoZones && offset > 0
  const hasNext = !useDemoZones && offset + PAGE_SIZE < total

  return (
    <div className="zone-config-page">
      {(!liveMode || useDemoZones) && (
        <div className="demo-notice demo-notice-loading" role="note">
          <span className="demo-notice-icon">
            <Icon name="warning" size={18} />
          </span>
          <div>
            <strong>{useDemoZones ? 'DEMO / SAMPLE DATA' : 'Awaiting backend integration'}</strong>
            <span>
              {useDemoZones
                ? 'Showing read-only illustrative sample zones because Demo Mode is enabled and no persisted zones exist yet.'
                : 'This workspace is ready for Zone API integration. No live zone records, statistics, or persistence endpoints are connected yet.'}
            </span>
          </div>
        </div>
      )}

      <div className="dashboard-heading">
        <div>
          <span className="eyebrow">SITE SAFETY BOUNDARIES</span>
          <h1>Zone Configuration</h1>
          <p>
            Manage restricted and monitored construction-site zones used for safety
            evaluation and incident context.
          </p>
        </div>

        <div className="zone-heading-actions">
          {isFormView ? (
            <button
              className="incident-filter-button"
              onClick={handleReturnToList}
              type="button"
            >
              Back to zones
            </button>
          ) : canManageZones ? (
            <>
              <button
                aria-describedby="create-zone-note"
                className="zone-create-button zone-create-button-enabled"
                onClick={handleOpenCreate}
                type="button"
              >
                <Icon name="zones" size={16} />
                <span>Create Zone</span>
              </button>
              <span className="zone-create-note" id="create-zone-note">
                {liveMode
                  ? 'Saves directly to the backend Zone API'
                  : 'Opens local form · saving awaits backend API'}
              </span>
            </>
          ) : (
            <span className="zone-create-note">
              Read-only access ({userRole.replaceAll('_', ' ')})
            </span>
          )}
        </div>
      </div>

      {(errorMessage || actionError) && (
        <div className="incident-detail-error" role="alert" style={{ marginBottom: '16px' }}>
          <div className="incident-detail-error-message">
            <Icon name="warning" size={16} />
            <span>{actionError || errorMessage}</span>
          </div>
          {liveMode && status === 'error' && (
            <button
              className="incident-detail-retry"
              onClick={() => {
                setStatus('loading')
                setErrorMessage('')
                setReloadTick((t) => t + 1)
              }}
              type="button"
            >
              Retry
            </button>
          )}
        </div>
      )}

      {isFormView ? (
        <ZoneForm
          initialZone={editingZone}
          key={view === 'edit' ? (editingZone?.id ?? editingZone?.zone_id ?? 'edit') : 'create'}
          mode={view}
          onCancel={handleForceReturnToList}
          onDirtyChange={setIsFormDirty}
          onSubmit={liveMode ? handleSubmitZone : undefined}
          persistenceConnected={liveMode}
        />
      ) : (
        <>
          <ZoneSummaryCards
            isDemo={useDemoZones}
            status={status}
            total={displayedTotal}
            zones={displayedZones}
          />
          <ZoneFiltersToolbar
            apiConnected={liveMode}
            filters={filters}
            onChange={(next) => {
              setFilters(next)
              setOffset(0)
            }}
            onReset={() => {
              setFilters(DEFAULT_FILTERS)
              setOffset(0)
            }}
          />
          <ZoneTable
            canManage={canManageZones}
            deactivatingId={deactivatingId}
            isDemo={useDemoZones}
            onDeactivateZone={liveMode && !useDemoZones ? handleDeactivateZone : undefined}
            onEditZone={useDemoZones ? undefined : handleOpenEdit}
            status={status}
            zones={displayedZones}
          />
          {liveMode && total > PAGE_SIZE && (
            <div className="incident-pagination" style={{ display: 'flex', gap: '12px', alignItems: 'center', marginTop: '12px' }}>
              <button
                className="incident-filter-button"
                disabled={!hasPrev}
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                type="button"
              >
                Previous
              </button>
              <span className="date-range-caption">
                Showing {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total}
              </span>
              <button
                className="incident-filter-button"
                disabled={!hasNext}
                onClick={() => setOffset(offset + PAGE_SIZE)}
                type="button"
              >
                Next
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}

export default ZoneConfigurationPage
