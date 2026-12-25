import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import DashboardPage from '../pages/DashboardPage.jsx'

describe('DashboardPage', () => {
  it('shows honest backend-unavailable error and retries on API failure without fake incidents', async () => {
    const user = userEvent.setup()
    vi.spyOn(globalThis, 'fetch')
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }),
      })

    render(<DashboardPage />)
    expect(screen.getByText('Loading incident data')).toBeInTheDocument()

    expect(await screen.findByText('Backend data unavailable')).toBeInTheDocument()
    expect(screen.queryByText('Demonstration data')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('Live incident data')).toBeInTheDocument()
  })

  it('shows genuine LIVE empty state when API returns zero incidents', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce({
      ok: true,
      json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }),
    })

    render(<DashboardPage />)
    expect(await screen.findByText('Live incident data')).toBeInTheDocument()
    expect(screen.getByText('No confirmed incidents stored yet.')).toBeInTheDocument()
  })

  it('shows inline error and retries when incident detail fetch fails', async () => {
    const user = userEvent.setup()
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce({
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
      })
      .mockResolvedValueOnce({
        ok: false,
        status: 500,
        json: async () => ({ error: { code: 'SERVER_ERROR', message: 'Detail error.' } }),
      })
      .mockResolvedValueOnce({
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
      })

    render(<DashboardPage />)
    const rowButton = await screen.findByRole('button', { name: /PPE not detected/i })
    await user.click(rowButton)

    expect(await screen.findByRole('alert')).toHaveTextContent('Detail error.')
    await user.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('Recovered incident detail.')).toBeInTheDocument()
  })
})
