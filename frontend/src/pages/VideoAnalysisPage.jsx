import Icon from '../components/layout/Icon.jsx'
import VideoUploadPanel from '../components/video-analysis/VideoUploadPanel.jsx'

const workflowNotes = [
  'Select a locally stored recorded video.',
  'Review the file metadata and validation feedback.',
  'Upload and analysis will be enabled after API integration.',
]

function VideoAnalysisPage() {
  return (
    <div className="video-analysis-page">
      <div className="video-analysis-heading">
        <div>
          <span className="eyebrow">RECORDED FOOTAGE WORKSPACE</span>
          <h1>Video Analysis</h1>
          <p>Prepare recorded site footage for the approved analysis workflow.</p>
        </div>
        <span className="video-connection-status">
          <span aria-hidden="true" />
          Backend not connected
        </span>
      </div>

      <div className="video-integration-notice" role="note">
        <span className="video-notice-icon"><Icon name="warning" size={19} /></span>
        <div>
          <strong>Frontend foundation only</strong>
          <p>
            File selection and local validation are available. Upload, processing,
            and incident creation are not connected and will not be simulated.
          </p>
        </div>
      </div>

      <div className="video-analysis-grid">
        <VideoUploadPanel />

        <aside className="video-workflow-card" aria-labelledby="video-workflow-title">
          <div className="video-workflow-card-heading">
            <span className="workflow-card-icon"><Icon name="shield" size={20} /></span>
            <div>
              <span className="section-kicker">WORKFLOW STATUS</span>
              <h2 id="video-workflow-title">Recorded video only</h2>
            </div>
          </div>
          <p className="video-workflow-description">
            This page does not connect to live CCTV or create analysis jobs.
            A backend contract is required before footage can leave this device.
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
              Upload and processing calls remain isolated in
              <code>videoAnalysisService.js</code> until the approved API contract is available.
            </span>
          </div>
        </aside>
      </div>
    </div>
  )
}

export default VideoAnalysisPage