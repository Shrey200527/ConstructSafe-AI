import { useEffect, useId, useRef, useState } from 'react'
import Icon from '../layout/Icon.jsx'
import ZonePolygonEditor from './ZonePolygonEditor.jsx'
import { validatePolygonForClosure } from './polygonValidation.js'

const MAX_ZONE_ID_LENGTH = 100
const MAX_ZONE_NAME_LENGTH = 150
const MAX_ZONE_TYPE_LENGTH = 64
const MAX_SITE_NAME_LENGTH = 150

const CRITICALITY_OPTIONS = Object.freeze(['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'])

function buildInitialState(mode, initialZone) {
  const isEdit = mode === 'edit' && Boolean(initialZone)
  const polygon = isEdit && Array.isArray(initialZone.polygon)
    ? initialZone.polygon.map((pair) => [...pair])
    : []
  return {
    zoneId: isEdit ? String(initialZone.zone_id ?? '') : '',
    name: isEdit ? String(initialZone.name ?? '') : '',
    zoneType: isEdit ? String(initialZone.zone_type ?? '') : '',
    criticality: isEdit && CRITICALITY_OPTIONS.includes(initialZone.criticality)
      ? initialZone.criticality
      : '',
    siteName: isEdit && initialZone.site_name ? String(initialZone.site_name) : '',
    isActive: isEdit ? Boolean(initialZone.is_active) : true,
    polygon,
    polygonClosed: isEdit && polygon.length >= 3,
  }
}

function serializeFormSnapshot(state) {
  return JSON.stringify({
    zoneId: state.zoneId,
    name: state.name,
    zoneType: state.zoneType,
    criticality: state.criticality,
    siteName: state.siteName,
    isActive: state.isActive,
    polygon: state.polygon,
    polygonClosed: state.polygonClosed,
  })
}

function validateZoneForm(state) {
  const errors = {}
  const trimmedZoneId = state.zoneId.trim()
  const trimmedName = state.name.trim()
  const trimmedZoneType = state.zoneType.trim()
  const trimmedSiteName = state.siteName.trim()

  if (!trimmedZoneId) {
    errors.zoneId = 'Zone ID is required.'
  } else if (trimmedZoneId.length > MAX_ZONE_ID_LENGTH) {
    errors.zoneId = `Zone ID must not exceed ${MAX_ZONE_ID_LENGTH} characters.`
  }

  if (!trimmedName) {
    errors.name = 'Zone name is required.'
  } else if (trimmedName.length > MAX_ZONE_NAME_LENGTH) {
    errors.name = `Zone name must not exceed ${MAX_ZONE_NAME_LENGTH} characters.`
  }

  if (!trimmedZoneType) {
    errors.zoneType = 'Zone type is required.'
  } else if (trimmedZoneType.length > MAX_ZONE_TYPE_LENGTH) {
    errors.zoneType = `Zone type must not exceed ${MAX_ZONE_TYPE_LENGTH} characters.`
  }

  if (!CRITICALITY_OPTIONS.includes(state.criticality)) {
    errors.criticality = 'Select a valid criticality level (LOW, MEDIUM, HIGH, or CRITICAL).'
  }

  if (trimmedSiteName.length > MAX_SITE_NAME_LENGTH) {
    errors.siteName = `Site name must not exceed ${MAX_SITE_NAME_LENGTH} characters.`
  }

  const polygonCheck = validatePolygonForClosure(state.polygon)
  if (!polygonCheck.valid) {
    errors.polygon = polygonCheck.error
  } else if (!state.polygonClosed) {
    errors.polygon = 'Close the polygon before submitting the zone.'
  }

  return errors
}

