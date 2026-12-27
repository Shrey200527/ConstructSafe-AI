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

export const DEFAULT_MAX_VIDEO_FILE_SIZE_BYTES = 104_857_600 // 100 MiB

const ACCEPTED_VIDEO_EXTENSIONS = Object.freeze([
  '.mp4',
  '.avi',
  '.mov',
  '.mkv',
  '.webm',
])

const ACCEPTED_VIDEO_MIME_TYPES = Object.freeze([
  'video/mp4',
  'video/x-msvideo',
  'video/avi',
  'video/quicktime',
  'video/x-matroska',
  'video/webm',
])

const GENERIC_VIDEO_MIME_TYPES = Object.freeze([
  '',
  'application/octet-stream',
])

export const VIDEO_FILE_POLICY = Object.freeze({
  accept: [...ACCEPTED_VIDEO_EXTENSIONS, ...ACCEPTED_VIDEO_MIME_TYPES].join(','),
  acceptedExtensions: ACCEPTED_VIDEO_EXTENSIONS,
  acceptedMimeTypes: ACCEPTED_VIDEO_MIME_TYPES,
  genericMimeTypes: GENERIC_VIDEO_MIME_TYPES,
  acceptedFormatsLabel: 'MP4, AVI, MOV, MKV, WEBM',
  maxFileSizeBytes:
    parseOptionalPositiveInteger(import.meta.env.VITE_VIDEO_MAX_FILE_SIZE_BYTES)
    ?? DEFAULT_MAX_VIDEO_FILE_SIZE_BYTES,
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

// In-memory JWT access token store (never persisted to localStorage/sessionStorage).
let inMemoryAccessToken = null
let unauthorizedHandler = null

export function setAccessToken(token) {
  inMemoryAccessToken = typeof token === 'string' && token.trim() ? token.trim() : null
}

export function getAccessToken() {
  return inMemoryAccessToken
}

export function clearAccessToken() {
  inMemoryAccessToken = null
}

export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = typeof handler === 'function' ? handler : null
}

async function apiFetch(path, options = {}) {
  const { skipUnauthorizedHandler = false, headers: optionHeaders, ...fetchOptions } = options
  const headers = new Headers(optionHeaders ?? {})
  if (inMemoryAccessToken && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${inMemoryAccessToken}`)
  }

  let response
  try {
    response = await fetch(`${API_V1}${path}`, {
      ...fetchOptions,
      headers,
    })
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
    if (response.status === 401 && !skipUnauthorizedHandler) {
      unauthorizedHandler?.()
    }
    throw new ApiError(response.status, code, message, details)
  }

  return response.json()
}

export function loginUser(email, password) {
  return apiFetch('/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
    skipUnauthorizedHandler: true,
  })
}

export function getCurrentUser() {
  return apiFetch('/auth/me')
}

export function logoutUser() {
  return apiFetch('/auth/logout', {
    method: 'POST',
    skipUnauthorizedHandler: true,
  })
}

export const MAX_SITE_NAME_LENGTH = 150

export async function uploadRecordedVideo(file, { siteName } = {}) {
  const formData = new FormData()
  formData.append('file', file)

  const trimmedSiteName = typeof siteName === 'string' ? siteName.trim() : ''
  if (trimmedSiteName) {
    formData.append('site_name', trimmedSiteName)
  }

  // Do not set Content-Type manually — the browser adds the multipart boundary.
  return apiFetch('/videos', { method: 'POST', body: formData })
}

export function listVideos({ limit = 20, offset = 0 } = {}) {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  })
  return apiFetch(`/videos?${params.toString()}`)
}

export function getVideoDetails(videoId) {
  return apiFetch(`/videos/${encodeURIComponent(videoId)}`)
}

export function getJobStatus(jobId) {
  return apiFetch(`/jobs/${encodeURIComponent(jobId)}`)
}

export function listIncidents({
  limit = 20,
  offset = 0,
  severity,
  eventType,
  status,
  videoId,
  jobId,
} = {}) {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  })
  if (severity) {
    params.set('severity', severity)
  }
  const trimmedEventType = typeof eventType === 'string' ? eventType.trim() : ''
  if (trimmedEventType) {
    params.set('event_type', trimmedEventType)
  }
  const trimmedStatus = typeof status === 'string' ? status.trim() : ''
  if (trimmedStatus) {
    params.set('status', trimmedStatus)
  }
  const trimmedVideoId = typeof videoId === 'string' ? videoId.trim() : ''
  if (trimmedVideoId) {
    params.set('video_id', trimmedVideoId)
  }
  const trimmedJobId = typeof jobId === 'string' ? jobId.trim() : ''
  if (trimmedJobId) {
    params.set('job_id', trimmedJobId)
  }
  return apiFetch(`/incidents?${params.toString()}`)
}

export function getIncident(incidentId) {
  return apiFetch(`/incidents/${encodeURIComponent(incidentId)}`)
}

// ---------------------------------------------------------------------------
// Zone Configuration API
// ---------------------------------------------------------------------------

export function listZones({
  search,
  zoneType,
  criticality,
  siteName,
  isActive,
  limit = 20,
  offset = 0,
} = {}) {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  })
  if (typeof search === 'string' && search.trim()) {
    params.set('search', search.trim())
  }
  if (typeof zoneType === 'string' && zoneType.trim()) {
    params.set('zone_type', zoneType.trim())
  }
  if (criticality) {
    params.set('criticality', criticality)
  }
  if (typeof siteName === 'string' && siteName.trim()) {
    params.set('site_name', siteName.trim())
  }
  if (typeof isActive === 'boolean') {
    params.set('is_active', String(isActive))
  }
  return apiFetch(`/zones?${params.toString()}`)
}

export function getZone(zonePk) {
  return apiFetch(`/zones/${encodeURIComponent(zonePk)}`)
}

export function createZone(payload) {
  return apiFetch('/zones', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function updateZone(zonePk, payload) {
  return apiFetch(`/zones/${encodeURIComponent(zonePk)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function deactivateZone(zonePk) {
  return apiFetch(`/zones/${encodeURIComponent(zonePk)}`, {
    method: 'DELETE',
  })
}

// ---------------------------------------------------------------------------
// Safety Analytics API
// ---------------------------------------------------------------------------

function buildAnalyticsParams({ dateFrom, dateTo, siteName, zoneId, videoId, bucket, limit, offset } = {}) {
  const params = new URLSearchParams()
  if (dateFrom) {
    params.set('date_from', dateFrom)
  }
  if (dateTo) {
    params.set('date_to', dateTo)
  }
  if (typeof siteName === 'string' && siteName.trim()) {
    params.set('site_name', siteName.trim())
  }
  if (typeof zoneId === 'string' && zoneId.trim()) {
    params.set('zone_id', zoneId.trim())
  }
  if (typeof videoId === 'string' && videoId.trim()) {
    params.set('video_id', videoId.trim())
  }
  if (bucket) {
    params.set('bucket', bucket)
  }
  if (Number.isInteger(limit)) {
    params.set('limit', String(limit))
  }
  if (Number.isInteger(offset)) {
    params.set('offset', String(offset))
  }
  const qs = params.toString()
  return qs ? `?${qs}` : ''
}

export function getAnalyticsSummary(filters = {}) {
  return apiFetch(`/analytics/summary${buildAnalyticsParams(filters)}`)
}

export function getAnalyticsTrends(filters = {}) {
  return apiFetch(`/analytics/trends${buildAnalyticsParams(filters)}`)
}

export function getAnalyticsEventTypes(filters = {}) {
  return apiFetch(`/analytics/event-types${buildAnalyticsParams(filters)}`)
}

export function getAnalyticsZoneRisk(filters = {}) {
  return apiFetch(`/analytics/zone-risk${buildAnalyticsParams(filters)}`)
}

export function getAnalyticsCoverage(filters = {}) {
  return apiFetch(`/analytics/coverage${buildAnalyticsParams(filters)}`)
}

// ---------------------------------------------------------------------------
// Reports API
// ---------------------------------------------------------------------------

export function generateReport(payload) {
  return apiFetch('/reports', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function listReports({ reportType, outputFormat, status, limit = 20, offset = 0 } = {}) {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  })
  if (reportType) {
    params.set('report_type', reportType)
  }
  if (outputFormat) {
    params.set('output_format', outputFormat)
  }
  if (status) {
    params.set('status', status)
  }
  return apiFetch(`/reports?${params.toString()}`)
}

export function getReport(reportId) {
  return apiFetch(`/reports/${encodeURIComponent(reportId)}`)
}

// ---------------------------------------------------------------------------
// Admin User Management API (ADMIN only)
// ---------------------------------------------------------------------------

export function listUsers({ role, isActive, limit = 20, offset = 0 } = {}) {
  const params = new URLSearchParams({
    limit: String(limit),
    offset: String(offset),
  })
  if (role) {
    params.set('role', role)
  }
  if (typeof isActive === 'boolean') {
    params.set('is_active', String(isActive))
  }
  return apiFetch(`/users?${params.toString()}`)
}

export function getUser(userId) {
  return apiFetch(`/users/${encodeURIComponent(userId)}`)
}

export function createUser(payload) {
  return apiFetch('/users', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function updateUser(userId, payload) {
  return apiFetch(`/users/${encodeURIComponent(userId)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function updateUserStatus(userId, isActive) {
  return apiFetch(`/users/${encodeURIComponent(userId)}/status`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ is_active: Boolean(isActive) }),
  })
}

export async function downloadReportFile(reportId) {
  const headers = new Headers()
  if (inMemoryAccessToken) {
    headers.set('Authorization', `Bearer ${inMemoryAccessToken}`)
  }

  let response
  try {
    response = await fetch(`${API_V1}/reports/${encodeURIComponent(reportId)}/download`, {
      method: 'GET',
      headers,
    })
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'Could not reach the ConstructSafe AI backend.')
  }

  if (!response.ok) {
    let code = 'HTTP_ERROR'
    let message = `Download failed with status ${response.status}.`
    let details = {}
    try {
      const body = await response.json()
      if (body?.error) {
        code = body.error.code ?? code
        message = body.error.message ?? message
        details = body.error.details ?? {}
      }
    } catch {
      // Non-JSON error body
    }
    if (response.status === 401) {
      unauthorizedHandler?.()
    }
    throw new ApiError(response.status, code, message, details)
  }

  const blob = await response.blob()
  const disposition = response.headers.get('Content-Disposition') ?? ''
  const match = disposition.match(/filename="?([^";\n]+)"?/i)
  const filename = match ? match[1] : `constructsafe-report-${reportId}`
  return { blob, filename, contentType: response.headers.get('Content-Type') ?? '' }
}

export function checkBackendHealth() {
  return fetch(`${API_BASE_URL}/health`)
    .then((response) => response.ok)
    .catch(() => false)
}

function getFileExtension(filename) {
  const dotIndex = filename.lastIndexOf('.')
  return dotIndex > 0 ? filename.slice(dotIndex).toLowerCase() : ''
}

export function validateRecordedVideo(file, policy = VIDEO_FILE_POLICY) {
  if (!file || typeof file.name !== 'string') {
    return { valid: false, error: 'Choose a recorded video file to continue.' }
  }

  const extension = getFileExtension(file.name.trim())
  if (!policy.acceptedExtensions.includes(extension)) {
    return {
      valid: false,
      error: `Unsupported video format. Accepted formats: ${policy.acceptedFormatsLabel}.`,
    }
  }

  const normalizedMime = (file.type ?? '').split(';', 1)[0].trim().toLowerCase()
  const isGenericMime = policy.genericMimeTypes.includes(normalizedMime)
  const isAcceptedMime = policy.acceptedMimeTypes.includes(normalizedMime)
  if (!isGenericMime && !isAcceptedMime) {
    return {
      valid: false,
      error: `Unsupported video content type. Accepted formats: ${policy.acceptedFormatsLabel}.`,
    }
  }

  if (Number.isFinite(file.size) && file.size === 0) {
    return {
      valid: false,
      error: 'The selected file is empty. Choose a non-empty recorded video.',
    }
  }

  if (policy.maxFileSizeBytes && file.size > policy.maxFileSizeBytes) {
    return {
      valid: false,
      error: `This file exceeds the maximum upload size of ${formatFileSize(policy.maxFileSizeBytes)}.`,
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

export const INCIDENT_SEVERITY_OPTIONS = Object.freeze([
  'CRITICAL',
  'HIGH',
  'MEDIUM',
  'LOW',
])

export const INCIDENT_EVENT_TYPE_OPTIONS = Object.freeze(
  Object.entries(EVENT_TYPE_LABELS).map(([value, label]) => ({ value, label })),
)

const STATUS_DISPLAY = {
  OPEN: { label: 'Needs review', tone: 'needs-review' },
  UNDER_REVIEW: { label: 'Under review', tone: 'under-review' },
  INVESTIGATING: { label: 'Investigating', tone: 'investigating' },
  ESCALATED: { label: 'Escalated', tone: 'escalated' },
  RESOLVED: { label: 'Resolved', tone: 'resolved' },
  DISMISSED: { label: 'Dismissed', tone: 'resolved' },
}

export const INCIDENT_STATUS_OPTIONS = Object.freeze(
  Object.entries(STATUS_DISPLAY).map(([value, meta]) => ({ value, label: meta.label })),
)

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
