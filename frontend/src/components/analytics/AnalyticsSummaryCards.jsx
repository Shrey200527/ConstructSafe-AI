import MetricCard from '../dashboard/MetricCard.jsx'

function formatScoreMetric(summary, status) {
  if (status === 'loading') {
    return { value: '—', context: 'Loading from analytics API…' }
  }
  if (status !== 'ready' || !summary) {
    return { value: '—', context: 'Awaiting analytics API' }
  }
  if (
    summary.coverage_status === 'INSUFFICIENT_COVERAGE'
    || !Number.isFinite(summary.latest_safety_score)
  ) {
    return { value: 'Withheld', context: 'INSUFFICIENT_COVERAGE · not scored as zero' }
  }
  return {
    value: `${summary.latest_safety_score.toFixed(1)}`,
    context: 'Calculated safety score (0–100)',
  }
}

function AnalyticsSummaryCards({ summary = null, status = 'unavailable', isDemo = false }) {
  const scoreDisplay = formatScoreMetric(summary, status)
  const isReady = status === 'ready' && summary !== null
  const isLoading = status === 'loading'
  const fallbackContext = isLoading ? 'Loading from analytics API…' : 'Awaiting analytics API'

  const metrics = [
    {
      label: 'Overall Safety Score',
      value: scoreDisplay.value,
      context: isDemo ? 'Safety score (0–100)' : scoreDisplay.context,
      icon: 'shield',
      tone: 'teal',
    },
    {
      label: 'Confirmed Incidents',
      value: isReady && typeof summary.confirmed_incident_count === 'number'
        ? String(summary.confirmed_incident_count)
        : '—',
      context: isDemo
        ? 'Confirmed incidents'
        : isReady
          ? 'Confirmed only · excludes raw detections'
          : fallbackContext,
      icon: 'warning',
      tone: 'amber',
    },
    {
      label: 'High-Risk Zones',
      value: isReady && typeof summary.high_risk_zone_count === 'number'
        ? String(summary.high_risk_zone_count)
        : '—',
      context: isDemo
        ? 'Recurring risk assessments'
        : isReady
          ? 'Coverage-verified HIGH risk assessments'
          : fallbackContext,
      icon: 'zones',
      tone: 'rose',
    },
    {
      label: 'Safety Assessments',
      value: isReady && typeof summary.assessment_count === 'number'
        ? String(summary.assessment_count)
        : '—',
      context: isDemo
        ? 'Score & risk snapshots'
        : isReady
          ? 'Persisted score & risk snapshots'
          : fallbackContext,
      icon: 'analytics',
      tone: 'slate',
    },
  ]

  return (
    <section
      aria-busy={isLoading || undefined}
      aria-label="Safety analytics summary metrics"
      className="metrics-grid"
    >
      {metrics.map((metric) => (
        <MetricCard key={metric.label} {...metric} />
      ))}
    </section>
  )
}

export default AnalyticsSummaryCards
