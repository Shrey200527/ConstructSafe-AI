
import { useEffect, useRef, useState } from 'react'
import Icon from '../components/layout/Icon.jsx'
import VideoUploadPanel from '../components/video-analysis/VideoUploadPanel.jsx'
import { demoProcessedVideos } from '../services/dashboardData.js'
import {
  getJobStatus,
  getVideoDetails,
  listIncidents,
  listVideos,
  mapApiIncidentToDisplay,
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

function JobStatusCard({
  upload,
  job,
  videoDetails,
  pollError,
  pollStopped,
  isRetryingPoll,
  onRetryPoll,
}) {
  if (!upload) {
    return null
  }

  const isTerminal = Boolean(job && TERMINAL_STATUSES.has(job.status))

  return (
    <section className="video-workflow-card" aria-labelledby="job-status-title">
      <div className="video-workflow-card-heading">
        <span className="workflow-card-icon">
          <Icon name="clock" size={20} />
        </span>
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
          Job {upload.job_id} accepted with status {upload.status}. Waiting for the
          first status update…
        </p>
      )}

      {job?.error && (
        <p className="video-validation-error" role="alert">
          <Icon name="warning" size={16} />
          <span>{job.error.message ?? 'Processing failed.'}</span>
        </p>
      )}

      {pollError && (
        <div className="incident-detail-error video-poll-error" role="alert">
          <div className="incident-detail-error-message">
            <Icon name="warning" size={16} />
            <span>{pollError}</span>
          </div>
          {pollStopped && !isTerminal && onRetryPoll && (
            <button
              className="incident-detail-retry"
              disabled={isRetryingPoll}
              onClick={onRetryPoll}
              type="button"
            >
              {isRetryingPoll ? 'Checking…' : 'Retry status check'}
            </button>
          )}
        </div>
      )}

      {videoDetails?.summary && (
        <div className="video-contract-reminder">
          <strong>Persisted results</strong>
          <span>
            {videoDetails.summary.confirmed_incident_count === 0
              ? 'No confirmed incidents.'
              : `Confirmed incidents: ${videoDetails.summary.confirmed_incident_count}.`}{' '}
            {videoDetails.summary.safety_score
              ? `Safety score ${videoDetails.summary.safety_score.score ?? 'withheld'} (${videoDetails.summary.safety_score.status})`
              : 'Safety score withheld (insufficient coverage)'}
            {videoDetails.summary.risk_status
              ? ` · Risk: ${videoDetails.summary.risk_status}`
              : ' · Risk: unavailable / insufficient data'}
          </span>
        </div>
      )}

      {isTerminal && job.status === 'COMPLETED' && (
        <div className="video-contract-reminder" role="status">
          <strong>Analysis metadata &amp; limitations</strong>
          <span>
            {videoDetails?.source_filename
              ? `Video: ${videoDetails.source_filename}${videoDetails.site_name ? ` · Site: ${videoDetails.site_name}` : ''}${videoDetails.frame_width && videoDetails.frame_height ? ` · ${videoDetails.frame_width}×${videoDetails.frame_height}` : ''}${videoDetails.fps ? ` · ${videoDetails.fps} FPS` : ''}${videoDetails.duration_sec ? ` · ${videoDetails.duration_sec}s` : ''}`
              : 'Video metadata unavailable.'}
            {' · '}Coverage: {job.coverage_verified
              ? 'Verified'
              : 'Insufficient coverage (scores withheld)'}.
            {' · '}Annotated playback &amp; frame evidence links are not served by
            the API.
            {' · '}Behaviour analysis and PPE compliance percentages are not
            computed from this endpoint.
          </span>
        </div>
      )}
    </section>
  )
}

