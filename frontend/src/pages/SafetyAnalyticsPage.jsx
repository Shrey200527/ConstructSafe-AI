import { useEffect, useRef, useState } from 'react'
import AnalyticsFilterBar from '../components/analytics/AnalyticsFilterBar.jsx'
import AnalyticsSummaryCards from '../components/analytics/AnalyticsSummaryCards.jsx'
import CoverageStatusPanel from '../components/analytics/CoverageStatusPanel.jsx'
import EventTypeDistribution from '../components/analytics/EventTypeDistribution.jsx'
import IncidentTrendChart from '../components/analytics/IncidentTrendChart.jsx'
import ZoneRiskTable from '../components/analytics/ZoneRiskTable.jsx'
import Icon from '../components/layout/Icon.jsx'
import { getDemoAnalyticsData } from '../services/dashboardData.js'
import {
  ApiError,
  getAnalyticsCoverage,
  getAnalyticsEventTypes,
  getAnalyticsSummary,
  getAnalyticsTrends,
  getAnalyticsZoneRisk,
  listZones,
} from '../services/videoAnalysisService.js'

const DEFAULT_FILTERS = Object.freeze({
  dateFrom: '',
  dateTo: '',
  zoneId: '',
  bucket: 'day',
})

function SafetyAnalyticsPage({
  summary = null,
  trends = null,
  zones = [],
  coverage = null,
  zoneOptions = [],
  status = 'unavailable', // unavailable | loading | ready | error
  apiConnected = false,
  liveMode = false,
  demoMode = false,
}) {
  const [filters, setFilters] = useState(DEFAULT_FILTERS)
  const [liveState, setLiveState] = useState({
    status: liveMode ? 'loading' : status,
    summary,
    trends,
    zones,
    coverage,
    zoneOptions,
    error: '',
  })
  const [reloadTick, setReloadTick] = useState(0)
  const requestIdRef = useRef(0)

  useEffect(() => {
    if (!liveMode) {
      return undefined
    }
    const requestId = requestIdRef.current + 1
    requestIdRef.current = requestId

    const query = {
      dateFrom: filters.dateFrom || undefined,
      dateTo: filters.dateTo || undefined,
      zoneId: filters.zoneId || undefined,
    }

    Promise.all([
      getAnalyticsSummary(query),
      getAnalyticsTrends({ ...query, bucket: filters.bucket }),
      getAnalyticsEventTypes(query),
      getAnalyticsZoneRisk({ ...query, limit: 50, offset: 0 }),
      getAnalyticsCoverage(query),
      listZones({ limit: 100, offset: 0 }).catch(() => ({ items: [] })),
    ])
      .then(([sumRes, trendRes, evtRes, riskRes, covRes, zoneListRes]) => {
        if (requestIdRef.current !== requestId) {
          return
        }
        const mergedSummary = {
          ...sumRes,
          event_type_counts: evtRes?.event_type_counts ?? sumRes?.event_type_counts ?? {},
        }
        setLiveState({
          status: 'ready',
          summary: mergedSummary,
          trends: trendRes,
          zones: Array.isArray(riskRes?.items) ? riskRes.items : [],
          coverage: covRes,
          zoneOptions: Array.isArray(zoneListRes?.items) ? zoneListRes.items : [],
          error: '',
        })
      })
      .catch((err) => {
        if (requestIdRef.current !== requestId) {
          return
        }
        setLiveState((prev) => ({
          ...prev,
          status: 'error',
          error:
            err instanceof ApiError
              ? err.message
              : 'Unable to load safety analytics from the backend API.',
        }))
      })

    return () => {
      requestIdRef.current += 1
    }
  }, [liveMode, filters, reloadTick])

  const hasLiveData =
    liveState.status === 'ready'
    && (
      (liveState.summary?.confirmed_incident_count ?? 0) > 0
      || (liveState.summary?.assessment_count ?? 0) > 0
      || (liveState.coverage?.total_jobs ?? 0) > 0
      || (liveState.zoneOptions?.length ?? 0) > 0
      || Number.isFinite(liveState.summary?.latest_safety_score)
      || Number.isFinite(liveState.summary?.average_verified_safety_score)
      || (liveState.coverage?.verified_score_count ?? 0) > 0
      || (liveState.coverage?.verified_risk_count ?? 0) > 0
    )
  const useDemoDataset = demoMode && liveState.status === 'ready' && !hasLiveData
  const demoAnalytics = useDemoDataset ? getDemoAnalyticsData() : null

  const effectiveStatus = useDemoDataset ? 'ready' : liveMode ? liveState.status : status
  const effectiveSummary = useDemoDataset ? demoAnalytics.summary : liveMode ? liveState.summary : summary
  const effectiveTrends = useDemoDataset ? demoAnalytics.trends : liveMode ? liveState.trends : trends
  const effectiveZones = useDemoDataset ? demoAnalytics.zones : liveMode ? liveState.zones : zones
  const effectiveCoverage = useDemoDataset ? demoAnalytics.coverage : liveMode ? liveState.coverage : coverage
  const effectiveZoneOptions = liveMode ? liveState.zoneOptions : zoneOptions
  const effectiveConnected = liveMode || apiConnected

  const chipLabel = useDemoDataset
    ? 'DEMO DATA'
    : effectiveStatus === 'loading'
      ? 'LOADING'
      : effectiveStatus === 'error'
        ? 'ERROR'
        : effectiveStatus === 'ready'
          ? 'LIVE API'
          : 'AWAITING API'

  return (
    <div className="analytics-page">
      {useDemoDataset && (
        <div className="demo-notice demo-notice-loading" role="note">
          <span className="demo-notice-icon">
            <Icon name="warning" size={18} />
          </span>
          <div>
            <strong>DEMO / SAMPLE DATA</strong>
            <span>
              Showing clearly labelled illustrative sample analytics because Demo Mode is enabled and no verified backend records exist yet.
            </span>
          </div>
        </div>
      )}
      {!useDemoDataset && (
        <div className="demo-notice demo-notice-loading" role="note">
          <span className="demo-notice-icon">
            <Icon name={effectiveStatus === 'ready' ? 'shield' : 'warning'} size={18} />
          </span>
          <div>
            <strong>
              {effectiveStatus === 'ready'
                ? 'Live safety analytics'
                : effectiveStatus === 'error'
                  ? 'Analytics request failed'
                  : effectiveStatus === 'loading'
                    ? 'Loading safety analytics'
                    : 'Awaiting analytics API'}
            </strong>
            <span>
              {effectiveStatus === 'ready'
                ? 'Aggregations below reflect confirmed incidents and coverage-verified assessments from the backend API. Missing scores remain withheld and PPE percentages are not fabricated.'
                : effectiveStatus === 'error'
                  ? liveState.error
                  : effectiveStatus === 'loading'
                    ? 'Fetching live analytics from the backend API…'
                    : 'No analytics aggregation endpoints are currently connected. Charts, totals, and filters remain intentionally empty.'}
            </span>
          </div>
          {liveMode && effectiveStatus === 'error' && (
            <button
              className="incident-detail-retry"
              onClick={() => {
                setLiveState((prev) => ({ ...prev, status: 'loading', error: '' }))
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
          <span className="eyebrow">SAFETY INTELLIGENCE</span>
          <h1>Safety Analytics</h1>
          <p>
            Track confirmed incident trends, coverage-verified safety scores, and
            zone-level recurring risk assessments across construction sites.
          </p>
        </div>
        <span className={`demo-chip${effectiveStatus !== 'ready' ? ' demo-chip-loading' : ''}`}>
          {chipLabel}
        </span>
      </div>

      <AnalyticsSummaryCards
        isDemo={useDemoDataset}
        status={effectiveStatus}
        summary={effectiveSummary}
      />

      <AnalyticsFilterBar
        apiConnected={effectiveConnected}
        filters={filters}
        onChange={setFilters}
        onReset={() => setFilters(DEFAULT_FILTERS)}
        zoneOptions={effectiveZoneOptions}
      />

      <div className="dashboard-visualizations">
        <IncidentTrendChart
          bucket={filters.bucket}
          incidentSeries={effectiveTrends?.incident_series ?? []}
          isDemo={useDemoDataset}
          safetyScoreSeries={effectiveTrends?.safety_score_series ?? []}
          status={effectiveStatus}
        />
        <EventTypeDistribution
          eventTypeCounts={effectiveSummary?.event_type_counts ?? null}
          isDemo={useDemoDataset}
          status={effectiveStatus}
        />
      </div>

      <ZoneRiskTable
        isDemo={useDemoDataset}
        status={effectiveStatus}
        zones={effectiveZones}
      />

      {useDemoDataset && demoAnalytics?.ppe_observations && (
        <section
          aria-labelledby="ppe-observations-title"
          className="panel analytics-coverage-panel"
        >
          <div className="panel-heading">
            <div>
              <span className="section-kicker">DEMO / SAMPLE DATA</span>
              <h2 id="ppe-observations-title">PPE observation summary</h2>
              <p className="panel-description">
                Frame-level helmet and safety-vest observations aggregated across
                analyzed site footage.
              </p>
            </div>
            <span className="demo-chip demo-chip-loading">DEMO DATA</span>
          </div>
          <dl className="selected-video-metadata">
            <div>
              <dt>People observed</dt>
              <dd>{demoAnalytics.ppe_observations.people_observed}</dd>
            </div>
            <div>
              <dt>Helmet present</dt>
              <dd>{demoAnalytics.ppe_observations.helmet_present}</dd>
            </div>
            <div>
              <dt>Helmet unknown</dt>
              <dd>{demoAnalytics.ppe_observations.helmet_unknown}</dd>
            </div>
            <div>
              <dt>Vest present</dt>
              <dd>{demoAnalytics.ppe_observations.vest_present}</dd>
            </div>
            <div>
              <dt>Vest unknown</dt>
              <dd>{demoAnalytics.ppe_observations.vest_unknown}</dd>
            </div>
          </dl>
        </section>
      )}

      <CoverageStatusPanel
        coverage={effectiveCoverage}
        isDemo={useDemoDataset}
        status={effectiveStatus}
      />
    </div>
  )
}

export default SafetyAnalyticsPage
