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
  { id: 'INC-1042', date: '2026-12-23', time: '10:42 AM', event: 'PPE not detected', location: 'North access', severity: 'Critical', priority: 'Immediate', status: 'Under review' },
  { id: 'INC-1041', date: '2026-12-22', time: '10:18 AM', event: 'Restricted zone entry', location: 'Crane perimeter', severity: 'High', priority: 'High', status: 'Escalated' },
  { id: 'INC-1040', date: '2026-12-21', time: '09:56 AM', event: 'Worker proximity', location: 'Loading bay', severity: 'Medium', priority: 'Standard', status: 'Needs review' },
  { id: 'INC-1039', date: '2026-12-19', time: '09:31 AM', event: 'PPE not detected', location: 'East scaffold', severity: 'Low', priority: 'Low', status: 'Resolved' },
  { id: 'INC-1038', date: '2026-12-14', time: '02:06 PM', event: 'Fall protection gap', location: 'Level 4 edge', severity: 'Critical', priority: 'Immediate', status: 'Investigating' },
  { id: 'INC-1037', date: '2026-12-08', time: '11:24 AM', event: 'Restricted zone entry', location: 'Material lift', severity: 'High', priority: 'High', status: 'Resolved' },
  { id: 'INC-1036', date: '2026-11-29', time: '08:52 AM', event: 'Worker proximity', location: 'Loading bay', severity: 'Medium', priority: 'Standard', status: 'Under review' },
  { id: 'INC-1035', date: '2026-11-20', time: '01:17 PM', event: 'PPE not detected', location: 'South access', severity: 'Low', priority: 'Low', status: 'Resolved' },
  { id: 'INC-1034', date: '2026-11-10', time: '09:08 AM', event: 'Equipment proximity', location: 'Tower crane', severity: 'High', priority: 'High', status: 'Needs review' },
  { id: 'INC-1033', date: '2026-10-28', time: '03:42 PM', event: 'PPE not detected', location: 'West scaffold', severity: 'Medium', priority: 'Standard', status: 'Resolved' },
  { id: 'INC-1032', date: '2026-10-12', time: '10:03 AM', event: 'Fall protection gap', location: 'Level 2 edge', severity: 'Critical', priority: 'Immediate', status: 'Escalated' },
  { id: 'INC-1031', date: '2026-09-29', time: '07:46 AM', event: 'Restricted zone entry', location: 'Vehicle route', severity: 'Low', priority: 'Low', status: 'Resolved' },
].map((incident) => ({
  ...incident,
  severityTone: incident.severity.toLowerCase(),
  priorityTone: incident.priority.toLowerCase().replace(' ', '-'),
  statusTone: incident.status.toLowerCase().replaceAll(' ', '-'),
}))

export const demoZones = [
  {
    id: 'ZONE_PK_1',
    zone_id: 'NORTH_ACCESS',
    name: 'North access',
    zone_type: 'ENTRY_CORRIDOR',
    criticality: 'CRITICAL',
    site_name: 'North Ridge Tower',
    is_active: true,
    isDemo: true,
    polygon: [[0.08, 0.14], [0.34, 0.14], [0.34, 0.42], [0.08, 0.42]],
  },
  {
    id: 'ZONE_PK_2',
    zone_id: 'CRANE_PERIMETER',
    name: 'Crane perimeter',
    zone_type: 'RESTRICTED_SWING',
    criticality: 'CRITICAL',
    site_name: 'North Ridge Tower',
    is_active: true,
    isDemo: true,
    polygon: [[0.42, 0.12], [0.76, 0.12], [0.76, 0.48], [0.42, 0.48]],
  },
  {
    id: 'ZONE_PK_3',
    zone_id: 'LOADING_BAY',
    name: 'Loading bay',
    zone_type: 'MATERIAL_HANDLING',
    criticality: 'HIGH',
    site_name: 'North Ridge Tower',
    is_active: true,
    isDemo: true,
    polygon: [[0.10, 0.56], [0.40, 0.56], [0.40, 0.88], [0.10, 0.88]],
  },
  {
    id: 'ZONE_PK_4',
    zone_id: 'LEVEL4_EDGE',
    name: 'Level 4 edge',
    zone_type: 'FALL_HAZARD',
    criticality: 'HIGH',
    site_name: 'North Ridge Tower',
    is_active: true,
    isDemo: true,
    polygon: [[0.50, 0.56], [0.84, 0.56], [0.84, 0.78], [0.50, 0.78]],
  },
  {
    id: 'ZONE_PK_5',
    zone_id: 'MATERIAL_LIFT',
    name: 'Material lift',
    zone_type: 'HOIST_ZONE',
    criticality: 'HIGH',
    site_name: 'North Ridge Tower',
    is_active: true,
    isDemo: true,
    polygon: [[0.78, 0.16], [0.94, 0.16], [0.94, 0.46], [0.78, 0.46]],
  },
  {
    id: 'ZONE_PK_6',
    zone_id: 'EAST_SCAFFOLD',
    name: 'East scaffold',
    zone_type: 'WORK_AT_HEIGHT',
    criticality: 'MEDIUM',
    site_name: 'North Ridge Tower',
    is_active: true,
    isDemo: true,
    polygon: [[0.46, 0.80], [0.72, 0.80], [0.72, 0.94], [0.46, 0.94]],
  },
  {
    id: 'ZONE_PK_7',
    zone_id: 'WEST_SCAFFOLD',
    name: 'West scaffold',
    zone_type: 'WORK_AT_HEIGHT',
    criticality: 'MEDIUM',
    site_name: 'North Ridge Tower',
    is_active: true,
    isDemo: true,
    polygon: [[0.04, 0.44], [0.18, 0.44], [0.18, 0.54], [0.04, 0.54]],
  },
  {
    id: 'ZONE_PK_8',
    zone_id: 'VEHICLE_ROUTE_SOUTH',
    name: 'South vehicle route',
    zone_type: 'VEHICLE_PATH',
    criticality: 'LOW',
    site_name: 'North Ridge Tower',
    is_active: false,
    isDemo: true,
    polygon: [[0.74, 0.82], [0.96, 0.82], [0.96, 0.95], [0.74, 0.95]],
  },
]