function VideoResultsCard({
  upload,
  videoDetails,
  videoDetailsError,
  incidents,
  incidentsError,
  incidentsLoading,
  job,
}) {
  if (!job || job.status !== 'COMPLETED') {
    return null
  }

  const summary = videoDetails?.summary
  const metadata = job.analysis_metadata
  const resolvedFilename = videoDetails?.source_filename ?? upload?.source_filename ?? '—'
  const confirmedIncidentCount = Number.isFinite(summary?.confirmed_incident_count)
    ? summary.confirmed_incident_count
    : Array.isArray(incidents)
      ? incidents.length
      : incidentsLoading
        ? 'Loading…'
        : 'Unavailable'

  return (
    <section className="video-workflow-card" aria-labelledby="video-results-title">
      <div className="video-workflow-card-heading">
        <span className="workflow-card-icon">
          <Icon name="shield" size={20} />
        </span>
        <div>
          <span className="section-kicker">VIDEO RESULTS</span>
          <h2 id="video-results-title">Analysis results</h2>
        </div>
      </div>

      {videoDetailsError && (
        <p className="video-validation-error" role="alert">
          <Icon name="warning" size={16} />
          <span>{videoDetailsError}</span>
        </p>
      )}

      <dl className="selected-video-metadata">
        <div>
          <dt>Confirmed incidents</dt>
          <dd>{confirmedIncidentCount}</dd>
        </div>
        <div>
          <dt>Safety score</dt>
          <dd>{summary?.safety_score?.score ?? 'Withheld / unavailable'}</dd>
        </div>
        <div>
          <dt>Score status</dt>
          <dd>{summary?.safety_score?.status ?? (job.coverage_verified ? 'Unavailable' : 'INSUFFICIENT_COVERAGE')}</dd>
        </div>
        <div>
          <dt>Risk status</dt>
          <dd>{summary?.risk_status ?? 'Unavailable'}</dd>
        </div>
      </dl>

      {summary?.safety_score?.score_version && (
        <p className="video-workflow-description">
          Safety score version: {summary.safety_score.score_version}
        </p>
      )}

      <div className="video-contract-reminder">
        <strong>Confirmed incidents</strong>

        {incidentsError ? (
          <span role="alert">{incidentsError}</span>
        ) : incidentsLoading || incidents === null ? (
          <span role="status">Loading incident records…</span>
        ) : incidents.length === 0 ? (
          <span>No confirmed incident records were returned for this video.</span>
        ) : (
          <div className="video-results-incident-list">
            {incidents.map((incident) => (
              <article
                className="video-results-incident"
                key={incident.incidentId}
              >
                <div className="video-workflow-card-heading">
                  <strong>{incident.event}</strong>
                  <span>{incident.severity}</span>
                </div>

                <dl className="selected-video-metadata">
                  <div>
                    <dt>Location / zone</dt>
                    <dd>{incident.location}</dd>
                  </div>
                  <div>
                    <dt>Confidence</dt>
                    <dd>
                      {typeof incident.confidence === 'number'
                        ? `${(incident.confidence * 100).toFixed(1)}%`
                        : 'Unavailable'}
                    </dd>
                  </div>
                  <div>
                    <dt>Lifecycle status</dt>
                    <dd>{incident.status}</dd>
                  </div>
                </dl>

                <p className="video-workflow-description">
                  {incident.explanation}
                </p>
              </article>
            ))}
          </div>
        )}
      </div>

      <div className="video-contract-reminder">
        <strong>AI analysis diagnostics</strong>

        {metadata ? (
          <>
            <dl className="selected-video-metadata">
              <div>
                <dt>Video</dt>
                <dd>{resolvedFilename}</dd>
              </div>
              <div>
                <dt>Job ID</dt>
                <dd><code>{job.job_id}</code></dd>
              </div>
              <div>
                <dt>Frames processed</dt>
                <dd>{job.frames_processed}</dd>
              </div>
              <div>
                <dt>Tracking</dt>
                <dd>
                  {metadata.tracking_available === true
                    ? 'Available'
                    : metadata.tracking_available === false
                      ? 'Unavailable'
                      : 'Not reported'}
                </dd>
              </div>
              <div>
                <dt>Behavior analysis</dt>
                <dd>{metadata.behavior_analysis_status ?? metadata.behaviour_status ?? 'Not reported'}</dd>
              </div>
              <div>
                <dt>Coverage verified</dt>
                <dd>{job.coverage_verified ? 'Yes' : 'No (INSUFFICIENT_COVERAGE)'}</dd>
              </div>
            </dl>

            {metadata.coverage_details?.dimensions && (
              <div>
                <p>
                  <strong>Independent coverage dimensions</strong>
                </p>
                <dl className="selected-video-metadata">
                  <div>
                    <dt>PPE coverage</dt>
                    <dd>{metadata.coverage_details.dimensions.ppe?.status ?? 'INSUFFICIENT_COVERAGE'}</dd>
                  </div>
                  <div>
                    <dt>Zone coverage</dt>
                    <dd>{metadata.coverage_details.dimensions.zone?.status ?? 'INSUFFICIENT_COVERAGE'}</dd>
                  </div>
                  <div>
                    <dt>Behaviour coverage</dt>
                    <dd>{metadata.coverage_details.dimensions.behavior?.status ?? 'NOT_AVAILABLE'}</dd>
                  </div>
                </dl>
              </div>
            )}

            {metadata.ppe_observation_summary && (
              <div>
                <p>
                  <strong>PPE observation summary</strong>{' '}
                  <span className="date-range-caption">
                    (frame-level observations, not counts of unique workers)
                  </span>
                </p>
                <dl className="selected-video-metadata">
                  <div>
                    <dt>People observed</dt>
                    <dd>{metadata.ppe_observation_summary.people_observed ?? '—'}</dd>
                  </div>
                  <div>
                    <dt>Helmet present</dt>
                    <dd>{metadata.ppe_observation_summary.helmet_present ?? '—'}</dd>
                  </div>
                  <div>
                    <dt>Helmet unknown</dt>
                    <dd>{metadata.ppe_observation_summary.helmet_unknown ?? '—'}</dd>
                  </div>
                  <div>
                    <dt>Vest present</dt>
                    <dd>{metadata.ppe_observation_summary.vest_present ?? '—'}</dd>
                  </div>
                  <div>
                    <dt>Vest unknown</dt>
                    <dd>{metadata.ppe_observation_summary.vest_unknown ?? '—'}</dd>
                  </div>
                </dl>
              </div>
            )}

            {Array.isArray(metadata.limitations) &&
              metadata.limitations.length > 0 && (
                <div>
                  <p>
                    <strong>Analysis limitations</strong>
                  </p>
                  <ul>
                    {metadata.limitations.map((limitation, index) => (
                      <li key={`${index}-${limitation}`}>{limitation}</li>
                    ))}
                  </ul>
                </div>
              )}
          </>
        ) : (
          <span>Analysis diagnostics were not returned by the job API.</span>
        )}
      </div>
    </section>
  )
}

