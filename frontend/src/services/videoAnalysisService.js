/**
 * Frontend boundary for recorded-video validation and backend API integration.
 * Implements the Member 3 provisional contract (docs/API-contracts/
 * member3-frontend-integration-draft.md + member3-job-ingestion-provisional.md).
 */

function parseOptionalPositiveInteger(value) {
  if (typeof value !== 'string' || value.trim() === '') {
    return null
  }

  const parsedValue = Number(value)
  return Number.isSafeInteger(parsedValue) && parsedValue > 0 ? parsedValue : null
}

export const VIDEO_FILE_POLICY = Object.freeze({
  accept: 'video/*',
  acceptedMimePrefix: 'video/',
  maxFileSizeBytes: parseOptionalPositiveInteger(
    import.meta.env.VITE_VIDEO_MAX_FILE_SIZE_BYTES,
  ),
})

export const VIDEO_ANALYSIS_INTEGRATION = Object.freeze({
  uploadAvailable: true,
  unavailableMessage:
    'Select a recorded video file, then upload it to queue a processing job.',
})

// [PROVISIONAL] Base URL pending Member 4 confirmation; defaults to local dev backend.
export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000'
).replace(/\/+$/, '')

export const API_V1 = `${API_BASE_URL}/api/v1`

export class ApiError extends Error {
  constructor(status, code, message, details = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

async function apiFetch(path, options = {}) {
  let response
  try {
    response = await fetch(`${API_V1}${path}`, options)
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'Could not reach the ConstructSafe AI backend.')
  }

  if (!response.ok) {
    let code = 'HTTP_ERROR'
    let message = `Request failed with status ${response.status}.`
    let details = {}
    try {
      const body = await response.json()
      if (body?.error) {
        code = body.error.code ?? code
        message = body.error.message ?? message
        details = body.error.details ?? {}
      }
    } catch {
      // Non-JSON error body — keep the generic message.
    }
    throw new ApiError(response.status, code, message, details)
  }

  return response.json()
}

export async function uploadRecordedVideo(file) {
  const formData = new FormData()
  formData.append('file', file)

  // Do not set Content-Type manually — the browser adds the multipart boundary.
  return apiFetch('/videos', { method: 'POST', body: formData })
}

export function getVideoDetails(videoId) {
  return apiFetch(`/videos/${encodeURIComponent(videoId)}`)
}

export function getJobStatus(jobId) {
  return apiFetch(`/jobs/${encodeURIComponent(jobId)}`)
}

export function listIncidents({ limit = 50, offset = 0 } = {}) {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) })
  return apiFetch(`/incidents?${params.toString()}`)
}

export function getIncident(incidentId) {
  return apiFetch(`/incidents/${encodeURIComponent(incidentId)}`)
}

export function checkBackendHealth() {
  return fetch(`${API_BASE_URL}/health`)
    .then((response) => response.ok)
    .catch(() => false)
}

export function validateRecordedVideo(file, policy = VIDEO_FILE_POLICY) {
  if (!file || typeof file.name !== 'string') {
    return { valid: false, error: 'Choose a recorded video file to continue.' }
  }

  if (!file.type || !file.type.toLowerCase().startsWith(policy.acceptedMimePrefix)) {
    return {
      valid: false,
      error: 'The browser could not verify this as a video file. Choose a recognized video format.',
    }
  }

  if (policy.maxFileSizeBytes && file.size > policy.maxFileSizeBytes) {
    return {
      valid: false,
      error: `This file exceeds the configured frontend selection limit of ${formatFileSize(policy.maxFileSizeBytes)}.`,
    }
  }

  return { valid: true, error: null }
}

export function formatFileSize(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) {
    return 'Unknown size'
  }

  if (bytes < 1024) {
    return `${bytes} bytes`
  }

  const units = ['KB', 'MB', 'GB', 'TB']
  let value = bytes / 1024
  let unitIndex = 0

  while (value >= 1024 && unitIndex < units.length - 1) {
    value /= 1024
    unitIndex += 1
  }

  return `${value.toFixed(value >= 10 ? 0 : 1)} ${units[unitIndex]}`
}

// ---------------------------------------------------------------------------
// API -> dashboard display mapping (provisional pending Member 4 sign-off)
// ---------------------------------------------------------------------------

const EVENT_TYPE_LABELS = {
  RESTRICTED_ZONE_INTRUSION: 'Restricted zone intrusion',
  UNSAFE_PROXIMITY: 'Unsafe worker proximity',
  NO_HELMET: 'PPE not detected — helmet',
  NO_VEST: 'PPE not detected — vest',
  FALL_LIKE_EVENT: 'Fall-like event',
}

const STATUS_DISPLAY = {
  OPEN: { label: 'Needs review', tone: 'needs-review' },
  UNDER_REVIEW: { label: 'Under review', tone: 'under-review' },
  INVESTIGATING: { label: 'Investigating', tone: 'investigating' },
  ESCALATED: { label: 'Escalated', tone: 'escalated' },
  RESOLVED: { label: 'Resolved', tone: 'resolved' },
  DISMISSED: { label: 'Dismissed', tone: 'resolved' },
}

const SEVERITY_PRIORITY = {
  CRITICAL: { label: 'Immediate', tone: 'immediate' },
  HIGH: { label: 'High', tone: 'high' },
  MEDIUM: { label: 'Standard', tone: 'standard' },
  LOW: { label: 'Low', tone: 'low' },
}

function formatIncidentDateParts(isoTimestamp) {
  const date = new Date(isoTimestamp)
  if (Number.isNaN(date.getTime())) {
    return { date: '—', time: '—' }
  }
  return {
    date: date.toISOString().slice(0, 10),
    time: new Intl.DateTimeFormat('en-US', {
      hour: 'numeric',
      minute: '2-digit',
      timeZone: 'UTC',
    }).format(date),
  }
}

export function mapApiIncidentToDisplay(incident) {
  const { date, time } = formatIncidentDateParts(incident.created_at)
  const severityLabel = incident.severity
    ? incident.severity.charAt(0) + incident.severity.slice(1).toLowerCase()
    : 'Unknown'
  const status = STATUS_DISPLAY[incident.status] ?? {
    label: incident.status ?? 'Unknown',
    tone: 'review',
  }
  const priority = SEVERITY_PRIORITY[incident.severity] ?? {
    label: 'Standard',
    tone: 'standard',
  }

  return {
    id: incident.source_incident_id ?? incident.incident_id.slice(0, 8),
    incidentId: incident.incident_id,
    date,
    time,
    event: EVENT_TYPE_LABELS[incident.event_type]
      ?? incident.event_type.replaceAll('_', ' ').toLowerCase(),
    location: incident.zone_id ?? 'Unassigned',
    severity: severityLabel,
    severityTone: (incident.severity ?? 'low').toLowerCase(),
    priority: priority.label,
    priorityTone: priority.tone,
    status: status.label,
    statusTone: status.tone,
    explanation: incident.explanation,
    confidence: incident.confidence,
    severityRaw: incident.severity,
  }
}
