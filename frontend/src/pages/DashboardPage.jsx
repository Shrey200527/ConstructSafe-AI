import { useEffect, useMemo, useRef, useState } from 'react'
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
  getAnalyticsSummary,
  getAnalyticsTrends,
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

function DashboardPage({ onNavigate, demoMode = false }) {
  const [rangeDays, setRangeDays] = useState(30)
  const [live, setLive] = useState({ mode: 'loading', items: [], total: 0, error: '' })
  const [analyticsSummary, setAnalyticsSummary] = useState(null)
  const [analyticsTrends, setAnalyticsTrends] = useState(null)
  const [reloadTick, setReloadTick] = useState(0)
  const [selectedIncident, setSelectedIncident] = useState(null)
  const [incidentDetail, setIncidentDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')
  const detailRequestIdRef = useRef(0)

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
          error: '',
        })
      })
      .catch((error) => {
        if (!cancelled) {
          setLive({
            mode: 'error',
            items: [],
            total: 0,
            error: error?.message || 'Unable to load incidents from the backend API.',
          })
        }
      })

    getAnalyticsSummary()
      .then((summary) => {
        if (!cancelled && summary && typeof summary === 'object') {
          setAnalyticsSummary(summary)
        }
      })
      .catch(() => {
        if (!cancelled) {
          setAnalyticsSummary(null)
        }
      })

    getAnalyticsTrends({ bucket: 'day' })
      .then((trends) => {
        if (!cancelled && trends && typeof trends === 'object') {
          setAnalyticsTrends(trends)
        }
      })
      .catch(() => {
        if (!cancelled) {
          setAnalyticsTrends(null)
        }
      })

    return () => {
      cancelled = true
      detailRequestIdRef.current += 1
    }
  }, [reloadTick])

  const isLoading = live.mode === 'loading'
  const hasLiveData = live.mode === 'live' && live.total > 0
  const useDemoDataset = demoMode && !isLoading && !hasLiveData
  const isLive = live.mode === 'live' && !useDemoDataset
  const isError = live.mode === 'error' && !useDemoDataset
  const incidents = useMemo(
    () => (useDemoDataset ? demoData.incidents : isLive ? live.items : []),
    [useDemoDataset, demoData.incidents, isLive, live.items],
  )
  const severityDistribution = useMemo(
    () => (
      useDemoDataset
        ? demoData.severityDistribution
        : isLive
          ? buildSeverityDistribution(live.items)
          : buildSeverityDistribution([])
    ),
    [useDemoDataset, demoData.severityDistribution, isLive, live.items],
  )

  async function fetchIncidentDetail(incident) {
    const requestId = detailRequestIdRef.current + 1
    detailRequestIdRef.current = requestId

    setSelectedIncident(incident)
    setIncidentDetail(null)
    setDetailError('')
    setDetailLoading(true)

    try {
      const detail = await getIncident(incident.incidentId)
      if (detailRequestIdRef.current !== requestId) {
        return
      }
      setIncidentDetail(detail)
    } catch (error) {
      if (detailRequestIdRef.current !== requestId) {
        return
      }
      setIncidentDetail(null)
      setDetailError(
        error?.message
          ? `Unable to load incident details: ${error.message}`
          : 'Unable to load incident details. Please try again.',
      )
    } finally {
      if (detailRequestIdRef.current === requestId) {
        setDetailLoading(false)
      }
    }
  }

  function handleSelectIncident(incident) {
    return fetchIncidentDetail(incident)
  }

  function handleRetryIncidentDetail() {
    if (!selectedIncident) {
      return
    }
    return fetchIncidentDetail(selectedIncident)
  }

  const metrics = useMemo(() => {
    if (useDemoDataset) {
      return demoData.metrics.map((metric) => ({
        ...metric,
        context: metric.context.startsWith('DEMO')
          ? metric.context
          : `DEMO · ${metric.context}`,
      }))
    }
    const scoreVal =
      analyticsSummary?.average_verified_safety_score !== null
      && analyticsSummary?.average_verified_safety_score !== undefined
      && Number.isFinite(Number(analyticsSummary.average_verified_safety_score))
        ? Number(analyticsSummary.average_verified_safety_score).toFixed(1)
        : '—'
    const scoreContext = analyticsSummary
      ? analyticsSummary.coverage_status === 'CALCULATED'
        ? 'LIVE · Verified coverage'
        : `LIVE · ${analyticsSummary.coverage_status}`
      : 'Not supplied by dashboard feed'

    return [
      {
        label: 'Confirmed incidents',
        value: isLive
          ? String(live.total).padStart(2, '0')
          : '—',
        context: isLoading
          ? 'Loading from backend…'
          : isError
            ? 'Backend unavailable'
            : 'LIVE · Backend total · all dates',
        icon: 'incidents',
        tone: 'orange',
      },
      {
        label: 'Avg verified safety score',
        value: isLive && analyticsSummary ? scoreVal : '—',
        context: isLoading
          ? 'Loading from backend…'
          : isError
            ? 'Backend unavailable'
            : scoreContext,
        icon: 'shield',
        tone: 'green',
      },
      {
        label: 'High-risk zones',
        value: isLive && Number.isFinite(analyticsSummary?.high_risk_zone_count)
          ? String(analyticsSummary.high_risk_zone_count)
          : '—',
        context: isLoading
          ? 'Loading from backend…'
          : isError
            ? 'Backend unavailable'
            : analyticsSummary
              ? 'LIVE · Verified zones only'
              : 'Not supplied by dashboard feed',
        icon: 'warning',
        tone: 'slate',
      },
      {
        label: 'Safety assessments',
        value: isLive && Number.isFinite(analyticsSummary?.assessment_count)
          ? String(analyticsSummary.assessment_count)
          : '—',
        context: isLoading
          ? 'Loading from backend…'
          : isError
            ? 'Backend unavailable'
            : analyticsSummary
              ? 'LIVE · Scores & risk rows'
              : 'Not supplied by dashboard feed',
        icon: 'analytics',
        tone: 'blue',
      },
    ]
  }, [analyticsSummary, demoData.metrics, isError, isLive, isLoading, live.total, useDemoDataset])

  const liveTrendData = useMemo(() => {
    const series = analyticsTrends?.safety_score_series
    if (!Array.isArray(series) || series.length === 0) {
      return []
    }
    return series
      .filter((point) => typeof point?.value === 'number' && Number.isFinite(point.value) && point.bucket)
      .map((point) => ({ date: point.bucket, compliance: point.value }))
  }, [analyticsTrends])

  const trendMode = liveTrendData.length > 0 ? 'live' : useDemoDataset ? 'demo' : 'unavailable'
  const trendData = liveTrendData.length > 0 ? liveTrendData : useDemoDataset ? demoData.trend : []

  return (
    <div className="dashboard-page">
      <div
        className={`demo-notice${isLoading ? ' demo-notice-loading' : ''}`}
        role={isError ? 'alert' : isLoading ? 'status' : 'note'}
        aria-live={isLoading ? 'polite' : undefined}
      >
        <span className="demo-notice-icon">
          <Icon name={isLoading ? 'clock' : isLive ? 'shield' : 'warning'} size={18} />
        </span>
        <div>
          <strong>
            {isLoading
              ? 'Loading incident data'
              : useDemoDataset
                ? 'DEMO / SAMPLE DATA'
                : isLive
                  ? 'Live incident data'
                  : 'Backend data unavailable'}
          </strong>
          <span>
            {isLoading
              ? 'Requesting confirmed incidents from the backend API.'
              : useDemoDataset
                ? 'Showing clearly labelled synthetic DEMO data because DEMO_MODE is enabled and no live processed incidents exist yet. Real processed videos replace this automatically without mixing data.'
                : isLive
                  ? 'Incident counts and severity distribution below come directly from the backend API. Unsupplied trends and site metrics are withheld.'
                  : live.error || 'Could not load confirmed incidents from the backend API. No demonstration incidents are substituted.'}
          </span>
        </div>
        {isError && (
          <button
            className="incident-detail-retry"
            onClick={() => {
              setLive({ mode: 'loading', items: [], total: 0, error: '' })
              setReloadTick((t) => t + 1)
            }}
            type="button"
          >
            Retry
          </button>
        )}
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
            {isLoading
              ? 'Checking backend incident feed…'
              : isLive
                ? 'Live incidents are not date-filtered'
                : demoData.rangeLabel}
          </span>
        </div>
      </div>

      <section
        className="metrics-grid"
        aria-label={isLoading
          ? 'Loading confirmed incident total and DEMO sample metrics'
          : isLive
            ? 'Live confirmed incident total and DEMO sample metrics'
            : 'DEMO safety metrics'}
      >
        {metrics.map((metric) => (
          <MetricCard key={metric.label} {...metric} />
        ))}
      </section>

      <div className="dashboard-visualizations">
        <SafetyTrendChart data={trendData} mode={trendMode} rangeDays={rangeDays} />
        <SeverityDistribution
          distribution={severityDistribution}
          mode={useDemoDataset ? 'demo' : live.mode}
          total={incidents.length}
        />
      </div>

      <SiteOperationsSummary site={demoSiteOperations} />

      <div className="dashboard-content-grid">
        <IncidentList
          detail={incidentDetail}
          detailError={detailError}
          detailLoading={detailLoading}
          incidents={incidents}
          mode={useDemoDataset ? 'demo' : live.mode}
          onRetryDetail={handleRetryIncidentDetail}
          onSelectIncident={isLive ? handleSelectIncident : undefined}
          selectedIncident={selectedIncident}
        />
        <VideoAnalysisOverview
          onOpenVideoAnalysis={onNavigate ? () => onNavigate('Video Analysis') : undefined}
        />
      </div>

      <footer className="dashboard-footer">
        <span>
          <span className="footer-status-dot" />{' '}
          {isLoading
            ? 'Connecting to incident feed'
            : isLive
              ? 'Live incident feed'
              : 'DEMO preview workspace'}
        </span>
        <span>
          {isLoading
            ? 'Requesting GET /api/v1/incidents · other metrics are samples'
            : isLive
              ? 'Incidents via GET /api/v1/incidents · other metrics are samples'
              : `Sample data through ${DEMO_DATA_AS_OF} · backend services are not connected.`}
        </span>
      </footer>
    </div>
  )
}

export default DashboardPage
