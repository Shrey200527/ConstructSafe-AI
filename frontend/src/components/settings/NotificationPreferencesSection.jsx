import Icon from '../layout/Icon.jsx'

function NotificationPreferencesSection() {
  return (
    <section aria-labelledby="settings-notifications-title" className="panel settings-section">
      <div className="panel-heading">
        <div>
          <span className="section-kicker">ALERTS</span>
          <h2 id="settings-notifications-title">Notification preferences</h2>
          <p className="panel-description">
            Alert delivery rules and escalation channels
          </p>
        </div>
        <span className="demo-chip demo-chip-loading">UNAVAILABLE</span>
      </div>

      <div className="demo-notice demo-notice-loading" role="note">
        <span className="demo-notice-icon">
          <Icon name="warning" size={18} />
        </span>
        <div>
          <strong>No notification backend connected</strong>
          <span>
            Notification persistence, email/webhook delivery, and user preference APIs
            are not implemented yet. No placeholder toggles or save actions are shown.
          </span>
        </div>
      </div>
    </section>
  )
}

export default NotificationPreferencesSection
