import { useEffect, useRef, useState } from 'react'
import Icon from '../components/layout/Icon.jsx'
import ReportConfigPanel from '../components/reports/ReportConfigPanel.jsx'
import ReportHistoryTable from '../components/reports/ReportHistoryTable.jsx'
import ReportTypesOverview from '../components/reports/ReportTypesOverview.jsx'
import { demoReports } from '../services/dashboardData.js'
import {
  ApiError,
  downloadReportFile,
  generateReport,
  listReports,
  listZones,
} from '../services/videoAnalysisService.js'

const DEFAULT_CONFIG = Object.freeze({
  reportType: 'SAFETY_SUMMARY',
  outputFormat: 'PDF',
  dateFrom: '',
  dateTo: '',
  siteName: '',
  zoneId: '',
  severity: '',
})

function ReportsPage({
  reports = [],
  siteOptions = [],
  zoneOptions = [],
  status = 'unavailable', // unavailable | loading | ready | error
  apiConnected = false,
  isGenerating = false,
  generateError = '',
  onGenerate,
  liveMode = false,
  demoMode = false,
  userRole = 'SAFETY_OFFICER',
}) {
  const canGenerate = userRole === 'ADMIN' || userRole === 'SAFETY_OFFICER'
  const [config, setConfig] = useState(DEFAULT_CONFIG)
  const [liveReports, setLiveReports] = useState(reports)
  const [liveZones, setLiveZones] = useState(zoneOptions)
  const [liveStatus, setLiveStatus] = useState(liveMode ? 'loading' : status)
  const [liveGenerating, setLiveGenerating] = useState(false)
  const [liveError, setLiveError] = useState('')
  const [downloadingId, setDownloadingId] = useState(null)
  const [reloadTick, setReloadTick] = useState(0)
  const requestIdRef = useRef(0)

  useEffect(() => {
    if (!liveMode) {
      return undefined
    }
    const requestId = requestIdRef.current + 1
    requestIdRef.current = requestId

    Promise.all([
      listReports({ limit: 50, offset: 0 }),
      listZones({ limit: 100, offset: 0 }).catch(() => ({ items: [] })),
    ])
      .then(([reportsRes, zonesRes]) => {
        if (requestIdRef.current !== requestId) {
          return
        }
        setLiveReports(Array.isArray(reportsRes?.items) ? reportsRes.items : [])
        setLiveZones(Array.isArray(zonesRes?.items) ? zonesRes.items : [])
        setLiveStatus('ready')
      })
      .catch((err) => {
        if (requestIdRef.current !== requestId) {
          return
        }
        setLiveStatus('error')
        setLiveError(
          err instanceof ApiError ? err.message : 'Unable to load report history.',
        )
      })

    return () => {
      requestIdRef.current += 1
    }
  }, [liveMode, reloadTick])

  async function handleLiveGenerate(cfg) {
    if (!canGenerate || liveGenerating) {
      return
    }
    setLiveGenerating(true)
    setLiveError('')
    try {
      await generateReport({
        report_type: cfg.reportType,
        output_format: cfg.outputFormat || 'PDF',
        date_from: cfg.dateFrom || null,
        date_to: cfg.dateTo || null,
        site_name: cfg.siteName?.trim() || null,
        zone_id: cfg.zoneId || null,
        severity: cfg.severity || null,
      })
      setLiveStatus('loading')
      setReloadTick((t) => t + 1)
    } catch (err) {
      setLiveError(err instanceof ApiError ? err.message : 'Failed to generate report.')
    } finally {
      setLiveGenerating(false)
    }
  }

  async function handleDownload(report) {
    const reportId = report.report_id ?? report.id
    if (!reportId || downloadingId) {
      return
    }
    setDownloadingId(reportId)
    setLiveError('')
    try {
      const { blob, filename } = await downloadReportFile(reportId)
      const objectUrl = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = objectUrl
      link.download = filename
      document.body.appendChild(link)
      link.click()
      link.remove()
      setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
    } catch (err) {
      setLiveError(err instanceof ApiError ? err.message : 'Failed to download report.')
    } finally {
      setDownloadingId(null)
    }
  }

  const showDemoReports = demoMode && liveStatus !== 'loading' && liveReports.length === 0
  const effectiveStatus = showDemoReports ? 'ready' : liveMode ? liveStatus : status
  const effectiveConnected = liveMode || apiConnected
  const effectiveReports = showDemoReports ? demoReports : liveMode ? liveReports : reports
  const effectiveZones = liveMode ? liveZones : zoneOptions
  const effectiveGenerating = liveMode ? liveGenerating : isGenerating
  const effectiveError = liveMode ? liveError : generateError

  const chipLabel = showDemoReports
    ? 'DEMO DATA'
    : effectiveStatus === 'loading'
      ? 'LOADING'
      : effectiveStatus === 'error'
        ? 'ERROR'
        : effectiveStatus === 'ready'
          ? 'LIVE API'
          : 'AWAITING API'

  return (
    <div className="reports-page">
      {showDemoReports && (
        <div className="demo-notice demo-notice-loading" role="note">
          <span className="demo-notice-icon">
            <Icon name="warning" size={18} />
          </span>
          <div>
            <strong>DEMO / SAMPLE DATA</strong>
            <span>
              Showing read-only illustrative report records because Demo Mode is enabled and no persisted reports exist yet.
            </span>
          </div>
        </div>
      )}
      {!showDemoReports && (
        <div className="demo-notice demo-notice-loading" role="note">
          <span className="demo-notice-icon">
            <Icon name={effectiveConnected ? 'shield' : 'warning'} size={18} />
          </span>
          <div>
            <strong>
              {effectiveConnected ? 'Connected reporting service' : 'Awaiting reports API'}
            </strong>
            <span>
              {effectiveConnected
                ? 'Reports are generated by the backend from confirmed incidents and coverage-verified assessments.'
                : 'No backend report-generation, storage, or PDF export endpoints exist yet. Controls remain disabled and no fabricated reports or download links are shown.'}
            </span>
          </div>
        </div>
      )}

      <div className="dashboard-heading">
        <div>
          <span className="eyebrow">DOCUMENTATION &amp; EXPORTS</span>
          <h1>Reports</h1>
          <p>
            Configure and download verified construction safety summaries, incident
            analyses, zone risk assessments, and video processing reports.
          </p>
        </div>
        <span className={`demo-chip${effectiveStatus !== 'ready' ? ' demo-chip-loading' : ''}`}>
          {chipLabel}
        </span>
      </div>

      <ReportConfigPanel
        apiConnected={effectiveConnected}
        canGenerate={canGenerate}
        config={config}
        error={effectiveError}
        isGenerating={effectiveGenerating}
        onChange={setConfig}
        onGenerate={liveMode ? handleLiveGenerate : onGenerate}
        siteOptions={siteOptions}
        zoneOptions={effectiveZones}
      />

      <ReportHistoryTable
        downloadingId={downloadingId}
        isDemo={showDemoReports}
        onDownloadReport={liveMode && !showDemoReports ? handleDownload : undefined}
        reports={effectiveReports}
        status={effectiveStatus}
      />

      <ReportTypesOverview apiConnected={effectiveConnected} />
    </div>
  )
}

export default ReportsPage
