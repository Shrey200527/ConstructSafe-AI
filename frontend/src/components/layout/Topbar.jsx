const STATUS_LABELS = {
  connected: 'API connected',
  unavailable: 'Backend unavailable',
  checking: 'Checking backend…',
}

function Topbar({
  pageTitle,
  backendStatus = 'checking',
  currentUser = null,
  demoMode = false,
  onLogout,
}) {
  const label = STATUS_LABELS[backendStatus] ?? STATUS_LABELS.checking

  return (
    <header className="topbar">
      <div className="topbar-heading">
        <span className="topbar-context">CONSTRUCTSAFE AI</span>
        <span className="topbar-divider" aria-hidden="true">/</span>
        <span className="topbar-page">{pageTitle}</span>
      </div>
      <div className="topbar-actions">
        {demoMode && (
          <span className="role-badge" role="status">
            DEMO MODE
          </span>
        )}
        <div className="environment-badge" role="status" aria-live="polite">
          <span
            className={`environment-dot${backendStatus === 'connected' ? ' is-connected' : backendStatus === 'unavailable' ? ' is-unavailable' : ''}`}
            aria-hidden="true"
          />
          {label}
        </div>
        {currentUser && (
          <div className="topbar-user">
            <span className="topbar-user-name">{currentUser.full_name}</span>
            <span className="role-badge">{currentUser.role.replaceAll('_', ' ')}</span>
          </div>
        )}
        {!demoMode && onLogout && (
          <button
            className="logout-button"
            onClick={onLogout}
            type="button"
          >
            Sign out
          </button>
        )}
      </div>
    </header>
  )
}

export default Topbar