function ZoneForm({
  mode = 'create',
  initialZone = null,
  onSubmit,
  onCancel,
  onDirtyChange,
  isSubmitting = false,
  submitError = '',
  persistenceConnected = false,
}) {
  const headingId = useId()
  const [baseline] = useState(() => buildInitialState(mode, initialZone))
  const [formState, setFormState] = useState(() => buildInitialState(mode, initialZone))
  const [errors, setErrors] = useState({})
  const [boundaryNotice, setBoundaryNotice] = useState('')
  const submitLockRef = useRef(false)

  const isEdit = mode === 'edit'
  const isDirty = serializeFormSnapshot(formState) !== serializeFormSnapshot(baseline)

  useEffect(() => {
    onDirtyChange?.(isDirty)
  }, [isDirty, onDirtyChange])

  useEffect(() => {
    return () => {
      onDirtyChange?.(false)
    }
  }, [onDirtyChange])

  useEffect(() => {
    if (!isDirty) {
      return undefined
    }
    function handleBeforeUnload(event) {
      event.preventDefault()
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', handleBeforeUnload)
    return () => {
      window.removeEventListener('beforeunload', handleBeforeUnload)
    }
  }, [isDirty])

  function updateField(field, value) {
    setFormState((current) => ({ ...current, [field]: value }))
    setBoundaryNotice('')
    if (errors[field]) {
      setErrors((current) => {
        const next = { ...current }
        delete next[field]
        return next
      })
    }
  }

  function confirmDiscardIfDirty() {
    if (!isDirty) {
      return true
    }
    return window.confirm('Discard unsaved zone changes?')
  }

  function handleCancel() {
    if (isSubmitting) {
      return
    }
    if (!confirmDiscardIfDirty()) {
      return
    }
    onCancel?.()
  }

  function handleReset() {
    if (isSubmitting) {
      return
    }
    if (!confirmDiscardIfDirty()) {
      return
    }
    setFormState(buildInitialState(mode, initialZone))
    setErrors({})
    setBoundaryNotice('')
  }

  async function handleSubmit(event) {
    event.preventDefault()
    if (isSubmitting || submitLockRef.current) {
      return
    }

    const nextErrors = validateZoneForm(formState)
    if (Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors)
      setBoundaryNotice('')
      return
    }

    setErrors({})
    const payload = {
      zone_id: formState.zoneId.trim(),
      name: formState.name.trim(),
      zone_type: formState.zoneType.trim(),
      criticality: formState.criticality,
      site_name: formState.siteName.trim() || null,
      is_active: formState.isActive,
      polygon: formState.polygon.map((pair) => [...pair]),
    }

    if (!persistenceConnected || typeof onSubmit !== 'function') {
      setBoundaryNotice(
        'Form validation passed, but the backend Zone API is not yet connected. No zone was saved.',
      )
      return
    }

    submitLockRef.current = true
    try {
      await onSubmit(payload)
    } finally {
      submitLockRef.current = false
    }
  }

  return (
    <form className="zone-form" noValidate onSubmit={handleSubmit}>
      <div className="panel zone-form-card">
        <div className="panel-heading">
          <div>
            <span className="section-kicker">
              {isEdit ? 'EDIT SAFETY ZONE' : 'NEW SAFETY ZONE'}
            </span>
            <h2 id={headingId}>
              {isEdit ? `Edit ${baseline.name || baseline.zoneId}` : 'Create safety zone'}
            </h2>
            <p className="panel-description">
              Configure zone metadata and its normalized [0, 1] boundary polygon.
            </p>
          </div>
          <span className="demo-chip demo-chip-loading">
            {persistenceConnected ? (isEdit ? 'EDIT' : 'CREATE') : 'API PENDING'}
          </span>
        </div>

        {!persistenceConnected && (
          <div className="demo-notice demo-notice-loading" role="note">
            <span className="demo-notice-icon">
              <Icon name="warning" size={18} />
            </span>
            <div>
              <strong>Persistence not connected</strong>
              <span>
                You can fill and validate all fields locally. Saving is disabled until the
                backend Zone API contract is confirmed and implemented.
              </span>
            </div>
          </div>
        )}

        <div className="zone-form-grid">
          <label className="incident-filter-field" htmlFor="zone-form-id">
            <span>Zone ID *</span>
            <input
              aria-describedby={errors.zoneId ? 'zone-form-id-error' : undefined}
              aria-invalid={errors.zoneId ? true : undefined}
              disabled={isSubmitting || isEdit}
              id="zone-form-id"
              maxLength={MAX_ZONE_ID_LENGTH}
              onChange={(event) => updateField('zoneId', event.target.value)}
              placeholder="e.g. MACHINE_CRANE_01"
              required
              type="text"
              value={formState.zoneId}
            />
            {errors.zoneId && (
              <span className="zone-field-error" id="zone-form-id-error" role="alert">
                {errors.zoneId}
              </span>
            )}
          </label>

          <label className="incident-filter-field" htmlFor="zone-form-name">
            <span>Zone Name *</span>
            <input
              aria-describedby={errors.name ? 'zone-form-name-error' : undefined}
              aria-invalid={errors.name ? true : undefined}
              disabled={isSubmitting}
              id="zone-form-name"
              maxLength={MAX_ZONE_NAME_LENGTH}
              onChange={(event) => updateField('name', event.target.value)}
              placeholder="e.g. Tower Crane Perimeter"
              required
              type="text"
              value={formState.name}
            />
            {errors.name && (
              <span className="zone-field-error" id="zone-form-name-error" role="alert">
                {errors.name}
              </span>
            )}
          </label>

          <label className="incident-filter-field" htmlFor="zone-form-type">
            <span>Zone Type *</span>
            <input
              aria-describedby={errors.zoneType ? 'zone-form-type-error' : undefined}
              aria-invalid={errors.zoneType ? true : undefined}
              disabled={isSubmitting}
              id="zone-form-type"
              maxLength={MAX_ZONE_TYPE_LENGTH}
              onChange={(event) => updateField('zoneType', event.target.value)}
              placeholder="Enter zone type"
              required
              type="text"
              value={formState.zoneType}
            />
            {errors.zoneType && (
              <span className="zone-field-error" id="zone-form-type-error" role="alert">
                {errors.zoneType}
              </span>
            )}
          </label>

          <label className="incident-filter-field" htmlFor="zone-form-criticality">
            <span>Criticality *</span>
            <select
              aria-describedby={errors.criticality ? 'zone-form-criticality-error' : undefined}
              aria-invalid={errors.criticality ? true : undefined}
              disabled={isSubmitting}
              id="zone-form-criticality"
              onChange={(event) => updateField('criticality', event.target.value)}
              required
              value={formState.criticality}
            >
              <option value="">Select criticality</option>
              {CRITICALITY_OPTIONS.map((level) => (
                <option key={level} value={level}>{level}</option>
              ))}
            </select>
            {errors.criticality && (
              <span className="zone-field-error" id="zone-form-criticality-error" role="alert">
                {errors.criticality}
              </span>
            )}
          </label>

          <label className="incident-filter-field" htmlFor="zone-form-site">
            <span>Site Name (optional)</span>
            <input
              aria-describedby={errors.siteName ? 'zone-form-site-error' : undefined}
              aria-invalid={errors.siteName ? true : undefined}
              disabled={isSubmitting}
              id="zone-form-site"
              maxLength={MAX_SITE_NAME_LENGTH}
              onChange={(event) => updateField('siteName', event.target.value)}
              placeholder="e.g. Pune Construction Site"
              type="text"
              value={formState.siteName}
            />
            {errors.siteName && (
              <span className="zone-field-error" id="zone-form-site-error" role="alert">
                {errors.siteName}
              </span>
            )}
          </label>

          <label className="incident-filter-field" htmlFor="zone-form-status">
            <span>Status</span>
            <select
              disabled={isSubmitting}
              id="zone-form-status"
              onChange={(event) => updateField('isActive', event.target.value === 'active')}
              value={formState.isActive ? 'active' : 'inactive'}
            >
              <option value="active">Active</option>
              <option value="inactive">Inactive</option>
            </select>
          </label>
        </div>
      </div>

      <ZonePolygonEditor
        disabled={isSubmitting}
        isClosed={formState.polygonClosed}
        onChange={(nextPolygon) => updateField('polygon', nextPolygon)}
        onClosedChange={(nextClosed) => updateField('polygonClosed', nextClosed)}
        vertices={formState.polygon}
      />

      {errors.polygon && (
        <p className="video-validation-error" role="alert">
          <Icon name="warning" size={16} />
          <span>{errors.polygon}</span>
        </p>
      )}

      {submitError && (
        <p className="video-validation-error" role="alert">
          <Icon name="warning" size={16} />
          <span>{submitError}</span>
        </p>
      )}

      {boundaryNotice && (
        <div className="demo-notice demo-notice-loading" role="status" aria-live="polite">
          <span className="demo-notice-icon">
            <Icon name="warning" size={18} />
          </span>
          <div>
            <strong>Not saved (API pending)</strong>
            <span>{boundaryNotice}</span>
          </div>
        </div>
      )}

      <div className="zone-form-actions">
        <button
          className="incident-filter-button"
          disabled={isSubmitting}
          onClick={handleCancel}
          type="button"
        >
          Cancel
        </button>
        <button
          className="incident-filter-button"
          disabled={isSubmitting || !isDirty}
          onClick={handleReset}
          type="button"
        >
          Reset
        </button>
        <button
          className="incident-filter-button zone-polygon-primary-btn"
          disabled={isSubmitting}
          type="submit"
        >
          {isSubmitting
            ? 'Saving…'
            : persistenceConnected
              ? (isEdit ? 'Save changes' : 'Create zone')
              : 'Validate zone'}
        </button>
      </div>
    </form>
  )
}

export default ZoneForm
