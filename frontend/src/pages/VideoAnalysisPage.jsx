import { useEffect, useRef, useState } from 'react'
import Icon from '../components/layout/Icon.jsx'
import VideoUploadPanel from '../components/video-analysis/VideoUploadPanel.jsx'
import {
  checkBackendHealth,
  getJobStatus,
  getVideoDetails,
} from '../services/videoAnalysisService.js'

const POLL_INTERVAL_MS = 2500
const MAX_POLL_FAILURES = 3
const TERMINAL_STATUSES = new Set(['COMPLETED', 'FAILED', 'CANCELLED'])

const workflowNotes = [
  'Select a locally stored recorded video.',
  'Upload the file to queue a processing job.',
  'Track job progress and review persisted results.',
]

function formatProgress(job) {
  if (job.progress_pct === null || job.progress_pct === undefined) {
    return 'Indeterminate'
  }
  return `${job.progress_pct}%`
}

function JobStatusCard({ upload, job, videoDetails, pollError }) {
  if (!upload) {
    return null
  }

  return (
    <section className="video-workflow-card" aria-labelledby="job-status-title">
      <div className="video-workflow-card-heading">
        <span className="workflow-card-icon"><Icon name="clock" size={20} /></span>
        <div>
          <span className="section-kicker">PROCESSING JOB</span>
          <h2 id="job-status-title">{job?.status ?? upload.status}</h2>
        </div>
      </div>

      {job ? (
        <dl className="selected-video-metadata">
          <div>
            <dt>Status</dt>
            <dd>{job.status}</dd>
          </div>
          <div>
            <dt>Stage</dt>
            <dd>{job.stage ?? '—'}</dd>
          </div>
          <div>
            <dt>Progress</dt>
            <dd>{formatProgress(job)}</dd>
          </div>
          <div>
            <dt>Frames processed</dt>
            <dd>{job.frames_processed}</dd>
          </div>
          <div>
            <dt>Coverage verified</dt>
            <dd>{job.coverage_verified ? 'Yes' : 'No'}</dd>
          </div>
        </dl>
      ) : (
        <p className="video-workflow-description">
          Job {upload.job_id} accepted with status {upload.status}. Waiting for the first status update…
        </p>
      )}

      {job?.error && (
        <p className="video-validation-error" role="alert">
          <Icon name="warning" size={16} />
          <span>{job.error.message ?? 'Processing failed.'}</span>
        </p>
      )}

      {pollError && (
        <p className="video-validation-error" role="alert">
          <Icon name="warning" size={16} />
          <span>{pollError}</span>
        </p>
      )}

      {videoDetails?.summary && (
        <div className="video-contract-reminder">
          <strong>Persisted results</strong>
          <span>
            Confirmed incidents: {videoDetails.summary.confirmed_incident_count} ·{' '}
            {videoDetails.summary.safety_score
              ? `Safety score ${videoDetails.summary.safety_score.score ?? 'withheld'} (${videoDetails.summary.safety_score.status})`
              : 'Safety score withheld (insufficient coverage)'}
            {videoDetails.summary.risk_status ? ` · Risk: ${videoDetails.summary.risk_status}` : ''}
          </span>
        </div>
      )}
    </section>
  )
}

function VideoAnalysisPage() {
  const [backendReachable, setBackendReachable] = useState(null)
  const [upload, setUpload] = useState(null)
  const [job, setJob] = useState(null)
  const [videoDetails, setVideoDetails] = useState(null)
  const [pollError, setPollError] = useState('')
  const pollFailures = useRef(0)

  useEffect(() => {
    let cancelled = false
    checkBackendHealth().then((ok) => {
      if (!cancelled) {
        setBackendReachable(ok)
      }
    })
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (!upload?.job_id || (job && TERMINAL_STATUSES.has(job.status))) {
      return undefined
    }

    const controller = new AbortController()
    let timer = null
    let failures = 0

    async function poll() {
      try {
        const status = await getJobStatus(upload.job_id)
        if (controller.signal.aborted) {
          return
        }
        failures = 0
        pollFailures.current = 0
        setJob(status)
        setPollError('')

        if (TERMINAL_STATUSES.has(status.status)) {
          if (status.status === 'COMPLETED' && upload.video_id) {
            try {
              const details = await getVideoDetails(upload.video_id)
              if (!controller.signal.aborted) {
                setVideoDetails(details)
              }
            } catch {
              // Video details are supplementary; job status already shown.
            }
          }
          return
        }
      } catch (error) {
        if (controller.signal.aborted) {
          return
        }
        failures += 1
        pollFailures.current = failures
        if (error?.status === 404) {
          setPollError('Processing job was not found on the backend.')
          return
        }
        if (failures >= MAX_POLL_FAILURES) {
          setPollError('Lost contact with the backend while polling job status.')
          return
        }
      }
      timer = setTimeout(poll, POLL_INTERVAL_MS)
    }

    poll()
    return () => {
      controller.abort()
      if (timer) {
        clearTimeout(timer)
      }
    }
  }, [upload, job?.status]) // eslint-disable-line react-hooks/exhaustive-deps

  const connectionLabel =
    backendReachable === null
      ? 'Checking backend…'
      : backendReachable
        ? 'Backend connected'
        : 'Backend not connected'

  return (
    <div className="video-analysis-page">
      <div className="video-analysis-heading">
        <div>
          <span className="eyebrow">RECORDED FOOTAGE WORKSPACE</span>
          <h1>Video Analysis</h1>
          <p>Upload recorded site footage and track its processing job.</p>
        </div>
        <span className="video-connection-status">
          <span aria-hidden="true" />
          {connectionLabel}
        </span>
      </div>

      {backendReachable === false && (
        <div className="video-integration-notice" role="note">
          <span className="video-notice-icon"><Icon name="warning" size={19} /></span>
          <div>
            <strong>Backend unreachable</strong>
            <p>
              The API could not be reached at the configured base URL. Start the
              backend and check VITE_API_BASE_URL.
            </p>
          </div>
        </div>
      )}

      <div className="video-analysis-grid">
        <VideoUploadPanel onUploadAccepted={setUpload} />

        <div className="video-workflow-stack">
          <JobStatusCard
            job={job}
            pollError={pollError}
            upload={upload}
            videoDetails={videoDetails}
          />

          <aside className="video-workflow-card" aria-labelledby="video-workflow-title">
            <div className="video-workflow-card-heading">
              <span className="workflow-card-icon"><Icon name="shield" size={20} /></span>
              <div>
                <span className="section-kicker">WORKFLOW STATUS</span>
                <h2 id="video-workflow-title">Recorded video pipeline</h2>
              </div>
            </div>
            <p className="video-workflow-description">
              Uploaded footage is queued for the analysis pipeline. Job progress
              is polled from the backend until a terminal state is reached.
            </p>
            <ol className="video-workflow-list">
              {workflowNotes.map((note, index) => (
                <li key={note}>
                  <span>{String(index + 1).padStart(2, '0')}</span>
                  <p>{note}</p>
                </li>
              ))}
            </ol>
            <div className="video-contract-reminder">
              <strong>Integration boundary</strong>
              <span>
                Upload and job polling calls live in
                <code>videoAnalysisService.js</code> against the Member 3 API contract.
              </span>
            </div>
          </aside>
        </div>
      </div>
    </div>
  )
}

export default VideoAnalysisPage
