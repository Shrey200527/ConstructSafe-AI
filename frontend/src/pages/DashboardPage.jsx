import { useEffect, useMemo, useRef, useState } from 'react'
import IncidentList from '../components/dashboard/IncidentList.jsx'
import MetricCard from '../components/dashboard/MetricCard.jsx'
import SafetyTrendChart from '../components/dashboard/SafetyTrendChart.jsx'
import SeverityDistribution from '../components/dashboard/SeverityDistribution.jsx'
import VideoAnalysisOverview from '../components/dashboard/VideoAnalysisOverview.jsx'
import {
  demoProcessedVideos,
  demoZones,
  getDemoDashboardData,
} from '../services/dashboardData.js'
import {
  getAnalyticsSummary,
  getAnalyticsTrends,
  getIncident,
  listIncidents,
  listVideos,
  listZones,
  mapApiIncidentToDisplay,
} from '../services/videoAnalysisService.js'
import Icon from '../components/layout/Icon.jsx'

const SEVERITY_ORDER = ['Critical', 'High', 'Medium', 'Low']
const PROCESSING_STATUSES = new Set(['QUEUED', 'CLAIMED', 'RUNNING', 'DETECTING', 'SAFETY_ANALYSIS', 'PERSISTING'])

function buildSeverityDistribution(incidents) {
  return SEVERITY_ORDER.map((severity) => ({
    severity,
    count: incidents.filter((incident) => incident.severity === severity).length,
    tone: severity.toLowerCase(),
  }))
}

function getDateRangeParams(days) {
  const end = new Date()
  const start = new Date(end.getTime() - (days - 1) * 24 * 60 * 60 * 1000)
  return {
    dateFrom: start.toISOString().slice(0, 10),
    dateTo: end.toISOString().slice(0, 10),
  }
}

