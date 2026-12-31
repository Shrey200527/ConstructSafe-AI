import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import App from '../App.jsx'

const PAGES = [
  { nav: 'Overview', heading: 'Overview' },
  { nav: 'Video Analysis', heading: 'Video Analysis' },
  { nav: 'Incident Center', heading: 'Incident Center' },
  { nav: 'Zone Configuration', heading: 'Zone Configuration' },
  { nav: 'Safety Analytics', heading: 'Safety Analytics' },
  { nav: 'Reports', heading: 'Reports' },
  { nav: 'Settings', heading: 'Settings' },
]

function mockEmptyBackendFetch() {
  return vi.spyOn(globalThis, 'fetch').mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }),
  })
}

describe('App navigation and unsaved-form guard (login-free V1 startup)', () => {
  it('opens directly on Overview without LoginPage and provides a skip link', () => {
    mockEmptyBackendFetch()

    render(<App demoMode />)
    expect(screen.queryByRole('heading', { level: 1, name: 'Sign in' })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'Overview' })).toBeInTheDocument()
    const skipLink = screen.getByRole('link', { name: 'Skip to main content' })
    expect(skipLink).toHaveAttribute('href', '#main-content')
    expect(document.getElementById('main-content')).toBeInTheDocument()
  })

  it('navigates across all seven sidebar pages and marks active page without login', async () => {
    const user = userEvent.setup()
    mockEmptyBackendFetch()

    render(<App demoMode />)
    for (const page of PAGES) {
      const navButton = screen.getByRole('button', { name: page.nav })
      await user.click(navButton)
      expect(navButton).toHaveAttribute('aria-current', 'page')
      expect(screen.getByRole('heading', { level: 1, name: page.heading })).toBeInTheDocument()
    }
  })

  it('guards sidebar navigation when ZoneForm is dirty and respects cancel/confirm', async () => {
    const user = userEvent.setup()
    mockEmptyBackendFetch()
    const confirmSpy = vi.spyOn(window, 'confirm')

    render(<App demoMode />)
    await user.click(screen.getByRole('button', { name: 'Zone Configuration' }))
    await user.click(screen.getByRole('button', { name: 'Create Zone' }))

    // Clean navigation requires no confirmation.
    await user.click(screen.getByRole('button', { name: 'Settings' }))
    expect(confirmSpy).not.toHaveBeenCalled()
    expect(screen.getByRole('heading', { level: 1, name: 'Settings' })).toBeInTheDocument()

    // Dirty navigation prompts and respects cancel.
    await user.click(screen.getByRole('button', { name: 'Zone Configuration' }))
    await user.click(screen.getByRole('button', { name: 'Create Zone' }))
    await user.type(screen.getByLabelText(/Zone Name/i), 'Unsaved Zone')

    confirmSpy.mockReturnValueOnce(false)
    await user.click(screen.getByRole('button', { name: 'Reports' }))
    expect(confirmSpy).toHaveBeenCalledTimes(1)
    expect(screen.getByLabelText(/Zone Name/i)).toHaveValue('Unsaved Zone')

    confirmSpy.mockReturnValueOnce(true)
    await user.click(screen.getByRole('button', { name: 'Reports' }))
    expect(confirmSpy).toHaveBeenCalledTimes(2)
    expect(screen.getByRole('heading', { level: 1, name: 'Reports' })).toBeInTheDocument()
  })
})