function VideoAnalysisPage({
  backendReachable = null,
  healthChecking = false,
  onRetryConnection,
  onJobCompleted,
  userRole = 'SAFETY_OFFICER',
  demoMode = false,
}) {
  const canUpload = userRole === 'ADMIN' || userRole === 'SAFETY_OFFICER'

  const [upload, setUpload] = useState(null)
  const [job, setJob] = useState(null)
  const [videoDetails, setVideoDetails] = useState(null)
  const [videoDetailsError, setVideoDetailsError] = useState('')
  const [incidents, setIncidents] = useState(null)
  const [incidentsError, setIncidentsError] = useState('')
  const [pollError, setPollError] = useState('')
  const [pollStopped, setPollStopped] = useState(false)
  const [isRetryingPoll, setIsRetryingPoll] = useState(false)
  const [pollAttempt, setPollAttempt] = useState(0)
  const [historyState, setHistoryState] = useState({ status: 'loading', items: [], total: 0 })

  const pollFailures = useRef(0)
  const activeSessionRef = useRef(0)
  const onJobCompletedRef = useRef(onJobCompleted)

  useEffect(() => {
    onJobCompletedRef.current = onJobCompleted
  }, [onJobCompleted])

  useEffect(() => {
    let cancelled = false
    listVideos({ limit: 20, offset: 0 })
      .then((res) => {
        if (cancelled) {
          return
        }
        const items = Array.isArray(res?.items) ? res.items : []
        setHistoryState({
          status: 'ready',
          items,
          total: typeof res?.total === 'number' ? res.total : items.length,
        })
      })
      .catch(() => {
        if (!cancelled) {
          setHistoryState({ status: 'error', items: [], total: 0 })
        }
      })
    return () => {
      cancelled = true
    }
  }, [job?.status])

  function handleUploadStart() {
    activeSessionRef.current += 1
    pollFailures.current = 0

    setUpload(null)
    setJob(null)
    setVideoDetails(null)
    setVideoDetailsError('')
    setIncidents(null)
    setIncidentsError('')
    setPollError('')
    setPollStopped(false)
    setIsRetryingPoll(false)
  }

  function handleUploadAccepted(result) {
    activeSessionRef.current += 1
    pollFailures.current = 0

    setUpload(result)
    setJob(null)
    setVideoDetails(null)
    setVideoDetailsError('')
    setIncidents(null)
    setIncidentsError('')
    setPollError('')
    setPollStopped(false)
    setIsRetryingPoll(false)
  }

  function handleRetryPoll() {
    if (
      !upload?.job_id ||
      (job && TERMINAL_STATUSES.has(job.status)) ||
      isRetryingPoll
    ) {
      return
    }

    pollFailures.current = 0
    setPollError('')
    setPollStopped(false)
    setIsRetryingPoll(true)
    setPollAttempt((attempt) => attempt + 1)
  }

  useEffect(() => {
    if (!upload?.job_id || (job && TERMINAL_STATUSES.has(job.status))) {
      return undefined
    }

    const controller = new AbortController()
    const sessionId = activeSessionRef.current

    let timer = null
    let failures = 0

    async function poll() {
      try {
        const status = await getJobStatus(upload.job_id)

        if (
          controller.signal.aborted ||
          activeSessionRef.current !== sessionId
        ) {
          return
        }

        failures = 0
        pollFailures.current = 0

        setJob(status)
        setPollError('')
        setPollStopped(false)
        setIsRetryingPoll(false)

        if (TERMINAL_STATUSES.has(status.status)) {
          return
        }
      } catch (error) {
        if (
          controller.signal.aborted ||
          activeSessionRef.current !== sessionId
        ) {
          return
        }

        setIsRetryingPoll(false)
        failures += 1
        pollFailures.current = failures

        if (error?.status === 404) {
          setPollError('Processing job was not found on the backend.')
          setPollStopped(true)
          return
        }

        if (failures >= MAX_POLL_FAILURES) {
          setPollError(
            'Lost contact with the backend while polling job status.',
          )
          setPollStopped(true)
          return
        }
      }

      if (
        !controller.signal.aborted &&
        activeSessionRef.current === sessionId
      ) {
        timer = setTimeout(poll, POLL_INTERVAL_MS)
      }
    }

    poll()

    return () => {
      controller.abort()

      if (timer) {
        clearTimeout(timer)
      }
    }
  }, [upload, job?.status, pollAttempt]) // eslint-disable-line react-hooks/exhaustive-deps

  // Dedicated post-completion fetch so transitioning job.status to COMPLETED
  // triggers video/incident loading instead of aborting it in the poll cleanup.
  useEffect(() => {
    if (job?.status !== 'COMPLETED' || !upload?.video_id) {
      return undefined
    }

    onJobCompletedRef.current?.()

    let cancelled = false
    const sessionId = activeSessionRef.current
    const videoId = upload.video_id

    Promise.allSettled([
      getVideoDetails(videoId),
      listIncidents({
        videoId,
        limit: 100,
      }),
    ]).then(([detailsResult, incidentsResult]) => {
      if (cancelled || activeSessionRef.current !== sessionId) {
        return
      }

      if (detailsResult.status === 'fulfilled') {
        setVideoDetails(detailsResult.value)
        setVideoDetailsError('')
      } else {
        setVideoDetailsError('Unable to load persisted video details.')
      }

      if (incidentsResult.status === 'fulfilled') {
        const incidentItems = Array.isArray(incidentsResult.value?.items)
          ? incidentsResult.value.items
          : []
        setIncidents(incidentItems.map(mapApiIncidentToDisplay))
        setIncidentsError('')
      } else {
        setIncidents([])
        setIncidentsError(
          incidentsResult.reason?.message
            ? `Unable to load incident records for this video: ${incidentsResult.reason.message}`
            : 'Unable to load incident records for this video.',
        )
      }
    })

    return () => {
      cancelled = true
    }
  }, [job?.status, upload?.video_id])

  const connectionLabel =
    healthChecking || backendReachable === null
      ? 'Checking backend…'
      : backendReachable
        ? 'API connected'
        : 'Backend unavailable'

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
        <div className="video-integration-notice" role="alert">
          <span className="video-notice-icon">
            <Icon name="warning" size={19} />
          </span>
          <div className="video-integration-notice-body">
            <div>
              <strong>Backend unreachable</strong>
              <p>
                The backend API could not be reached. Ensure the ConstructSafe AI
                server is running, then try reconnecting.
              </p>
            </div>

            {onRetryConnection && (
              <button
                className="video-retry-button"
                disabled={healthChecking}
                onClick={onRetryConnection}
                type="button"
              >
                {healthChecking ? 'Checking…' : 'Retry connection'}
              </button>
            )}
          </div>
        </div>
      )}

      <div className="video-analysis-grid">
        {canUpload ? (
          <VideoUploadPanel
            activeJobStatus={
              job && upload && job.job_id === upload.job_id ? job.status : null
            }
            onUploadAccepted={handleUploadAccepted}
            onUploadStart={handleUploadStart}
          />
        ) : (
          <section
            className="video-workflow-card"
            aria-label="Read-only video access"
          >
            <div className="readonly-notice" role="note">
              <Icon name="shield" size={18} />
              <div>
                <strong>Read-only access</strong>
                <span>
                  Your account role ({userRole.replaceAll('_', ' ')}) can review
                  processing status and results, but cannot upload new videos.
                </span>
              </div>
            </div>
          </section>
        )}

        <div className="video-workflow-stack">
          <JobStatusCard
            isRetryingPoll={isRetryingPoll}
            job={job}
            onRetryPoll={handleRetryPoll}
            pollError={pollError}
            pollStopped={pollStopped}
            upload={upload}
            videoDetails={videoDetails}
          />

          <VideoResultsCard
            incidents={incidents}
            incidentsError={incidentsError}
            incidentsLoading={Boolean(upload?.video_id && incidents === null && !incidentsError)}
            job={job}
            upload={upload}
            videoDetails={videoDetails}
            videoDetailsError={videoDetailsError}
          />

          {!upload && (historyState.items.length > 0 || demoMode) && (
            <section className="video-workflow-card" aria-labelledby="recent-video-history-title">
              <div className="video-workflow-card-heading">
                <span className="workflow-card-icon">
                  <Icon name="video" size={20} />
                </span>
                <div>
                  <span className="section-kicker">
                    {historyState.items.length > 0 ? 'RECENT ACTIVITY' : 'DEMO / SAMPLE DATA'}
                  </span>
                  <h2 id="recent-video-history-title">Processing history</h2>
                </div>
                {historyState.items.length === 0 && (
                  <span className="demo-chip demo-chip-loading">DEMO DATA</span>
                )}
              </div>

              {historyState.items.length > 0 ? (
                <>
                  <p className="video-workflow-description">
                    Persisted videos and latest processing jobs ({historyState.total} total).
                  </p>
                  <div className="video-results-incident-list">
                    {historyState.items.map((item) => (
                      <article className="video-results-incident" key={item.video_id}>
                        <div className="video-workflow-card-heading">
                          <strong>{item.source_filename}</strong>
                          <span>{item.latest_job?.status ?? 'PENDING'}</span>
                        </div>
                        <dl className="selected-video-metadata">
                          <div>
                            <dt>Job ID</dt>
                            <dd><code>{item.latest_job?.job_id ?? '—'}</code></dd>
                          </div>
                          <div>
                            <dt>Site</dt>
                            <dd>{item.site_name ?? '—'}</dd>
                          </div>
                          <div>
                            <dt>Progress</dt>
                            <dd>
                              {item.latest_job?.progress_pct !== null && item.latest_job?.progress_pct !== undefined
                                ? `${item.latest_job.progress_pct}%`
                                : '—'}
                            </dd>
                          </div>
                          <div>
                            <dt>Incidents</dt>
                            <dd>{item.confirmed_incident_count ?? 0}</dd>
                          </div>
                          <div>
                            <dt>Safety score</dt>
                            <dd>{item.safety_score?.score ?? (item.safety_score?.status ?? 'Withheld')}</dd>
                          </div>
                          <div>
                            <dt>Coverage</dt>
                            <dd>{item.latest_job?.coverage_verified ? 'Verified' : 'Insufficient'}</dd>
                          </div>
                        </dl>
                      </article>
                    ))}
                  </div>
                </>
              ) : (
                <>
                  <p className="video-workflow-description">
                    Illustrative sample records (not AI-verified). Uploading a real
                    video runs the live backend pipeline and switches this section
                    to persisted processing results.
                  </p>

                  <div className="video-results-incident-list">
                    {demoProcessedVideos.map((sample) => (
                      <article className="video-results-incident" key={sample.job_id}>
                        <div className="video-workflow-card-heading">
                          <strong>{sample.source_filename}</strong>
                          <span>DEMO · {sample.status}</span>
                        </div>
                        <dl className="selected-video-metadata">
                          <div>
                            <dt>Job ID (sample)</dt>
                            <dd><code>{sample.job_id}</code></dd>
                          </div>
                          <div>
                            <dt>Frames (sample)</dt>
                            <dd>{sample.frames_processed}</dd>
                          </div>
                          <div>
                            <dt>People obs.</dt>
                            <dd>{sample.ppe_observation_summary.people_observed}</dd>
                          </div>
                          <div>
                            <dt>Helmet present</dt>
                            <dd>{sample.ppe_observation_summary.helmet_present}</dd>
                          </div>
                          <div>
                            <dt>Vest present</dt>
                            <dd>{sample.ppe_observation_summary.vest_present}</dd>
                          </div>
                          <div>
                            <dt>Incidents (sample)</dt>
                            <dd>{sample.confirmed_incident_count}</dd>
                          </div>
                          <div>
                            <dt>Safety score (illustrative)</dt>
                            <dd>{sample.safety_score}</dd>
                          </div>
                        </dl>
                      </article>
                    ))}
                  </div>
                  <p className="table-footnote">
                    DEMO / SAMPLE DATA — PPE counts are frame-level illustrative observations,
                    not AI-verified or unique worker counts. Sample job IDs are read-only and
                    never call backend endpoints.
                  </p>
                </>
              )}
            </section>
          )}

          <aside
            className="video-workflow-card"
            aria-labelledby="video-workflow-title"
          >
            <div className="video-workflow-card-heading">
              <span className="workflow-card-icon">
                <Icon name="shield" size={20} />
              </span>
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
              <strong>Processing note</strong>
              <span>
                Uploaded footage is stored and queued on the backend. Results
                appear here once the processing job reaches a completed state.
              </span>
            </div>
          </aside>
        </div>
      </div>
    </div>
  )
}

export default VideoAnalysisPage
