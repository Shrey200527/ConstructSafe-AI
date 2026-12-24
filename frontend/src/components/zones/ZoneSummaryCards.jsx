import MetricCard from '../dashboard/MetricCard.jsx'

function ZoneSummaryCards({ zones = [], total = null, status = 'unavailable' }) {
  const isReady = status === 'ready'
  const activeCount = isReady ? zones.filter((z) => z.is_active).length : null
  const inactiveCount = isReady ? zones.filter((z) => !z.is_active).length : null
  const criticalCount = isReady ? zones.filter((z) => z.criticality === 'CRITICAL').length : null
  const contextLabel = isReady
    ? 'Live backend count'
    : status === 'loading'
      ? 'Loading…'
      : status === 'error'
        ? 'Unavailable'
        : 'Awaiting Zone API'

  const cards = [
    {
      label: 'Total Zones',
      value: isReady && Number.isFinite(total) ? String(total) : '—',
      context: isReady ? 'Configured records' : contextLabel,
      icon: 'zones',
      tone: 'slate',
    },
    {
      label: 'Active Zones',
      value: isReady ? String(activeCount) : '—',
      context: isReady ? 'On current page' : contextLabel,
      icon: 'shield',
      tone: 'green',
    },
    {
      label: 'Inactive Zones',
      value: isReady ? String(inactiveCount) : '—',
      context: isReady ? 'On current page' : contextLabel,
      icon: 'clock',
      tone: 'blue',
    },
    {
      label: 'Critical Zones',
      value: isReady ? String(criticalCount) : '—',
      context: isReady ? 'On current page' : contextLabel,
      icon: 'warning',
      tone: 'orange',
    },
  ]

  return (
    <section
      aria-label={isReady ? 'Zone summary metrics' : 'Zone summary metrics awaiting backend integration'}
      className="metrics-grid"
    >
      {cards.map((card) => (
        <MetricCard key={card.label} {...card} />
      ))}
    </section>
  )
}

export default ZoneSummaryCards
