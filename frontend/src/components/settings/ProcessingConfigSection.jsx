import {
  formatFileSize,
  MAX_SITE_NAME_LENGTH,
  VIDEO_FILE_POLICY,
} from '../../services/videoAnalysisService.js'

function ProcessingConfigSection() {
  return (
    <section aria-labelledby="settings-processing-title" className="panel settings-section">
      <div className="panel-heading">
        <div>
          <span className="section-kicker">VIDEO INGESTION</span>
          <h2 id="settings-processing-title">Processing configuration (read-only)</h2>
          <p className="panel-description">
            Active frontend upload constraints aligned with the FastAPI video ingestion service
          </p>
        </div>
        <span className="demo-chip demo-chip-loading">READ-ONLY</span>
      </div>

      <dl className="settings-kv-grid">
        <div>
          <dt>Accepted formats</dt>
          <dd>{VIDEO_FILE_POLICY.acceptedFormatsLabel}</dd>
        </div>
        <div>
          <dt>Maximum upload size</dt>
          <dd>{formatFileSize(VIDEO_FILE_POLICY.maxFileSizeBytes)}</dd>
        </div>
        <div>
          <dt>Optional site name limit</dt>
          <dd>{MAX_SITE_NAME_LENGTH} characters</dd>
        </div>
        <div>
          <dt>Generic MIME fallback</dt>
          <dd>Allowed when file extension is supported</dd>
        </div>
      </dl>

      <p className="table-footnote">
        Backend processing parameters cannot be edited from the frontend. Update server configuration directly via environment variables.
      </p>
    </section>
  )
}

export default ProcessingConfigSection
