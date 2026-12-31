import { useEffect, useRef, useState } from 'react'
import Icon from '../layout/Icon.jsx'
import {
  formatFileSize,
  MAX_SITE_NAME_LENGTH,
  uploadRecordedVideo,
  VIDEO_FILE_POLICY,
  VIDEO_ANALYSIS_INTEGRATION,
  validateRecordedVideo,
} from '../../services/videoAnalysisService.js'

function formatModifiedDate(timestamp) {
  if (!timestamp) {
    return 'Not provided by browser'
  }

  return new Intl.DateTimeFormat('en', {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(timestamp))
}

function VideoUploadPanel({ onUploadStart, onUploadAccepted, activeJobStatus = null }) {
  const inputRef = useRef(null)
  const uploadSessionRef = useRef(0)
  const [selectedFile, setSelectedFile] = useState(null)
  const [siteName, setSiteName] = useState('')
  const [siteNameError, setSiteNameError] = useState('')
  const [validationError, setValidationError] = useState('')
  const [isDragging, setIsDragging] = useState(false)
  const [uploadState, setUploadState] = useState('idle') // idle | uploading | done | error
  const [uploadError, setUploadError] = useState('')
  const [uploadResult, setUploadResult] = useState(null)

  useEffect(() => {
    return () => {
      uploadSessionRef.current += 1
    }
  }, [])

  function resetUploadFeedback() {
    uploadSessionRef.current += 1
    setUploadState('idle')
    setUploadError('')
    setUploadResult(null)
  }

  async function handleUpload() {
    if (!selectedFile || uploadState === 'uploading') {
      return
    }

    const trimmedSiteName = siteName.trim()
    if (trimmedSiteName.length > MAX_SITE_NAME_LENGTH) {
      setSiteNameError(`Construction site name must not exceed ${MAX_SITE_NAME_LENGTH} characters.`)
      return
    }

    const requestId = uploadSessionRef.current + 1
    uploadSessionRef.current = requestId

    setSiteNameError('')
    setUploadState('uploading')
    setUploadError('')
    setUploadResult(null)
    onUploadStart?.()
    try {
      const result = await uploadRecordedVideo(selectedFile, {
        siteName: trimmedSiteName || undefined,
      })
      if (uploadSessionRef.current !== requestId) {
        return
      }
      setUploadResult(result)
      setUploadState('done')
      setSiteName('')
      setSiteNameError('')
      onUploadAccepted?.(result)
    } catch (error) {
      if (uploadSessionRef.current !== requestId) {
        return
      }
      setUploadError(error.message ?? 'Upload failed.')
      setUploadState('error')
    }
  }

  function selectFile(file) {
    if (!file) {
      return
    }

    resetUploadFeedback()
    const result = validateRecordedVideo(file)
    setValidationError(result.error ?? '')
    setSelectedFile(result.valid ? file : null)
  }

  function handleInputChange(event) {
    selectFile(event.target.files?.[0])
    event.target.value = ''
  }

  function handleDragOver(event) {
    event.preventDefault()
    setIsDragging(true)
  }

  function handleDragLeave(event) {
    if (!event.currentTarget.contains(event.relatedTarget)) {
      setIsDragging(false)
    }
  }

  function handleDrop(event) {
    event.preventDefault()
    setIsDragging(false)

    const files = Array.from(event.dataTransfer.files ?? [])
    if (files.length > 1) {
      resetUploadFeedback()
      setSelectedFile(null)
      setValidationError('Select one recorded video at a time.')
      return
    }

    selectFile(files[0])
  }

  function clearSelection() {
    resetUploadFeedback()
    setSelectedFile(null)
    setValidationError('')
    setSiteName('')
    setSiteNameError('')
    if (inputRef.current) {
      inputRef.current.value = ''
    }
  }

  const effectiveJobStatus = uploadResult ? (activeJobStatus ?? uploadResult.status) : null

  return (
    <section className="video-upload-panel" aria-labelledby="video-upload-title">
      <div className="video-panel-heading">
        <div>
          <span className="section-kicker">RECORDED VIDEO</span>
          <h2 id="video-upload-title">Select site footage</h2>
          <p>Choose a video saved on this device to review its file details.</p>
        </div>
        <span className="video-step-badge">STEP 01</span>
      </div>

      <input
        ref={inputRef}
        accept={VIDEO_FILE_POLICY.accept}
        aria-describedby="video-file-guidance"
        aria-label="Choose a recorded video file"
        className="video-file-input"
        id="recorded-video-file"
        onChange={handleInputChange}
        type="file"
      />
      <div
        className={`video-dropzone${isDragging ? ' is-dragging' : ''}`}
        onDragLeave={handleDragLeave}
        onDragOver={handleDragOver}
        onDrop={handleDrop}
      >
        <span className="video-dropzone-icon"><Icon name="video" size={24} /></span>
        <p className="video-dropzone-title">Drag and drop a recorded video</p>
        <p className="video-dropzone-copy">or choose a file from your device</p>
        <label className="button video-browse-button" htmlFor="recorded-video-file">
          Browse files
        </label>
        <p className="video-file-guidance" id="video-file-guidance">
          Accepted formats: {VIDEO_FILE_POLICY.acceptedFormatsLabel} · Max {formatFileSize(VIDEO_FILE_POLICY.maxFileSizeBytes)}
        </p>
      </div>

      {validationError && (
        <p className="video-validation-error" id="video-validation-error" role="alert">
          <Icon name="warning" size={16} />
          <span>{validationError}</span>
        </p>
      )}

      {selectedFile && (
        <div className="selected-video" aria-live="polite">
          <div className="selected-video-icon"><Icon name="video" size={19} /></div>
          <div className="selected-video-copy">
            <span className="selected-video-label">Selected file</span>
            <strong title={selectedFile.name}>{selectedFile.name}</strong>
            <span>{formatFileSize(selectedFile.size)} · {selectedFile.type || 'Type verified on upload'}</span>
          </div>
          <button
            aria-label={`Remove ${selectedFile.name} from selection`}
            className="remove-video-button"
            onClick={clearSelection}
            type="button"
          >
            Remove
          </button>
          <dl className="selected-video-metadata">
            <div>
              <dt>File type</dt>
              <dd>{selectedFile.type || 'Not provided by browser'}</dd>
            </div>
            <div>
              <dt>File size</dt>
              <dd>{formatFileSize(selectedFile.size)}</dd>
            </div>
            <div>
              <dt>Last modified</dt>
              <dd>{formatModifiedDate(selectedFile.lastModified)}</dd>
            </div>
          </dl>
        </div>
      )}

      <div className="video-site-field">
        <label htmlFor="construction-site-name">
          Construction Site Name <span className="video-site-optional">(optional)</span>
        </label>
        <input
          aria-describedby={siteNameError ? 'construction-site-name-error' : 'construction-site-name-hint'}
          aria-invalid={siteNameError ? true : undefined}
          className="video-site-input"
          disabled={uploadState === 'uploading'}
          id="construction-site-name"
          maxLength={MAX_SITE_NAME_LENGTH}
          onChange={(event) => {
            setSiteName(event.target.value)
            if (siteNameError) {
              setSiteNameError('')
            }
          }}
          placeholder="e.g. Pune Construction Site"
          type="text"
          value={siteName}
        />
        <p className="video-site-hint" id="construction-site-name-hint">
          Optional label stored with this video (max {MAX_SITE_NAME_LENGTH} characters).
        </p>
        {siteNameError && (
          <p className="video-validation-error" id="construction-site-name-error" role="alert">
            <Icon name="warning" size={16} />
            <span>{siteNameError}</span>
          </p>
        )}
      </div>

      <div className="video-upload-actions">
        <button
          aria-describedby="video-integration-note"
          className="button video-upload-button"
          disabled={!selectedFile || uploadState === 'uploading' || !VIDEO_ANALYSIS_INTEGRATION.uploadAvailable}
          onClick={handleUpload}
          type="button"
        >
          {uploadState === 'uploading' ? 'Uploading…' : 'Upload video'}
        </button>
        <p id="video-integration-note">
          {uploadState === 'uploading'
            ? 'Sending the file to the backend for processing.'
            : uploadResult
              ? `Accepted — job ${uploadResult.job_id} is ${effectiveJobStatus}.`
              : VIDEO_ANALYSIS_INTEGRATION.unavailableMessage}
        </p>
      </div>

      {uploadError && (
        <p className="video-validation-error" role="alert">
          <Icon name="warning" size={16} />
          <span>{uploadError}</span>
        </p>
      )}

      {uploadResult && (
        <div className="selected-video" aria-live="polite">
          <div className="selected-video-icon"><Icon name="shield" size={19} /></div>
          <div className="selected-video-copy">
            <span className="selected-video-label">Upload accepted</span>
            <strong>{uploadResult.source_filename}</strong>
            <span>
              video {uploadResult.video_id.slice(0, 8)}… · job {uploadResult.job_id.slice(0, 8)}… · {effectiveJobStatus}
            </span>
          </div>
        </div>
      )}
    </section>
  )
}

export default VideoUploadPanel