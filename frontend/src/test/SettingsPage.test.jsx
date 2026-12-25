import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import SettingsPage from '../pages/SettingsPage.jsx'

describe('SettingsPage', () => {
  it('displays checking, connected, and unavailable backend statuses honestly', () => {
    const { rerender } = render(<SettingsPage backendStatus="checking" />)
    expect(screen.queryByText('API connected')).not.toBeInTheDocument()
    expect(screen.getByText('Checking backend…')).toBeInTheDocument()
    expect(screen.getByText('Not reported by API')).toBeInTheDocument()

    rerender(<SettingsPage backendStatus="connected" />)
    expect(screen.getByText('API connected')).toBeInTheDocument()
    expect(screen.getByText('Not reported by API')).toBeInTheDocument()

    rerender(<SettingsPage backendStatus="unavailable" />)
    expect(screen.getByText('Backend unavailable')).toBeInTheDocument()
    expect(screen.getByText('No notification backend connected')).toBeInTheDocument()
  })

  it('invokes retry handler and disables button while checking', async () => {
    const user = userEvent.setup()
    const onRetry = vi.fn()
    const { rerender } = render(
      <SettingsPage backendStatus="unavailable" healthChecking={false} onRetryConnection={onRetry} />,
    )

    await user.click(screen.getByRole('button', { name: 'Retry health check' }))
    expect(onRetry).toHaveBeenCalledTimes(1)

    rerender(
      <SettingsPage backendStatus="unavailable" healthChecking onRetryConnection={onRetry} />,
    )
    expect(screen.getByRole('button', { name: 'Checking…' })).toBeDisabled()
  })
})
