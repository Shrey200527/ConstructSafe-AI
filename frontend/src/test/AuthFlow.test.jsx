import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from '../App.jsx'
import { clearAccessToken, getAccessToken } from '../services/videoAnalysisService.js'

function mockAuthApi({ loginResponse, incidentsResponse }) {
  return vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, options = {}) => {
    const target = String(url)
    if (target.endsWith('/api/v1/auth/login')) {
      return loginResponse
    }
    if (target.endsWith('/api/v1/auth/logout')) {
      return {
        ok: true,
        status: 200,
        json: async () => ({ message: 'Signed out.' }),
      }
    }
    if (target.includes('/api/v1/incidents')) {
      if (incidentsResponse) {
        return incidentsResponse(options)
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({ items: [], total: 0, limit: 50, offset: 0 }),
      }
    }
    return { ok: true, status: 200, json: async () => ({ status: 'healthy' }) }
  })
}

describe('JWT authentication and role-based UI', () => {
  afterEach(() => {
    clearAccessToken()
    vi.restoreAllMocks()
  })

  it('shows Login page initially and validates empty credentials', async () => {
    const user = userEvent.setup()
    const fetchSpy = mockAuthApi({
      loginResponse: { ok: true, status: 200, json: async () => ({}) },
    })

    render(<App demoMode={false} />)
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(screen.getByRole('alert')).toHaveTextContent(/valid email address/i)
    expect(fetchSpy).not.toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/auth/login'),
      expect.anything(),
    )
  })

  it('displays an error for invalid credentials', async () => {
    const user = userEvent.setup()
    mockAuthApi({
      loginResponse: {
        ok: false,
        status: 401,
        json: async () => ({ error: { code: 'UNAUTHORIZED', message: 'Invalid email or password.' } }),
      },
    })

    render(<App demoMode={false} />)
    await user.type(screen.getByLabelText(/Email address/i), 'bad@constructsafe.test')
    await user.type(screen.getByLabelText(/Password/i), 'wrong')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password.')
    expect(getAccessToken()).toBeNull()
  })

  it('stores JWT in memory only, sends Bearer header, and clears token on logout', async () => {
    const user = userEvent.setup()
    const fetchSpy = mockAuthApi({
      loginResponse: {
        ok: true,
        status: 200,
        json: async () => ({
          access_token: 'in-memory-token-123',
          token_type: 'bearer',
          expires_in: 1800,
          user: {
            id: '00000000-0000-0000-0000-000000000001',
            full_name: 'Elena Officer',
            email: 'elena@constructsafe.test',
            role: 'SAFETY_OFFICER',
            is_active: true,
          },
        }),
      },
    })

    render(<App demoMode={false} />)
    await user.type(screen.getByLabelText(/Email address/i), 'elena@constructsafe.test')
    await user.type(screen.getByLabelText(/Password/i), 'StrongPass123!')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByRole('button', { name: 'Sign out' })).toBeInTheDocument()
    expect(getAccessToken()).toBe('in-memory-token-123')
    expect(window.localStorage.length).toBe(0)
    expect(window.sessionStorage.length).toBe(0)

    await waitFor(() => {
      const incidentCall = fetchSpy.mock.calls.find(([url]) => String(url).includes('/api/v1/incidents'))
      expect(incidentCall).toBeTruthy()
      const headers = new Headers(incidentCall[1]?.headers)
      expect(headers.get('Authorization')).toBe('Bearer in-memory-token-123')
    })

    await user.click(screen.getByRole('button', { name: 'Sign out' }))
    expect(await screen.findByRole('heading', { level: 1, name: 'Sign in' })).toBeInTheDocument()
    expect(getAccessToken()).toBeNull()
  })

  it('returns to Login page with expiry message on 401 response', async () => {
    const user = userEvent.setup()
    mockAuthApi({
      loginResponse: {
        ok: true,
        status: 200,
        json: async () => ({
          access_token: 'expiring-token',
          token_type: 'bearer',
          expires_in: 1,
          user: {
            id: '00000000-0000-0000-0000-000000000001',
            full_name: 'Elena Officer',
            email: 'elena@constructsafe.test',
            role: 'SAFETY_OFFICER',
            is_active: true,
          },
        }),
      },
      incidentsResponse: () => ({
        ok: false,
        status: 401,
        json: async () => ({ error: { code: 'TOKEN_EXPIRED', message: 'Expired' } }),
      }),
    })

    render(<App demoMode={false} />)
    await user.type(screen.getByLabelText(/Email address/i), 'elena@constructsafe.test')
    await user.type(screen.getByLabelText(/Password/i), 'StrongPass123!')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByText(/Your session expired/i)).toBeInTheDocument()
    expect(getAccessToken()).toBeNull()
  })

  it('enforces read-only UI for VIEWER role on Video Analysis and Zone Configuration', async () => {
    const user = userEvent.setup()
    mockAuthApi({
      loginResponse: {
        ok: true,
        status: 200,
        json: async () => ({
          access_token: 'viewer-token',
          token_type: 'bearer',
          expires_in: 1800,
          user: {
            id: '00000000-0000-0000-0000-000000000002',
            full_name: 'Sam Viewer',
            email: 'sam@constructsafe.test',
            role: 'VIEWER',
            is_active: true,
          },
        }),
      },
    })

    render(<App demoMode={false} />)
    await user.type(screen.getByLabelText(/Email address/i), 'sam@constructsafe.test')
    await user.type(screen.getByLabelText(/Password/i), 'StrongPass123!')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    await screen.findByText('VIEWER')

    await user.click(screen.getByRole('button', { name: 'Video Analysis' }))
    expect(screen.getByText(/Read-only access/i)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Upload video/i })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Zone Configuration' }))
    expect(screen.getByText(/Read-only access \(VIEWER\)/i)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Create Zone' })).not.toBeInTheDocument()
  })
})
