import Icon from '../layout/Icon.jsx'

const workflowSteps = [
  { number: '01', label: 'Add site footage' },
  { number: '02', label: 'Set safety zones' },
  { number: '03', label: 'Review findings' },
]

function VideoAnalysisOverview() {
  return (
    <section className="panel analysis-panel" aria-labelledby="analysis-title">
      <div className="panel-heading analysis-heading">
        <div>
          <span className="section-kicker">VIDEO WORKSPACE</span>
          <h2 id="analysis-title">Video analysis</h2>
          <p className="panel-description">Recorded footage review</p>
        </div>
        <span className="connection-pill">
          <span className="connection-dot" aria-hidden="true" />
          API connected
        </span>
      </div>

      <div className="analysis-empty-state">
        <span className="analysis-camera-icon"><Icon name="video" size={23} /></span>
        <h3>Upload footage to begin analysis</h3>
        <p>
          Use the Video Analysis workspace to upload recorded site footage.
          Confirmed incidents will appear in the review queue above once
          processing completes.
        </p>
      </div>

      <div className="analysis-workflow" aria-label="Planned analysis workflow">
        {workflowSteps.map((step) => (
          <div className="workflow-step" key={step.number}>
            <span className="workflow-number">{step.number}</span>
            <span>{step.label}</span>
          </div>
        ))}
      </div>
    </section>
  )
}

export default VideoAnalysisOverview