export const demoProcessedVideos = [
  {
    job_id: 'JOB-2026-001',
    source_filename: 'north_access_morning.mp4',
    site_name: 'North Ridge Tower',
    status: 'COMPLETED',
    frames_processed: 180,
    confirmed_incident_count: 4,
    safety_score: 91.4,
    coverage_status: 'VERIFIED',
    ppe_observation_summary: {
      people_observed: 412,
      helmet_present: 382,
      helmet_unknown: 30,
      vest_present: 318,
      vest_unknown: 94,
    },
    isDemo: true,
  },
  {
    job_id: 'JOB-2026-002',
    source_filename: 'crane_perimeter_midday.mp4',
    site_name: 'North Ridge Tower',
    status: 'COMPLETED',
    frames_processed: 210,
    confirmed_incident_count: 5,
    safety_score: 88.6,
    coverage_status: 'VERIFIED',
    ppe_observation_summary: {
      people_observed: 504,
      helmet_present: 451,
      helmet_unknown: 53,
      vest_present: 389,
      vest_unknown: 115,
    },
    isDemo: true,
  },
  {
    job_id: 'JOB-2026-003',
    source_filename: 'loading_bay_afternoon.mp4',
    site_name: 'North Ridge Tower',
    status: 'COMPLETED',
    frames_processed: 150,
    confirmed_incident_count: 3,
    safety_score: 93.2,
    coverage_status: 'VERIFIED',
    ppe_observation_summary: {
      people_observed: 288,
      helmet_present: 271,
      helmet_unknown: 17,
      vest_present: 224,
      vest_unknown: 64,
    },
    isDemo: true,
  },
]

export const demoSiteOperations = {
  siteName: 'North Ridge Tower',
  phase: 'Structural works',
  shift: 'Day shift · 07:00–17:00',
  workAreas: 6,
  safetyZones: demoZones.length,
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
        label: 'Active sites',
        value: '03',
        context: 'Across workspace',
        icon: 'people',
        tone: 'slate',
      },
      {
        label: 'Incidents in range',
        value: String(incidents.length).padStart(2, '0'),
        context: `Past ${days} days`,
        icon: 'warning',
        tone: 'orange',
      },
      {
        label: 'Avg. PPE compliance',
        value: `${averageCompliance.toFixed(1)}%`,
        context: `Past ${days} days`,
        icon: 'shield',
        tone: 'green',
      },
      {
        label: 'Avg. response time',
        value: '04:32',
        context: 'Average resolution time',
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
      zone_id: location.toUpperCase().replaceAll(' ', '_'),
      name: location,
      incident_count: count,
      safety_score: Math.max(60, Number((96 - count * 7.5).toFixed(1))),
      safety_score_status: 'CALCULATED',
      risk_level: count >= 2 ? 'HIGH' : 'MEDIUM',
      risk_score: Number((count * 2.5).toFixed(1)),
      coverage_verified: true,
    }))

  const ppeTotals = demoProcessedVideos.reduce(
    (acc, video) => {
      const s = video.ppe_observation_summary
      return {
        people_observed: acc.people_observed + s.people_observed,
        helmet_present: acc.helmet_present + s.helmet_present,
        helmet_unknown: acc.helmet_unknown + s.helmet_unknown,
        vest_present: acc.vest_present + s.vest_present,
        vest_unknown: acc.vest_unknown + s.vest_unknown,
      }
    },
    { people_observed: 0, helmet_present: 0, helmet_unknown: 0, vest_present: 0, vest_unknown: 0 },
  )

  return {
    summary: {
      confirmed_incident_count: demoIncidents.length,
      event_type_counts: eventTypeCounts,
      latest_safety_score: safetyScoreSeries[safetyScoreSeries.length - 1]?.value ?? null,
      average_verified_safety_score: averageScore,
      coverage_status: 'CALCULATED',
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
    ppe_observations: ppeTotals,
    coverage: {
      total_jobs: demoProcessedVideos.length,
      completed_jobs: demoProcessedVideos.length,
      verified_score_count: safetyScoreSeries.length,
      insufficient_coverage_score_count: 0,
      verified_risk_count: zones.length,
      insufficient_data_risk_count: 0,
      safety_score_status: 'Scores calculated across all analyzed monitoring periods.',
      risk_status: 'Recurring zone risk assessments computed from confirmed incidents.',
      ppe_compliance_available: false,
    },
  }
}

export const demoReports = [
  {
    id: 'RPT-2026-001',
    report_id: 'RPT-2026-001',
    title: 'Construction Safety Summary',
    report_type: 'SAFETY_SUMMARY',
    output_format: 'PDF',
    scope_label: 'North Ridge Tower',
    created_at: `${DEMO_DATA_AS_OF}T12:00:00Z`,
    status: 'ARCHIVED',
    download_url: null,
  },
  {
    id: 'RPT-2026-002',
    report_id: 'RPT-2026-002',
    title: 'Incident Analysis Export',
    report_type: 'INCIDENT_ANALYSIS',
    output_format: 'CSV',
    scope_label: 'Past 90 days',
    created_at: `${DEMO_DATA_AS_OF}T11:30:00Z`,
    status: 'ARCHIVED',
    download_url: null,
  },
]