import Icon from './Icon.jsx'

const navigationGroups = [
  {
    label: 'WORKSPACE',
    items: [
      { label: 'Overview', icon: 'overview' },
      { label: 'Video Analysis', icon: 'video' },
      { label: 'Incident Center', icon: 'incidents' },
      { label: 'Zone Configuration', icon: 'zones' },
    ],
  },
  {
    label: 'INSIGHTS',
    items: [
      { label: 'Safety Analytics', icon: 'analytics' },
      { label: 'Reports', icon: 'reports' },
    ],
  },
]

const WORKSPACE_STATUS_LABELS = {
  connected: 'API connected',
  unavailable: 'Backend unavailable',
  checking: 'Checking backend…',
}

function Sidebar({ activePage, onNavigate, backendStatus = 'checking', userRole = null }) {
  const statusLabel = WORKSPACE_STATUS_LABELS[backendStatus] ?? WORKSPACE_STATUS_LABELS.checking
  const isAdmin = userRole === 'ADMIN'
  return (
    <aside className="sidebar" aria-label="Application sidebar">
      <div className="brand-lockup">
        <span className="brand-mark">
          <Icon name="shield" size={23} />
        </span>
        <span className="brand-name">
          <strong>ConstructSafe</strong>
          <span>AI SAFETY INTELLIGENCE</span>
        </span>
      </div>

      <nav className="sidebar-nav" aria-label="Main navigation">
        {navigationGroups.map((group) => (
          <div className="nav-group" key={group.label}>
            <p className="nav-group-label">{group.label}</p>
            {group.items.map((item) => (
              <button
                aria-label={item.label}
                aria-current={activePage === item.label ? 'page' : undefined}
                className={`nav-item${activePage === item.label ? ' is-active' : ''}`}
                key={item.label}
                onClick={() => onNavigate(item.label)}
                title={item.label}
                type="button"
              >
                <Icon name={item.icon} size={19} />
                <span>{item.label}</span>
              </button>
            ))}
          </div>
        ))}
        <div className="nav-group nav-group-settings">
          <p className="nav-group-label">{isAdmin ? 'ADMINISTRATION' : 'PREFERENCES'}</p>
          {isAdmin && (
            <button
              aria-label="Users"
              aria-current={activePage === 'Users' ? 'page' : undefined}
              className={`nav-item${activePage === 'Users' ? ' is-active' : ''}`}
              onClick={() => onNavigate('Users')}
              title="Users"
              type="button"
            >
              <Icon name="people" size={19} />
              <span>Users</span>
            </button>
          )}
          <button
            aria-label="Settings"
            aria-current={activePage === 'Settings' ? 'page' : undefined}
            className={`nav-item${activePage === 'Settings' ? ' is-active' : ''}`}
            onClick={() => onNavigate('Settings')}
            title="Settings"
            type="button"
          >
            <Icon name="settings" size={19} />
            <span>Settings</span>
          </button>
        </div>
      </nav>

      <div className="sidebar-workspace">
        <span className="workspace-avatar" aria-hidden="true">CS</span>
        <span className="workspace-copy">
          <strong>ConstructSafe AI</strong>
          <span>{statusLabel}</span>
        </span>
      </div>
    </aside>
  )
}

export default Sidebar