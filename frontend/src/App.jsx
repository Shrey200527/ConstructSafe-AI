import { useState } from 'react'
import './App.css'
import Sidebar from './components/layout/Sidebar.jsx'
import Topbar from './components/layout/Topbar.jsx'
import DashboardPage from './pages/DashboardPage.jsx'
import VideoAnalysisPage from './pages/VideoAnalysisPage.jsx'

function App() {
  const [activePage, setActivePage] = useState('Overview')

  return (
    <div className="app-shell">
      <Sidebar activePage={activePage} onNavigate={setActivePage} />
      <div className="app-main">
        <Topbar pageTitle={activePage} />
        <main className="page-content" id="main-content">
          {activePage === 'Overview' ? (
            <DashboardPage />
          ) : activePage === 'Video Analysis' ? (
            <VideoAnalysisPage />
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
                onClick={() => setActivePage('Overview')}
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