function DashboardPage({ onNavigate, refreshKey = 0, demoMode = false }) {
  const [rangeDays, setRangeDays] = useState(30)
  const [live, setLive] = useState({ mode: 'loading', items: [], total: 0, error: '' })
  const [videosState, setVideosState] = useState({ status: 'loading', items: [], total: 0 })
  const [zonesTotal, setZonesTotal] = useState(null)
  const [analyticsSummary, setAnalyticsSummary] = useState(null)
  const [analyticsTrends, setAnalyticsTrends] = useState(null)
  const [reloadTick, setReloadTick] = useState(0)
  const [selectedIncident, setSelectedIncident] = useState(null)
  const [incidentDetail, setIncidentDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')
  const detailRequestIdRef = useRef(0)

  useEffect(() => {
    let cancelled = false
    const { dateFrom, dateTo } = getDateRangeParams(rangeDays)

    listIncidents({ limit: 50 })
      .then((response) => {
        if (cancelled) {
          return
        }
        setLive({
          mode: 'live',
          items: (response.items ?? []).map(mapApiIncidentToDisplay),
          total: typeof response.total === 'number' ? response.total : (response.items?.length ?? 0),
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

    listVideos({ limit: 100, offset: 0 })
      .then((response) => {
        if (cancelled) {
          return
        }
        const items = Array.isArray(response?.items) ? response.items : []
        setVideosState({
          status: 'ready',
          items,
          total: typeof response?.total === 'number' ? response.total : items.length,
        })
      })
      .catch(() => {
        if (!cancelled) {
          setVideosState({ status: 'error', items: [], total: 0 })
        }
      })

    listZones({ limit: 1, offset: 0 })
      .then((response) => {
        if (!cancelled) {
          setZonesTotal(typeof response?.total === 'number' ? response.total : 0)
        }
      })
      .catch(() => {
        if (!cancelled) {
          setZonesTotal(null)
        }
      })

    getAnalyticsSummary({ dateFrom, dateTo })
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

    getAnalyticsTrends({ bucket: 'day', dateFrom, dateTo })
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
  }, [rangeDays, reloadTick, refreshKey])

  const isLoading = live.mode === 'loading'
  const isLive = live.mode === 'live'
  const isError = live.mode === 'error'
  const hasVerifiedScore =
    analyticsSummary?.average_verified_safety_score !== null
    && analyticsSummary?.average_verified_safety_score !== undefined
    && Number.isFinite(Number(analyticsSummary.average_verified_safety_score))
  const hasPersistedRecords =
    live.total > 0
    || videosState.total > 0
    || (zonesTotal ?? 0) > 0
    || hasVerifiedScore
  const useDemoDataset =
    demoMode
    && isLive
    && videosState.status === 'ready'
    && !hasPersistedRecords

  const demoData = useMemo(() => getDemoDashboardData(rangeDays), [rangeDays])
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

  const jobCounts = useMemo(() => {
    let completed = 0
    let failed = 0
    let processing = 0
    for (const video of videosState.items) {
      const status = video?.latest_job?.status
      if (status === 'COMPLETED') {
        completed += 1
      } else if (status === 'FAILED') {
        failed += 1
      } else if (status && PROCESSING_STATUSES.has(status)) {
        processing += 1
      }
    }
    return { completed, failed, processing }
  }, [videosState.items])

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
      return [
        {
          label: 'Uploaded videos',
          value: String(demoProcessedVideos.length),
          context: `DEMO · ${demoProcessedVideos.length} completed · 0 processing · 0 failed`,
          icon: 'video',
          tone: 'blue',
        },
        {
          label: 'Confirmed incidents',
          value: String(demoData.incidents.length),
          context: `DEMO · past ${rangeDays} days (illustrative)`,
          icon: 'incidents',
          tone: 'orange',
        },
        {
          label: 'Safety score',
          value: demoData.trend.length
            ? (demoData.trend.reduce((s, p) => s + p.compliance, 0) / demoData.trend.length).toFixed(1)
            : 'Withheld',
          context: 'DEMO · illustrative average (not AI-verified)',
          icon: 'shield',
          tone: 'green',
        },
        {
          label: 'Configured zones',
          value: String(demoZones.length),
          context: `DEMO · ${demoZones.filter((z) => z.is_active).length} active sample zones`,
          icon: 'zones',
          tone: 'slate',
        },
      ]
    }
    const scoreVal = hasVerifiedScore
      ? Number(analyticsSummary.average_verified_safety_score).toFixed(1)
      : 'Withheld'
    const scoreContext = analyticsSummary
      ? analyticsSummary.coverage_status === 'CALCULATED'
        ? 'Verified coverage'
        : analyticsSummary.coverage_status
      : 'Coverage unavailable'

    return [
      {
        label: 'Uploaded videos',
        value: videosState.status === 'ready' ? String(videosState.total) : '—',
        context: videosState.status === 'loading'
          ? 'Loading from backend…'
          : videosState.status === 'error'
            ? 'Backend unavailable'
            : `${jobCounts.completed} completed · ${jobCounts.processing} processing · ${jobCounts.failed} failed`,
        icon: 'video',
        tone: 'blue',
      },
      {
        label: 'Confirmed incidents',
        value: isLive ? String(live.total) : '—',
        context: isLoading
          ? 'Loading from backend…'
          : isError
            ? 'Backend unavailable'
            : 'Confirmed only · excludes raw detections',
        icon: 'incidents',
        tone: 'orange',
      },
      {
        label: 'Safety score',
        value: isLive ? scoreVal : '—',
        context: isLoading
          ? 'Loading from backend…'
          : isError
            ? 'Backend unavailable'
            : scoreContext,
        icon: 'shield',
        tone: 'green',
      },
      {
        label: 'Configured zones',
        value: zonesTotal !== null ? String(zonesTotal) : '—',
        context: isLoading
          ? 'Loading from backend…'
          : isError
            ? 'Backend unavailable'
            : zonesTotal !== null
              ? 'Persisted site boundaries'
              : 'Backend unavailable',
        icon: 'zones',
        tone: 'slate',
      },
    ]
  }, [analyticsSummary, demoData, hasVerifiedScore, isError, isLive, isLoading, jobCounts, live.total, rangeDays, useDemoDataset, videosState, zonesTotal])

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
  const recentJobs = useDemoDataset ? [] : videosState.items.slice(0, 6)

  return (
    <div className="dashboard-page">
      {(isLoading || isError || useDemoDataset) && (
        <div
          className={`demo-notice${isLoading || useDemoDataset ? ' demo-notice-loading' : ''}`}
          role={isError ? 'alert' : isLoading ? 'status' : 'note'}
          aria-live={isLoading ? 'polite' : undefined}
        >
          <span className="demo-notice-icon">
            <Icon name={isLoading ? 'clock' : 'warning'} size={18} />
          </span>
          <div>
            <strong>
              {isLoading
                ? 'Loading incident data'
                : useDemoDataset
                  ? 'DEMO / SAMPLE DATA'
                  : 'Backend data unavailable'}
            </strong>
            <span>
              {isLoading
                ? 'Requesting persisted records from the backend API.'
                : useDemoDataset
                  ? 'Showing clearly labelled illustrative sample data because Demo Mode is enabled and no persisted records exist yet. Uploading a real video switches automatically to live backend records.'
                  : live.error || 'Could not load persisted records from the backend API.'}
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
      )}

      <div className="dashboard-heading">
        <div>
          <span className="eyebrow">SITE OPERATIONS</span>
          <h1>Overview</h1>
          <p>Persisted safety activity and video processing status</p>
        </div>
        <div className="dashboard-controls">
          <label className="range-filter" htmlFor="overview-date-range">
            <span>DATE RANGE</span>
            <select
              id="overview-date-range"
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
              ? 'Checking backend feed…'
              : `Analytics filtered · last ${rangeDays} days`}
          </span>
        </div>
      </div>

      <section
        className="metrics-grid"
        aria-label={isLoading ? 'Loading safety metrics' : 'Safety overview metrics'}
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

      <section className="panel operations-panel" aria-labelledby="recent-jobs-title">
          <div className="panel-heading">
          <div>
            <span className="section-kicker">{useDemoDataset ? 'DEMO / SAMPLE PROCESSING' : 'PROCESSING PIPELINE'}</span>
            <h2 id="recent-jobs-title">Recent processing jobs</h2>
            <p className="panel-description">
              {useDemoDataset
                ? `${demoProcessedVideos.length} illustrative sample videos (read-only DEMO records)`
                : videosState.status === 'ready'
                  ? `${videosState.total} uploaded video${videosState.total === 1 ? '' : 's'} · ${jobCounts.completed} completed · ${jobCounts.processing} processing · ${jobCounts.failed} failed`
                  : videosState.status === 'loading'
                    ? 'Loading processing jobs from the backend API…'
                    : 'Unable to load processing jobs from the backend API.'}
            </p>
          </div>
          <span className={`demo-chip${useDemoDataset || videosState.status !== 'ready' ? ' demo-chip-loading' : ''}`}>
            {useDemoDataset ? 'DEMO DATA' : videosState.status === 'ready' ? 'LIVE' : videosState.status === 'loading' ? 'LOADING' : 'ERROR'}
          </span>
        </div>

        <div className="incident-table-wrap" role="region" tabIndex={0} aria-label="Recent processing jobs table">
          <table className="incident-table">
            <thead>
              <tr>
                <th scope="col">Video</th>
                <th scope="col">Site</th>
                <th scope="col">Job status</th>
                <th scope="col">Progress</th>
                <th scope="col">Incidents</th>
                <th scope="col">Coverage</th>
              </tr>
            </thead>
            <tbody>
              {videosState.status === 'loading' && (
                <tr>
                  <td className="incident-location" colSpan={6} role="status">
                    Loading processing jobs…
                  </td>
                </tr>
              )}
              {!useDemoDataset && videosState.status === 'ready' && recentJobs.length === 0 && (
                <tr>
                  <td className="incident-location" colSpan={6}>
                    No videos have been uploaded yet.
                  </td>
                </tr>
              )}
              {useDemoDataset && demoProcessedVideos.map((sample) => (
                <tr key={sample.job_id}>
                  <td>
                    <span className="incident-event">{sample.source_filename}</span>
                    <span className="incident-id">{sample.job_id}</span>
                  </td>
                  <td className="incident-location">{sample.site_name}</td>
                  <td className="incident-location">DEMO · {sample.status}</td>
                  <td className="incident-location">100%</td>
                  <td className="incident-location">{sample.confirmed_incident_count}</td>
                  <td className="incident-location">Illustrative</td>
                </tr>
              ))}
              {!useDemoDataset && videosState.status === 'ready' && recentJobs.map((video) => (
                <tr key={video.video_id}>
                  <td>
                    <span className="incident-event">{video.source_filename}</span>
                    <span className="incident-id">{video.latest_job?.job_id ?? video.video_id}</span>
                  </td>
                  <td className="incident-location">{video.site_name ?? 'Not available'}</td>
                  <td className="incident-location">{video.latest_job?.status ?? 'PENDING'}</td>
                  <td className="incident-location">
                    {video.latest_job?.progress_pct !== null && video.latest_job?.progress_pct !== undefined
                      ? `${video.latest_job.progress_pct}%`
                      : '—'}
                  </td>
                  <td className="incident-location">{video.confirmed_incident_count ?? 0}</td>
                  <td className="incident-location">
                    {video.latest_job?.coverage_verified ? 'Verified' : 'Withheld'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {videosState.total > 100 && (
          <p className="table-footnote">
            Job status totals reflect the 100 most recently uploaded videos.
          </p>
        )}
      </section>

      <div className="dashboard-content-grid">
        <IncidentList
          detail={incidentDetail}
          detailError={detailError}
          detailLoading={detailLoading}
          incidents={incidents}
          mode={useDemoDataset ? 'demo' : live.mode}
          onRetryDetail={handleRetryIncidentDetail}
          onSelectIncident={!useDemoDataset && isLive ? handleSelectIncident : undefined}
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
            ? 'Connecting to backend'
            : isLive
              ? 'Connected workspace'
              : 'Backend unavailable'}
        </span>
        <span>
          {isLoading
            ? 'Requesting persisted records…'
            : isLive
              ? 'Persisted records via FastAPI · site/workforce totals: Not available'
              : 'Could not reach backend API'}
        </span>
      </footer>
    </div>
  )
}

export default DashboardPage
