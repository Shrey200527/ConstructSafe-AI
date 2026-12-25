import { useCallback, useEffect, useRef, useState } from 'react'
import './App.css'
import Sidebar from './components/layout/Sidebar.jsx'
import Topbar from './components/layout/Topbar.jsx'
import DashboardPage from './pages/DashboardPage.jsx'
import IncidentCenterPage from './pages/IncidentCenterPage.jsx'
import LoginPage from './pages/LoginPage.jsx'
import ReportsPage from './pages/ReportsPage.jsx'
import SafetyAnalyticsPage from './pages/SafetyAnalyticsPage.jsx'
import SettingsPage from './pages/SettingsPage.jsx'
import UsersPage from './pages/UsersPage.jsx'
import VideoAnalysisPage from './pages/VideoAnalysisPage.jsx'
import ZoneConfigurationPage from './pages/ZoneConfigurationPage.jsx'
import {
  checkBackendHealth,
  clearAccessToken,
  logoutUser,
  setAccessToken,
  setUnauthorizedHandler,
} from './services/videoAnalysisService.js'

function App() {
  const [currentUser, setCurrentUser] = useState(null)
  const [sessionMessage, setSessionMessage] = useState('')
  const [activePage, setActivePage] = useState('Overview')
  const [isZoneFormDirty, setIsZoneFormDirty] = useState(false)
  const [backendReachable, setBackendReachable] = useState(null)

  const handleNavigate = useCallback((nextPage) => {
    if (nextPage === 'Users' && currentUser?.role !== 'ADMIN') {
      return
    }
    if (nextPage === activePage) {
      return
    }
    if (activePage === 'Zone Configuration' && isZoneFormDirty) {
      if (!window.confirm('Discard unsaved zone changes?')) {
        return
      }
      setIsZoneFormDirty(false)
    }
    setActivePage(nextPage)
  }, [activePage, currentUser?.role, isZoneFormDirty])

  const handleLoginSuccess = useCallback((token, user) => {
    setAccessToken(token)
    setCurrentUser(user)
    setSessionMessage('')
    setIsZoneFormDirty(false)
    setActivePage('Overview')
  }, [])

  const handleLogout = useCallback(() => {
    if (activePage === 'Zone Configuration' && isZoneFormDirty) {
      if (!window.confirm('Discard unsaved zone changes?')) {
        return
      }
    }
    // Backend logout is stateless: clear in-memory token regardless of network outcome.
    logoutUser().catch(() => {})
    clearAccessToken()
    setIsZoneFormDirty(false)
    setCurrentUser(null)
    setSessionMessage('')
  }, [activePage, isZoneFormDirty])

  useEffect(() => {
    setUnauthorizedHandler(() => {
      clearAccessToken()
      setIsZoneFormDirty(false)
      setCurrentUser(null)
      setSessionMessage('Your session expired. Please sign in again.')
    })
    return () => {
      setUnauthorizedHandler(null)
    }
  }, [])
  const [healthChecking, setHealthChecking] = useState(false)
  const healthRequestIdRef = useRef(0)
  const healthInFlightRef = useRef(false)

  const runHealthCheck = useCallback(() => {
    if (healthInFlightRef.current) {
      return
    }
    const requestId = healthRequestIdRef.current + 1
    healthRequestIdRef.current = requestId
    healthInFlightRef.current = true
    setHealthChecking(true)

    checkBackendHealth().then((ok) => {
      if (healthRequestIdRef.current !== requestId) {
        return
      }
      setBackendReachable(ok)
    }).finally(() => {
      if (healthRequestIdRef.current === requestId) {
        healthInFlightRef.current = false
        setHealthChecking(false)
      }
    })
  }, [])

  useEffect(() => {
    const requestId = healthRequestIdRef.current + 1
    healthRequestIdRef.current = requestId
    healthInFlightRef.current = true

    checkBackendHealth().then((ok) => {
      if (healthRequestIdRef.current !== requestId) {
        return
      }
      setBackendReachable(ok)
    }).finally(() => {
      if (healthRequestIdRef.current === requestId) {
        healthInFlightRef.current = false
        setHealthChecking(false)
      }
    })

    return () => {
      healthRequestIdRef.current += 1
      healthInFlightRef.current = false
    }
  }, [])

  const backendStatus =
    backendReachable === true
      ? 'connected'
      : backendReachable === false
        ? 'unavailable'
        : 'checking'

  if (!currentUser) {
    return (
      <LoginPage
        backendStatus={backendStatus}
        onLoginSuccess={handleLoginSuccess}
        sessionMessage={sessionMessage}
      />
    )
  }

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>
      <Sidebar
        activePage={activePage}
        backendStatus={backendStatus}
        onNavigate={handleNavigate}
        userRole={currentUser.role}
      />
      <div className="app-main">
        <Topbar
          backendStatus={backendStatus}
          currentUser={currentUser}
          onLogout={handleLogout}
          pageTitle={activePage}
        />
        <main className="page-content" id="main-content" tabIndex={-1}>
          {activePage === 'Overview' ? (
            <DashboardPage onNavigate={handleNavigate} />
          ) : activePage === 'Video Analysis' ? (
            <VideoAnalysisPage
              backendReachable={backendReachable}
              healthChecking={healthChecking}
              onRetryConnection={runHealthCheck}
              userRole={currentUser.role}
            />
          ) : activePage === 'Incident Center' ? (
            <IncidentCenterPage />
          ) : activePage === 'Zone Configuration' ? (
            <ZoneConfigurationPage
              liveMode
              onDirtyChange={setIsZoneFormDirty}
              userRole={currentUser.role}
            />
          ) : activePage === 'Safety Analytics' ? (
            <SafetyAnalyticsPage liveMode />
          ) : activePage === 'Reports' ? (
            <ReportsPage liveMode userRole={currentUser.role} />
          ) : activePage === 'Users' && currentUser.role === 'ADMIN' ? (
            <UsersPage currentUser={currentUser} />
          ) : activePage === 'Settings' ? (
            <SettingsPage
              backendStatus={backendStatus}
              healthChecking={healthChecking}
              onRetryConnection={runHealthCheck}
            />
          ) : (
            <section className="planned-page" aria-labelledby="planned-title">
              <span className="eyebrow">WORKSPACE</span>
              <h1 id="planned-title">{activePage}</h1>
              <p>
                This workspace is planned for a future phase. No live data or
                connected functionality is available here yet.
              </p>
              <button
                className="button button-secondary"
                onClick={() => handleNavigate('Overview')}
                type="button"
              >
                Return to overview
              </button>
            </section>
          )}
        </main>
      </div>
    </div>
  )
}

export default App
