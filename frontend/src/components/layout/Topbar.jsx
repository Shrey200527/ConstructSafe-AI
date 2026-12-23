function Topbar({ pageTitle }) {
  return (
    <header className="topbar">
      <div className="topbar-heading">
        <span className="topbar-context">CONSTRUCTSAFE AI</span>
        <span className="topbar-divider" aria-hidden="true">/</span>
        <span className="topbar-page">{pageTitle}</span>
      </div>
      <div className="environment-badge">
        <span className="environment-dot" aria-hidden="true" />
        Preview environment
      </div>
    </header>
  )
}

export default Topbar