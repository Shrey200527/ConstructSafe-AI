import { useRef, useState } from 'react'
import Icon from '../layout/Icon.jsx'
import {
  formatFileSize,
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

function VideoUploadPanel({ onUploadAccepted }) {
  const inputRef = useRef(null)
  const [selectedFile, setSelectedFile] = useState(null)
  const [validationError, setValidationError] = useState('')
  const [isDragging, setIsDragging] = useState(false)
  const [uploadState, setUploadState] = useState('idle') // idle | uploading | done | error
  const [uploadError, setUploadError] = useState('')
  const [uploadResult, setUploadResult] = useState(null)

  async function handleUpload() {
    if (!selectedFile || uploadState === 'uploading') {
      return
    }

    setUploadState('uploading')
    setUploadError('')
    setUploadResult(null)
    try {
      const result = await uploadRecordedVideo(selectedFile)
      setUploadResult(result)
      setUploadState('done')
      onUploadAccepted?.(result)
    } catch (error) {
      setUploadError(error.message ?? 'Upload failed.')
      setUploadState('error')
    }
  }

  function selectFile(file) {
    if (!file) {
      return
    }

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
      setSelectedFile(null)
      setValidationError('Select one recorded video at a time in this preview.')
      return
    }

    selectFile(files[0])
  }

  function clearSelection() {
    setSelectedFile(null)
    setValidationError('')
    setUploadState('idle')
    setUploadError('')
    setUploadResult(null)
    if (inputRef.current) {
      inputRef.current.value = ''
    }
  }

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
          Video files only · {VIDEO_FILE_POLICY.maxFileSizeBytes
            ? `Selection limit ${formatFileSize(VIDEO_FILE_POLICY.maxFileSizeBytes)}`
            : 'No frontend size limit configured'}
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
            <span>{formatFileSize(selectedFile.size)} · {selectedFile.type}</span>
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
              <dd>{selectedFile.type}</dd>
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
              ? `Accepted — job ${uploadResult.job_id} is ${uploadResult.status}.`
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
              video {uploadResult.video_id.slice(0, 8)}… · job {uploadResult.job_id.slice(0, 8)}… · {uploadResult.status}
            </span>
          </div>
        </div>
      )}
    </section>
  )
}

export default VideoUploadPanel