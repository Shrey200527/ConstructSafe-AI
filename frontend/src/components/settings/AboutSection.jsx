function AboutSection() {
  return (
    <section aria-labelledby="settings-about-title" className="panel settings-section">
      <div className="panel-heading">
        <div>
          <span className="section-kicker">ABOUT</span>
          <h2 id="settings-about-title">ConstructSafe AI</h2>
          <p className="panel-description">
            Construction site safety intelligence platform for recorded footage analysis,
            confirmed incident review, zone boundary management, and risk reporting.
          </p>
        </div>
      </div>

      <dl className="settings-kv-grid">
        <div>
          <dt>Frontend stack</dt>
          <dd>React 19 · Vite 8</dd>
        </div>
        <div>
          <dt>Backend framework</dt>
          <dd>FastAPI · SQLAlchemy</dd>
        </div>
        <div>
          <dt>Connected V1 modules</dt>
          <dd>Overview, Video Analysis, Incident Center</dd>
        </div>
        <div>
          <dt>API-pending V1 foundations</dt>
          <dd>Zone Configuration, Safety Analytics, Reports</dd>
        </div>
      </dl>
    </section>
  )
}

export default AboutSection
