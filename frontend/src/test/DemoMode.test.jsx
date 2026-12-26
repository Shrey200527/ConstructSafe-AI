import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from '../App.jsx'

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

    // Opens directly to Overview without Sign in, shows labelled DEMO / SAMPLE DATA when live feed is empty
    expect(screen.queryByRole('heading', { level: 1, name: 'Sign in' })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'Overview' })).toBeInTheDocument()
    expect(screen.getByText('DEMO MODE')).toBeInTheDocument()
    expect(await screen.findByText('DEMO / SAMPLE DATA')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Sign out' })).not.toBeInTheDocument()

    // ADMIN-only Users page is hidden
    expect(screen.queryByRole('button', { name: 'Users' })).not.toBeInTheDocument()

    // Navigation works across operational pages
    for (const label of ['Video Analysis', 'Incident Center', 'Zone Configuration', 'Safety Analytics', 'Reports', 'Settings']) {
      await user.click(screen.getByRole('button', { name: label }))
      expect(screen.getByRole('heading', { level: 1, name: label })).toBeInTheDocument()
    }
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
