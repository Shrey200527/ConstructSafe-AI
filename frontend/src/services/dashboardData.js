// Every value in this module is illustrative UI content, not a backend or AI result.
export const DEMO_DATA_AS_OF = '2026-12-23'

const millisecondsPerDay = 24 * 60 * 60 * 1000
const asOfTimestamp = Date.parse(`${DEMO_DATA_AS_OF}T00:00:00Z`)

function dateDaysAgo(daysAgo) {
  return new Date(asOfTimestamp - daysAgo * millisecondsPerDay)
    .toISOString()
    .slice(0, 10)
}

const demoTrend = Array.from({ length: 90 }, (_, index) => {
  const daysAgo = 89 - index
  const variation = [0.2, -0.7, 0.6, 1.1, -0.4, 0.3, -0.9, 0.8, -0.2, 0.5][index % 10]

  return {
    date: dateDaysAgo(daysAgo),
    compliance: Number((87.6 + (index / 89) * 7.2 + variation).toFixed(1)),
  }
})

export const demoIncidents = [
  { id: 'DEMO-1042', date: '2026-12-23', time: '10:42 AM', event: 'PPE not detected', location: 'North access', severity: 'Critical', priority: 'Immediate', status: 'Under review' },
  { id: 'DEMO-1041', date: '2026-12-22', time: '10:18 AM', event: 'Restricted zone entry', location: 'Crane perimeter', severity: 'High', priority: 'High', status: 'Escalated' },
  { id: 'DEMO-1040', date: '2026-12-21', time: '09:56 AM', event: 'Worker proximity', location: 'Loading bay', severity: 'Medium', priority: 'Standard', status: 'Needs review' },
  { id: 'DEMO-1039', date: '2026-12-19', time: '09:31 AM', event: 'PPE not detected', location: 'East scaffold', severity: 'Low', priority: 'Low', status: 'Resolved' },
  { id: 'DEMO-1038', date: '2026-12-14', time: '02:06 PM', event: 'Fall protection gap', location: 'Level 4 edge', severity: 'Critical', priority: 'Immediate', status: 'Investigating' },
  { id: 'DEMO-1037', date: '2026-12-08', time: '11:24 AM', event: 'Restricted zone entry', location: 'Material lift', severity: 'High', priority: 'High', status: 'Resolved' },
  { id: 'DEMO-1036', date: '2026-11-29', time: '08:52 AM', event: 'Worker proximity', location: 'Loading bay', severity: 'Medium', priority: 'Standard', status: 'Under review' },
  { id: 'DEMO-1035', date: '2026-11-20', time: '01:17 PM', event: 'PPE not detected', location: 'South access', severity: 'Low', priority: 'Low', status: 'Resolved' },
  { id: 'DEMO-1034', date: '2026-11-10', time: '09:08 AM', event: 'Equipment proximity', location: 'Tower crane', severity: 'High', priority: 'High', status: 'Needs review' },
  { id: 'DEMO-1033', date: '2026-10-28', time: '03:42 PM', event: 'PPE not detected', location: 'West scaffold', severity: 'Medium', priority: 'Standard', status: 'Resolved' },
  { id: 'DEMO-1032', date: '2026-10-12', time: '10:03 AM', event: 'Fall protection gap', location: 'Level 2 edge', severity: 'Critical', priority: 'Immediate', status: 'Escalated' },
  { id: 'DEMO-1031', date: '2026-09-29', time: '07:46 AM', event: 'Restricted zone entry', location: 'Vehicle route', severity: 'Low', priority: 'Low', status: 'Resolved' },
].map((incident) => ({
  ...incident,
  severityTone: incident.severity.toLowerCase(),
  priorityTone: incident.priority.toLowerCase().replace(' ', '-'),
  statusTone: incident.status.toLowerCase().replaceAll(' ', '-'),
}))

export const demoSiteOperations = {
  siteName: 'North Ridge Tower',
  phase: 'Structural works',
  shift: 'Day shift · 07:00–17:00',
  workAreas: 6,
  safetyZones: 8,
  workCrews: 14,
}

const severityLevels = ['Critical', 'High', 'Medium', 'Low']

function formatDemoDate(date) {
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(`${date}T00:00:00Z`))
}

