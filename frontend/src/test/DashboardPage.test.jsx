import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import DashboardPage from '../pages/DashboardPage.jsx'

describe('DashboardPage', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('shows honest backend-unavailable error and retries on API failure without fake incidents', async () => {
    const user = userEvent.setup()
    let incidentsAttempts = 0
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
      const target = String(url)
      if (target.includes('/api/v1/analytics/summary')) {
        return {
          ok: true,
          json: async () => ({
            confirmed_incident_count: 0,
            average_verified_safety_score: null,
            coverage_status: 'NO_DATA',
            high_risk_zone_count: 0,
            assessment_count: 0,
          }),
        }
      }
      incidentsAttempts += 1
      if (incidentsAttempts === 1) {
        throw new Error('offline')
      }
      return {
        ok: true,
        json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }),
      }
    })

    render(<DashboardPage />)
    expect(screen.getByText('Loading incident data')).toBeInTheDocument()

    expect(await screen.findByText('Backend data unavailable')).toBeInTheDocument()
    expect(screen.queryByText('Demonstration data')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('Connected workspace')).toBeInTheDocument()
  })

  it('shows genuine LIVE empty state and real analytics summary values', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
      if (String(url).includes('/api/v1/analytics/summary')) {
        return {
          ok: true,
          json: async () => ({
            confirmed_incident_count: 0,
            average_verified_safety_score: 84.5,
            coverage_status: 'CALCULATED',
            high_risk_zone_count: 2,
            assessment_count: 4,
          }),
        }
      }
      return {
        ok: true,
        json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }),
      }
    })

    render(<DashboardPage />)
    expect(await screen.findByText('Connected workspace')).toBeInTheDocument()
    expect(screen.getByText('No confirmed incidents stored yet.')).toBeInTheDocument()
    expect(await screen.findByText('84.5')).toBeInTheDocument()
  })

  it('shows inline error and retries when incident detail fetch fails', async () => {
    const user = userEvent.setup()
    let detailAttempts = 0
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
      const target = String(url)
      if (target.includes('/api/v1/analytics/summary')) {
        return {
          ok: true,
          json: async () => ({
            confirmed_incident_count: 1,
            average_verified_safety_score: null,
            coverage_status: 'INSUFFICIENT_COVERAGE',
            high_risk_zone_count: 0,
            assessment_count: 1,
          }),
        }
      }
      if (target.includes('/api/v1/incidents/inc-100')) {
        detailAttempts += 1
        if (detailAttempts === 1) {
          return {
            ok: false,
            status: 500,
            json: async () => ({ error: { code: 'SERVER_ERROR', message: 'Detail error.' } }),
          }
        }
        return {
          ok: true,
          json: async () => ({
            incident_id: 'inc-100',
            event_type: 'NO_HELMET',
            severity: 'HIGH',
            status: 'CONFIRMED',
            zone_id: 'ZONE_A',
            explanation: 'Recovered incident detail.',
            created_at: '2026-12-20T10:00:00Z',
          }),
        }
      }
      return {
        ok: true,
        json: async () => ({
          items: [
            {
              incident_id: 'inc-100',
              event_type: 'NO_HELMET',
              severity: 'HIGH',
              status: 'CONFIRMED',
              zone_id: 'ZONE_A',
              created_at: '2026-12-20T10:00:00Z',
            },
          ],
          total: 1,
          limit: 50,
          offset: 0,
        }),
      }
    })

    render(<DashboardPage />)
    const rowButton = await screen.findByRole('button', { name: /PPE not detected/i })
    await user.click(rowButton)

    expect(await screen.findByRole('alert')).toHaveTextContent('Detail error.')
    await user.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('Recovered incident detail.')).toBeInTheDocument()
  })

  it('reconciles Overview metrics directly with persisted videos, jobs, incidents, and zones', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
      const target = String(url)
      if (target.includes('/api/v1/videos')) {
        const items = [
          ...Array.from({ length: 11 }, (_, idx) => ({
            video_id: `vid-ok-${idx}`,
            source_filename: 'testing_video_1.mp4',
            site_name: null,
            confirmed_incident_count: 0,
            safety_score: { score: null, status: 'INSUFFICIENT_COVERAGE' },
            latest_job: {
              job_id: `job-ok-${idx}`,
              status: 'COMPLETED',
              progress_pct: 100,
              coverage_verified: false,
            },
          })),
          {
            video_id: 'vid-fail-1',
            source_filename: 'testing_video_1.mp4',
            site_name: 'pune',
            confirmed_incident_count: 0,
            safety_score: null,
            latest_job: {
              job_id: 'job-fail-1',
              status: 'FAILED',
              progress_pct: 0,
              coverage_verified: false,
            },
          },
        ]
        return { ok: true, json: async () => ({ items, total: 12, limit: 100, offset: 0 }) }
      }
      if (target.includes('/api/v1/zones')) {
        return { ok: true, json: async () => ({ items: [], total: 0, limit: 1, offset: 0 }) }
      }
      if (target.includes('/api/v1/analytics/summary')) {
        return {
          ok: true,
          json: async () => ({
            confirmed_incident_count: 0,
            average_verified_safety_score: null,
            coverage_status: 'INSUFFICIENT_COVERAGE',
            high_risk_zone_count: 0,
            assessment_count: 11,
          }),
        }
      }
      return { ok: true, json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }) }
    })

    render(<DashboardPage />)

    expect(await screen.findByText('11 completed · 0 processing · 1 failed')).toBeInTheDocument()
    expect(screen.getByText('Uploaded videos').closest('article')).toHaveTextContent('12')
    expect(screen.getByText('Confirmed incidents').closest('article')).toHaveTextContent('0')
    expect(screen.getByText('Safety score').closest('article')).toHaveTextContent('Withheld')
    expect(screen.getByText('Configured zones').closest('article')).toHaveTextContent('0')
    expect(screen.queryByText('Active sites')).not.toBeInTheDocument()
    expect(screen.queryByText('93.8%')).not.toBeInTheDocument()
    expect(screen.queryByText('04:32')).not.toBeInTheDocument()
    expect(screen.getByText(/site\/workforce totals: Not available/i)).toBeInTheDocument()
  })
})
