import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import IncidentDetailPanel from '../components/incidents/IncidentDetailPanel.jsx'

const BASE_INCIDENT = {
  incidentId: 'inc-1',
  event: 'No helmet',
  severity: 'HIGH',
}

describe('IncidentDetailPanel', () => {
  it('renders loading, error with retry, and close actions', async () => {
    const user = userEvent.setup()
    const onRetry = vi.fn()
    const onClose = vi.fn()

    const { rerender } = render(
      <IncidentDetailPanel
        error=""
        loading
        onClose={onClose}
        onRetry={onRetry}
        selectedIncident={BASE_INCIDENT}
      />,
    )
    expect(screen.getByRole('status')).toHaveTextContent(/Loading incident details/i)

    rerender(
      <IncidentDetailPanel
        error="Unable to fetch incident."
        loading={false}
        onClose={onClose}
        onRetry={onRetry}
        selectedIncident={BASE_INCIDENT}
      />,
    )
    expect(screen.getByRole('alert')).toHaveTextContent('Unable to fetch incident.')
    await user.click(screen.getByRole('button', { name: 'Retry' }))
    expect(onRetry).toHaveBeenCalledTimes(1)

    await user.click(screen.getByRole('button', { name: /Close incident details/i }))
    expect(onClose).toHaveBeenCalledTimes(1)
  })

  it('renders full valid fields and hides malformed or missing numeric values', () => {
    render(
      <IncidentDetailPanel
        detail={{
          incident_id: 'inc-1',
          severity: 'HIGH',
          status: 'CONFIRMED',
          confidence: 0.92,
          duration_sec: Number.NaN,
          start_timestamp_sec: Number.POSITIVE_INFINITY,
          confirmed_timestamp_sec: 'invalid',
          zone_id: 'CRANE_01',
          explanation: 'Helmet missing in crane zone.',
          created_at: '2026-12-20T12:00:00Z',
        }}
        error=""
        loading={false}
        selectedIncident={BASE_INCIDENT}
      />,
    )

    expect(screen.getByText('92%')).toBeInTheDocument()
    expect(screen.getByText('CRANE_01')).toBeInTheDocument()
    expect(screen.getByText('Helmet missing in crane zone.')).toBeInTheDocument()
    expect(screen.queryByText('NaNs')).not.toBeInTheDocument()
    expect(screen.queryByText('Infinitys')).not.toBeInTheDocument()
    expect(screen.queryByText('Duration')).not.toBeInTheDocument()
    expect(screen.queryByText('Start offset')).not.toBeInTheDocument()
    expect(screen.queryByText('Confirmed offset')).not.toBeInTheDocument()
  })
})
