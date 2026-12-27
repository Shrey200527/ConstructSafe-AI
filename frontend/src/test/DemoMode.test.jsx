import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from '../App.jsx'
import SafetyAnalyticsPage from '../pages/SafetyAnalyticsPage.jsx'

describe('Temporary DEMO_MODE', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('opens Dashboard directly without LoginPage, hides Users and Sign out, and allows navigation', async () => {
    const user = userEvent.setup()
    vi.spyOn(globalThis, 'fetch').mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }),
    })

    render(<App demoMode />)

    // Opens directly to Overview without Sign in and displays clean persisted metrics
    expect(screen.queryByRole('heading', { level: 1, name: 'Sign in' })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'Overview' })).toBeInTheDocument()
    expect(screen.queryByText(/DEMO MODE/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/SAMPLE DATA/i)).not.toBeInTheDocument()
    expect(await screen.findByText('Uploaded videos')).toBeInTheDocument()
    expect(screen.getByText('Recent processing jobs')).toBeInTheDocument()
    expect(screen.queryByText('Active sites')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Sign out' })).not.toBeInTheDocument()

    // ADMIN-only Users page is hidden
    expect(screen.queryByRole('button', { name: 'Users' })).not.toBeInTheDocument()

    // Navigation works across all operational pages using real backend APIs (no synthetic fallback)
    await user.click(screen.getByRole('button', { name: 'Video Analysis' }))
    expect(screen.getByRole('heading', { level: 1, name: 'Video Analysis' })).toBeInTheDocument()
    expect(screen.queryByText('north_access_morning.mp4')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Incident Center' }))
    expect(screen.getByRole('heading', { level: 1, name: 'Incident Center' })).toBeInTheDocument()
    expect(await screen.findByText('No confirmed incidents are stored in the backend yet.')).toBeInTheDocument()
    expect(screen.queryByText('INC-1042')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Zone Configuration' }))
    expect(screen.getByRole('heading', { level: 1, name: 'Zone Configuration' })).toBeInTheDocument()
    expect(await screen.findByText('No zones match the current filters')).toBeInTheDocument()
    expect(screen.queryByText('NORTH_ACCESS')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Safety Analytics' }))
    expect(screen.getByRole('heading', { level: 1, name: 'Safety Analytics' })).toBeInTheDocument()
    expect(await screen.findByText('LIVE API')).toBeInTheDocument()
    expect(screen.queryByText('PPE observation summary')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Reports' }))
    expect(screen.getByRole('heading', { level: 1, name: 'Reports' })).toBeInTheDocument()
    expect(await screen.findByText('No reports have been generated yet.')).toBeInTheDocument()
    expect(screen.queryByText('RPT-2026-001')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Settings' }))
    expect(screen.getByRole('heading', { level: 1, name: 'Settings' })).toBeInTheDocument()
  })

  it('keeps real live incidents separate from synthetic DEMO data when live records exist', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      if (url.includes('/api/v1/incidents')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            items: [
              {
                incident_id: '11111111-1111-4111-8111-111111111111',
                event_type: 'NO_HELMET',
                severity: 'HIGH',
                status: 'OPEN',
                zone_id: 'ZONE_A',
                created_at: '2026-12-27T10:00:00Z',
              },
            ],
            total: 1,
            limit: 50,
            offset: 0,
          }),
        }
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({ status: 'healthy', items: [], total: 0 }),
      }
    })

    render(<App demoMode />)

    expect(await screen.findByText('ZONE_A')).toBeInTheDocument()
    expect(screen.queryByText('INC-1042')).not.toBeInTheDocument()
  })

  it('uses central DEMO analytics (no LIVE labels) when backend only returns withheld assessments', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      if (url.includes('/api/v1/analytics/summary')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            confirmed_incident_count: 0,
            event_type_counts: {},
            latest_safety_score: null,
            average_verified_safety_score: null,
            coverage_status: 'INSUFFICIENT_COVERAGE',
            high_risk_zone_count: 0,
            assessment_count: 9,
            ppe_compliance_available: false,
          }),
        }
      }
      if (url.includes('/api/v1/analytics/trends')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ bucket: 'day', incident_series: [], safety_score_series: [] }),
        }
      }
      if (url.includes('/api/v1/analytics/event-types')) {
        return { ok: true, status: 200, json: async () => ({ event_type_counts: {} }) }
      }
      if (url.includes('/api/v1/analytics/zone-risk')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            items: [
              {
                zone_id: 'ALL',
                name: 'ALL',
                incident_count: 0,
                safety_score: null,
                risk_level: 'INSUFFICIENT_DATA',
                risk_score: null,
                coverage_verified: false,
              },
            ],
            total: 1,
          }),
        }
      }
      if (url.includes('/api/v1/analytics/coverage')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            total_jobs: 5,
            completed_jobs: 1,
            verified_score_count: 0,
            insufficient_coverage_score_count: 9,
            verified_risk_count: 0,
            insufficient_data_risk_count: 9,
          }),
        }
      }
      return { ok: true, status: 200, json: async () => ({ items: [], total: 0 }) }
    })

    render(<SafetyAnalyticsPage demoMode liveMode />)

    expect(await screen.findByText('PPE observation summary')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Confirmed incident trend chart/i })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Safety score trend area chart/i })).toBeInTheDocument()
    expect(screen.getByText('LOADING_BAY')).toBeInTheDocument()
    expect(screen.queryByText(/DEMO|SAMPLE|SYNTHETIC|ILLUSTRATIVE/i)).not.toBeInTheDocument()
    expect(screen.queryByText('LIVE API')).not.toBeInTheDocument()
    expect(screen.queryByText('LIVE')).not.toBeInTheDocument()
  })

  it('keeps genuine withheld API response on SafetyAnalyticsPage when demoMode is false', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      if (url.includes('/api/v1/analytics/summary')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            confirmed_incident_count: 0,
            event_type_counts: {},
            latest_safety_score: null,
            average_verified_safety_score: null,
            coverage_status: 'INSUFFICIENT_COVERAGE',
            high_risk_zone_count: 0,
            assessment_count: 9,
            ppe_compliance_available: false,
          }),
        }
      }
      if (url.includes('/api/v1/analytics/trends')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({ bucket: 'day', incident_series: [], safety_score_series: [] }),
        }
      }
      if (url.includes('/api/v1/analytics/event-types')) {
        return { ok: true, status: 200, json: async () => ({ event_type_counts: {} }) }
      }
      if (url.includes('/api/v1/analytics/zone-risk')) {
        return { ok: true, status: 200, json: async () => ({ items: [], total: 0 }) }
      }
      return { ok: true, status: 200, json: async () => ({ items: [], total: 0 }) }
    })

    render(<SafetyAnalyticsPage demoMode={false} liveMode />)

    expect(await screen.findByText('LIVE API')).toBeInTheDocument()
    expect(screen.getByText('Withheld')).toBeInTheDocument()
    expect(screen.queryByText('DEMO / SAMPLE DATA')).not.toBeInTheDocument()
  })

  it('shows LoginPage normally when demoMode is false', () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ status: 'healthy' }),
    })

    render(<App demoMode={false} />)
    expect(screen.getByRole('heading', { level: 1, name: 'Sign in' })).toBeInTheDocument()
    expect(screen.queryByText('DEMO MODE')).not.toBeInTheDocument()
  })
})
