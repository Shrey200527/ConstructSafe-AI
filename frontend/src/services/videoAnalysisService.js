/**
 * Frontend boundary for recorded-video validation and future API integration.
 * Do not add request paths or payloads here until the backend team publishes
 * the approved video-ingestion contract.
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
  // Configure only when the backend team confirms an approved upload limit.
  maxFileSizeBytes: parseOptionalPositiveInteger(
    import.meta.env.VITE_VIDEO_MAX_FILE_SIZE_BYTES,
  ),
})

export const VIDEO_ANALYSIS_INTEGRATION = Object.freeze({
  uploadAvailable: false,
  unavailableMessage:
    'Video upload and analysis are unavailable until the approved backend API contract is integrated.',
})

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

/**
 * Deliberately fails closed. Keep future upload/processing calls behind this
 * module once an approved contract and validated-response model are available.
 */
export async function uploadRecordedVideo() {
  throw new Error(VIDEO_ANALYSIS_INTEGRATION.unavailableMessage)
}