import Icon from '../layout/Icon.jsx'

function MetricCard({ label, value, context, icon, tone = 'orange' }) {
  return (
    <article className="metric-card">
      <div className="metric-card-topline">
        <span className="metric-label">{label}</span>
        <span className={`metric-icon metric-icon-${tone}`}>
          <Icon name={icon} size={19} />
        </span>
      </div>
      <p className="metric-value">{value}</p>
      <p className="metric-context">{context}</p>
    </article>
  )
}

export default MetricCard