export const REPORT_TYPES = Object.freeze([
  {
    value: 'SAFETY_SUMMARY',
    label: 'Construction Safety Summary',
    description: 'Cross-site summary of confirmed incidents and coverage-verified safety scores.',
  },
  {
    value: 'INCIDENT_ANALYSIS',
    label: 'Incident Analysis Report',
    description: 'Confirmed incident breakdown by severity, event type, status, and zone.',
  },
  {
    value: 'ZONE_RISK_ASSESSMENT',
    label: 'Zone Risk Assessment',
    description: 'Rule-based recurring risk snapshot per configured zone (withholds INSUFFICIENT_DATA).',
  },
  {
    value: 'VIDEO_PROCESSING',
    label: 'Video Processing Report',
    description: 'Processing job outcome summary, coverage verification status, and linked counts.',
  },
])
