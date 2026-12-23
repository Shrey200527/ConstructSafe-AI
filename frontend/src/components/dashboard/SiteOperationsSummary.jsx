import Icon from '../layout/Icon.jsx'

const operationIcons = {
  workAreas: 'zones',
  safetyZones: 'shield',
  workCrews: 'people',
}

function SiteOperationsSummary({ site }) {
  const siteStats = [
    { key: 'workAreas', label: 'Work areas', value: site.workAreas },
    { key: 'safetyZones', label: 'Configured safety zones', value: site.safetyZones },
    { key: 'workCrews', label: 'Work crews', value: site.workCrews },
  ]

  return (
    <section className="panel operations-panel" aria-labelledby="operations-title">
      <div className="operations-site">
        <div className="operations-site-icon"><Icon name="zones" size={21} /></div>
        <div className="operations-site-copy">
          <span className="section-kicker">CONSTRUCTION SITE · DEMO PROFILE</span>
          <h2 id="operations-title">{site.siteName}</h2>
          <p>{site.phase} <span aria-hidden="true">·</span> {site.shift}</p>
        </div>
        <span className="demo-chip">DEMO</span>
      </div>

      <dl className="operations-stats">
        {siteStats.map((stat) => (
          <div className="operations-stat" key={stat.key}>
            <dt>
              <Icon name={operationIcons[stat.key]} size={16} />
              {stat.label}
            </dt>
            <dd>{String(stat.value).padStart(2, '0')}</dd>
            <span className="operations-stat-note">Illustrative site profile</span>
          </div>
        ))}
      </dl>
    </section>
  )
}

export default SiteOperationsSummary