import AboutSection from '../components/settings/AboutSection.jsx'
import NotificationPreferencesSection from '../components/settings/NotificationPreferencesSection.jsx'
import ProcessingConfigSection from '../components/settings/ProcessingConfigSection.jsx'
import SystemStatusSection from '../components/settings/SystemStatusSection.jsx'
import WorkspaceInfoSection from '../components/settings/WorkspaceInfoSection.jsx'

function SettingsPage({
  backendStatus = 'checking',
  healthChecking = false,
  onRetryConnection,
}) {
  return (
    <div className="settings-page">
      <div className="dashboard-heading">
        <div>
          <span className="eyebrow">PREFERENCES &amp; SYSTEM</span>
          <h1>Settings</h1>
          <p>
            Review workspace runtime configuration, upload limits, and backend service
            availability.
          </p>
        </div>
      </div>

      <WorkspaceInfoSection
        backendStatus={backendStatus}
        healthChecking={healthChecking}
        onRetryConnection={onRetryConnection}
      />
      <SystemStatusSection backendStatus={backendStatus} />
      <ProcessingConfigSection />
      <NotificationPreferencesSection />
      <AboutSection />
    </div>
  )
}

export default SettingsPage
