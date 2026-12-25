import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import IncidentCenterPage from '../pages/IncidentCenterPage.jsx'

describe('IncidentCenterPage', () => {
  it('renders loading then genuine empty state without demo fallback', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce({
      ok: true,
      json: async () => ({ items: [], total: 0, limit: 20, offset: 0 }),
    })

    render(<IncidentCenterPage />)
    const table = screen.getByRole('table')
    expect(within(table).getByText('Loading confirmed incidents…')).toBeInTheDocument()

    expect(
      await screen.findByText('No confirmed incidents are stored in the backend yet.'),
    ).toBeInTheDocument()
  })

  it('rejects invalid Video ID UUID client-side without calling fetch again', async () => {
    const user = userEvent.setup()
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue({
      ok: true,
      json: async () => ({ items: [], total: 0, limit: 20, offset: 0 }),
    })

    render(<IncidentCenterPage />)
    await waitFor(() => expect(fetchSpy).toHaveBeenCalledTimes(1))

    await user.type(screen.getByLabelText(/Video ID/i), 'not-a-uuid')
    await user.click(screen.getByRole('button', { name: 'Apply' }))

    expect(screen.getByRole('alert')).toHaveTextContent('Enter a valid UUID for Video ID.')
    expect(fetchSpy).toHaveBeenCalledTimes(1)
  })

  it('does not get stuck loading when clicking Apply with unchanged empty Video ID', async () => {
    const user = userEvent.setup()
    vi.spyOn(globalThis, 'fetch').mockResolvedValue({
      ok: true,
      json: async () => ({ items: [], total: 0, limit: 20, offset: 0 }),
    })

    render(<IncidentCenterPage />)
    await screen.findByText('No confirmed incidents are stored in the backend yet.')

    await user.click(screen.getByRole('button', { name: 'Apply' }))
    expect(screen.getByText('No confirmed incidents are stored in the backend yet.')).toBeInTheDocument()
  })

  it('supports filtering, clearing filters, and pagination across pages', async () => {
    const user = userEvent.setup()
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
      const parsed = new URL(url)
      const offset = Number(parsed.searchParams.get('offset') ?? 0)
      return {
        ok: true,
        json: async () => ({
          items: [
            {
              incident_id: offset === 0 ? 'inc-page-1' : 'inc-page-2',
              event_type: 'NO_HELMET',
              severity: 'HIGH',
              status: 'OPEN',
              zone_id: 'ZONE_A',
              created_at: '2026-12-20T10:00:00Z',
            },
          ],
          total: 25,
          limit: 20,
          offset,
        }),
      }
    })

    render(<IncidentCenterPage />)
    expect(await screen.findByText('Page 1 of 2')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByText('Page 2 of 2')).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Severity'), 'HIGH')
    await waitFor(() => expect(fetchSpy).toHaveBeenLastCalledWith(
      expect.stringContaining('severity=HIGH'),
      expect.anything(),
    ))
    expect(await screen.findByText('Page 1 of 2')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Clear filters' }))
    await waitFor(() => {
      const lastUrl = fetchSpy.mock.calls[fetchSpy.mock.calls.length - 1][0]
      expect(lastUrl).not.toContain('severity=')
    })
  })

  it('handles list API failure with retry and loads selected incident details', async () => {
    const user = userEvent.setup()
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce({
        ok: false,
        status: 500,
        json: async () => ({ error: { code: 'SERVER_ERROR', message: 'Backend down.' } }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          items: [
            {
              incident_id: 'inc-detail-1',
              event_type: 'NO_VEST',
              severity: 'MEDIUM',
              status: 'OPEN',
              zone_id: 'ZONE_B',
              created_at: '2026-12-20T10:00:00Z',
            },
          ],
          total: 1,
          limit: 20,
          offset: 0,
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          incident_id: 'inc-detail-1',
          severity: 'MEDIUM',
          status: 'OPEN',
          explanation: 'Vest missing in Zone B.',
          zone_id: 'ZONE_B',
          created_at: '2026-12-20T10:00:00Z',
        }),
      })

    render(<IncidentCenterPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Backend down.')

    await user.click(screen.getByRole('button', { name: 'Retry' }))
    const rowButton = await screen.findByRole('button', { name: /PPE not detected — vest/i })
    await user.click(rowButton)
    expect(await screen.findByText('Vest missing in Zone B.')).toBeInTheDocument()
  })
})
