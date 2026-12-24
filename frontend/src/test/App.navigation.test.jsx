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

async function signInAs(user, role = 'SAFETY_OFFICER') {
  const emailInput = await screen.findByLabelText(/Email address/i)
  await user.type(emailInput, 'officer@constructsafe.test')
  await user.type(screen.getByLabelText(/Password/i), 'StrongPass123!')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
  await screen.findByRole('button', { name: 'Sign out' })
  return role
}

function mockAuthenticatedFetch(role = 'SAFETY_OFFICER') {
  return vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
    const target = String(url)
    if (target.endsWith('/api/v1/auth/login')) {
      return {
        ok: true,
        status: 200,
        json: async () => ({
          access_token: 'test-jwt-token',
          token_type: 'bearer',
          expires_in: 1800,
          user: {
            id: '00000000-0000-0000-0000-000000000001',
            full_name: 'Test User',
            email: 'officer@constructsafe.test',
            role,
            is_active: true,
          },
        }),
      }
    }
    if (target.endsWith('/api/v1/auth/logout')) {
      return {
        ok: true,
        status: 200,
        json: async () => ({ message: 'Signed out.' }),
      }
    }
    return {
      ok: true,
      status: 200,
      json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }),
    }
  })
}

describe('App navigation and unsaved-form guard', () => {
  it('provides a skip-to-main-content link targeting #main-content', async () => {
    const user = userEvent.setup()
    mockAuthenticatedFetch()

    render(<App />)
    await signInAs(user)
    const skipLink = screen.getByRole('link', { name: 'Skip to main content' })
    expect(skipLink).toHaveAttribute('href', '#main-content')
    expect(document.getElementById('main-content')).toBeInTheDocument()
  })

  it('navigates across all seven sidebar pages and marks active page', async () => {
    const user = userEvent.setup()
    mockAuthenticatedFetch()

    render(<App />)
    await signInAs(user)
    for (const page of PAGES) {
      const navButton = screen.getByRole('button', { name: page.nav })
      await user.click(navButton)
      expect(navButton).toHaveAttribute('aria-current', 'page')
      expect(screen.getByRole('heading', { level: 1, name: page.heading })).toBeInTheDocument()
    }
  })

  it('guards sidebar navigation when ZoneForm is dirty and respects cancel/confirm', async () => {
    const user = userEvent.setup()
    mockAuthenticatedFetch()
    const confirmSpy = vi.spyOn(window, 'confirm')

    render(<App />)
    await signInAs(user)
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