export function getDemoDashboardData(rangeDays = 30) {
  const days = [7, 30, 90].includes(Number(rangeDays)) ? Number(rangeDays) : 30
  const startDate = dateDaysAgo(days - 1)
  const incidents = demoIncidents.filter(
    (incident) => incident.date >= startDate && incident.date <= DEMO_DATA_AS_OF,
  )
  const trend = demoTrend.filter(
    (point) => point.date >= startDate && point.date <= DEMO_DATA_AS_OF,
  )
  const averageCompliance = trend.length
    ? trend.reduce((total, point) => total + point.compliance, 0) / trend.length
    : 0
  const severityDistribution = severityLevels.map((severity) => ({
    severity,
    count: incidents.filter((incident) => incident.severity === severity).length,
    tone: severity.toLowerCase(),
  }))

  return {
    rangeDays: days,
    rangeLabel: `${formatDemoDate(startDate)} – ${formatDemoDate(DEMO_DATA_AS_OF)}`,
    incidents,
    trend,
    severityDistribution,
    metrics: [
      {
        label: 'Sample sites',
        value: '03',
        context: 'Illustrative workspace total',
        icon: 'people',
        tone: 'slate',
      },
      {
        label: 'Incidents in range',
        value: String(incidents.length).padStart(2, '0'),
        context: `DEMO · past ${days} days`,
        icon: 'warning',
        tone: 'orange',
      },
      {
        label: 'Avg. PPE compliance',
        value: `${averageCompliance.toFixed(1)}%`,
        context: `DEMO · past ${days} days`,
        icon: 'shield',
        tone: 'green',
      },
      {
        label: 'Avg. response time',
        value: '04:32',
        context: 'Illustrative sample value',
        icon: 'clock',
        tone: 'blue',
      },
    ],
  }
}

export function getDemoAnalyticsData() {
  const eventTypeCounts = {}
  const zoneCounts = {}
  for (const inc of demoIncidents) {
    const key = inc.event.toUpperCase().replaceAll(' ', '_')
    eventTypeCounts[key] = (eventTypeCounts[key] ?? 0) + 1
    zoneCounts[inc.location] = (zoneCounts[inc.location] ?? 0) + 1
  }

  const incidentByDate = {}
  for (const inc of demoIncidents) {
    incidentByDate[inc.date] = (incidentByDate[inc.date] ?? 0) + 1
  }

  const incidentSeries = Object.keys(incidentByDate)
    .sort()
    .map((date) => ({ bucket: date, value: incidentByDate[date], count: incidentByDate[date] }))

  const safetyScoreSeries = demoTrend.slice(-14).map((point) => ({
    bucket: point.date,
    value: point.compliance,
    count: 1,
  }))

  const averageScore = safetyScoreSeries.length
    ? Number(
      (safetyScoreSeries.reduce((sum, p) => sum + p.value, 0) / safetyScoreSeries.length).toFixed(1),
    )
    : null

  const zones = Object.entries(zoneCounts)
    .sort((a, b) => b[1] - a[1])
    .map(([location, count]) => ({
      zone_id: `DEMO_${location.toUpperCase().replaceAll(' ', '_')}`,
      name: location,
      incident_count: count,
      safety_score: Math.max(60, Number((96 - count * 7.5).toFixed(1))),
      safety_score_status: 'DEMO_SAMPLE',
      risk_level: count >= 2 ? 'HIGH' : 'MEDIUM',
      risk_score: Number((count * 2.5).toFixed(1)),
      coverage_verified: false,
    }))

  return {
    summary: {
      confirmed_incident_count: demoIncidents.length,
      event_type_counts: eventTypeCounts,
      latest_safety_score: safetyScoreSeries[safetyScoreSeries.length - 1]?.value ?? null,
      average_verified_safety_score: averageScore,
      coverage_status: 'DEMO_SAMPLE',
      high_risk_zone_count: zones.filter((z) => z.risk_level === 'HIGH').length,
      assessment_count: safetyScoreSeries.length + zones.length,
      ppe_compliance_available: false,
    },
    trends: {
      bucket: 'day',
      incident_series: incidentSeries,
      safety_score_series: safetyScoreSeries,
    },
    zones,
    coverage: {
      total_jobs: 12,
      completed_jobs: 12,
      verified_score_count: 0,
      insufficient_coverage_score_count: 0,
      verified_risk_count: 0,
      insufficient_data_risk_count: 0,
      safety_score_status: 'DEMO / SAMPLE DATA',
      risk_status: 'DEMO / SAMPLE DATA',
      ppe_compliance_available: false,
    },
  }
}

export const demoReports = [
  {
    id: 'DEMO-RPT-001',
    report_id: 'DEMO-RPT-001',
    title: 'DEMO · Construction Safety Summary (Sample)',
    report_type: 'SAFETY_SUMMARY',
    output_format: 'PDF',
    scope_label: 'DEMO · North Ridge Tower',
    created_at: `${DEMO_DATA_AS_OF}T12:00:00Z`,
    status: 'DEMO',
    download_url: null,
  },
  {
    id: 'DEMO-RPT-002',
    report_id: 'DEMO-RPT-002',
    title: 'DEMO · Incident Analysis Export (Sample)',
    report_type: 'INCIDENT_ANALYSIS',
    output_format: 'CSV',
    scope_label: 'DEMO · Past 90 days',
    created_at: `${DEMO_DATA_AS_OF}T11:30:00Z`,
    status: 'DEMO',
    download_url: null,
  },
]