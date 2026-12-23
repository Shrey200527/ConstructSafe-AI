import { useState } from 'react'
import IncidentList from '../components/dashboard/IncidentList.jsx'
import MetricCard from '../components/dashboard/MetricCard.jsx'
import SafetyTrendChart from '../components/dashboard/SafetyTrendChart.jsx'
import SeverityDistribution from '../components/dashboard/SeverityDistribution.jsx'
import SiteOperationsSummary from '../components/dashboard/SiteOperationsSummary.jsx'
import VideoAnalysisOverview from '../components/dashboard/VideoAnalysisOverview.jsx'
import {
  DEMO_DATA_AS_OF,
  demoSiteOperations,
  getDemoDashboardData,
} from '../services/dashboardData.js'
import Icon from '../components/layout/Icon.jsx'

function DashboardPage() {
  const [rangeDays, setRangeDays] = useState(30)
  const dashboardData = getDemoDashboardData(rangeDays)

  return (
    <div className="dashboard-page">
      <div className="demo-notice" role="note">
        <span className="demo-notice-icon"><Icon name="warning" size={18} /></span>
        <div>
          <strong>Demonstration data</strong>
          <span>
            Everything shown is DEMO sample content. No AI detection or video
            analysis is connected; the date filter only changes this sample data.
          </span>
        </div>
      </div>

      <div className="dashboard-heading">
        <div>
          <span className="eyebrow">SITE OPERATIONS</span>
          <h1>Overview</h1>
          <p>Safety activity at a glance</p>
        </div>
        <div className="dashboard-controls">
          <label className="range-filter" htmlFor="demo-date-range">
            <span>DATE RANGE <span className="filter-demo-label">· DEMO</span></span>
            <select
              id="demo-date-range"
              onChange={(event) => setRangeDays(Number(event.target.value))}
              value={rangeDays}
            >
              <option value={7}>Last 7 days</option>
              <option value={30}>Last 30 days</option>
              <option value={90}>Last 90 days</option>
            </select>
          </label>
          <span className="date-range-caption" role="status" aria-live="polite">
            {dashboardData.rangeLabel}
          </span>
        </div>
      </div>

      <section className="metrics-grid" aria-label="Sample safety metrics">
        {dashboardData.metrics.map((metric) => (
          <MetricCard key={metric.label} {...metric} />
        ))}
      </section>

      <div className="dashboard-visualizations">
        <SafetyTrendChart data={dashboardData.trend} rangeDays={rangeDays} />
        <SeverityDistribution
          distribution={dashboardData.severityDistribution}
          total={dashboardData.incidents.length}
        />
      </div>

      <SiteOperationsSummary site={demoSiteOperations} />

      <div className="dashboard-content-grid">
        <IncidentList incidents={dashboardData.incidents} />
        <VideoAnalysisOverview />
      </div>

      <footer className="dashboard-footer">
        <span><span className="footer-status-dot" /> DEMO preview workspace</span>
        <span>Sample data through {DEMO_DATA_AS_OF} · backend services are not connected.</span>
      </footer>
    </div>
  )
}

export default DashboardPage