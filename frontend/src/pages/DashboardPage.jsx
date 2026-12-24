import { useEffect, useMemo, useState } from 'react'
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
import {
  getIncident,
  listIncidents,
  mapApiIncidentToDisplay,
} from '../services/videoAnalysisService.js'
import Icon from '../components/layout/Icon.jsx'

const SEVERITY_ORDER = ['Critical', 'High', 'Medium', 'Low']

function buildSeverityDistribution(incidents) {
  return SEVERITY_ORDER.map((severity) => ({
    severity,
    count: incidents.filter((incident) => incident.severity === severity).length,
    tone: severity.toLowerCase(),
  }))
}

function DashboardPage() {
  const [rangeDays, setRangeDays] = useState(30)
  const [live, setLive] = useState({ mode: 'loading', items: [], total: 0 })
  const [selectedIncident, setSelectedIncident] = useState(null)
  const [incidentDetail, setIncidentDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)

  const demoData = getDemoDashboardData(rangeDays)

  useEffect(() => {
    let cancelled = false
    listIncidents({ limit: 50 })
      .then((response) => {
        if (cancelled) {
          return
        }
        setLive({
          mode: 'live',
          items: (response.items ?? []).map(mapApiIncidentToDisplay),
          total: response.total,
        })
      })
      .catch(() => {
        if (!cancelled) {
          setLive({ mode: 'demo', items: [], total: 0 })
        }
      })
    return () => {
      cancelled = true
    }
  }, [])

  const isLive = live.mode === 'live'
  const incidents = useMemo(
    () => (isLive ? live.items : demoData.incidents),
    [isLive, live.items, demoData.incidents],
  )
  const severityDistribution = useMemo(
    () => (isLive ? buildSeverityDistribution(live.items) : demoData.severityDistribution),
    [isLive, live.items, demoData.severityDistribution],
  )

  async function handleSelectIncident(incident) {
    setSelectedIncident(incident)
    setIncidentDetail(null)
    setDetailLoading(true)
    try {
      const detail = await getIncident(incident.incidentId)
      setIncidentDetail(detail)
    } catch {
      setIncidentDetail(null)
    } finally {
      setDetailLoading(false)
    }
  }

  const metrics = useMemo(
    () => demoData.metrics.map((metric) => {
      if (metric.label === 'Incidents in range' && isLive) {
        return {
          ...metric,
          label: 'Confirmed incidents',
          value: String(live.total).padStart(2, '0'),
          context: 'LIVE · Backend total · all dates',
        }
      }

      return {
        ...metric,
        context: metric.context.startsWith('DEMO')
          ? metric.context
          : `DEMO · ${metric.context}`,
      }
    }),
    [demoData.metrics, isLive, live.total],
  )

  return (
    <div className="dashboard-page">
      <div className="demo-notice" role="note">
        <span className="demo-notice-icon"><Icon name="warning" size={18} /></span>
        <div>
          <strong>{isLive ? 'Live incident data' : 'Demonstration data'}</strong>
          <span>
            {isLive
              ? 'Incident records below come from the backend API. Charts and site metrics remain illustrative samples.'
              : 'Everything shown is DEMO sample content. No AI detection or video analysis is connected; the date filter only changes this sample data.'}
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
            {isLive ? 'Live incidents are not date-filtered' : demoData.rangeLabel}
          </span>
        </div>
      </div>

      <section
        className="metrics-grid"
        aria-label={isLive
          ? 'Live confirmed incident total and DEMO sample metrics'
          : 'DEMO safety metrics'}
      >
        {metrics.map((metric) => (
          <MetricCard key={metric.label} {...metric} />
        ))}
      </section>

      <div className="dashboard-visualizations">
        <SafetyTrendChart data={demoData.trend} rangeDays={rangeDays} />
        <SeverityDistribution
          distribution={severityDistribution}
          mode={isLive ? 'live' : 'demo'}
          total={incidents.length}
        />
      </div>

      <SiteOperationsSummary site={demoSiteOperations} />

      <div className="dashboard-content-grid">
        <IncidentList
          detail={incidentDetail}
          detailLoading={detailLoading}
          incidents={incidents}
          mode={isLive ? 'live' : 'demo'}
          onSelectIncident={isLive ? handleSelectIncident : undefined}
          selectedIncident={selectedIncident}
        />
        <VideoAnalysisOverview />
      </div>

      <footer className="dashboard-footer">
        <span><span className="footer-status-dot" /> {isLive ? 'Live incident feed' : 'DEMO preview workspace'}</span>
        <span>
          {isLive
            ? 'Incidents via GET /api/v1/incidents · other metrics are samples'
            : `Sample data through ${DEMO_DATA_AS_OF} · backend services are not connected.`}
        </span>
      </footer>
    </div>
  )
}

export default DashboardPage
