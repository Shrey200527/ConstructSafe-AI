import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Sidebar from '../components/layout/Sidebar.jsx'
import UsersPage from '../pages/UsersPage.jsx'

const SAMPLE_USERS = [
  {
    id: '00000000-0000-0000-0000-000000000001',
    full_name: 'Alice Admin',
    email: 'alice@constructsafe.test',
    role: 'ADMIN',
    is_active: true,
    last_login_at: '2026-12-24T12:00:00Z',
    created_at: '2026-12-20T10:00:00Z',
    updated_at: '2026-12-24T12:00:00Z',
  },
  {
    id: '00000000-0000-0000-0000-000000000002',
    full_name: 'Bob Officer',
    email: 'bob@constructsafe.test',
    role: 'SAFETY_OFFICER',
    is_active: true,
    last_login_at: null,
    created_at: '2026-12-21T10:00:00Z',
    updated_at: '2026-12-21T10:00:00Z',
  },
]

describe('UsersPage and ADMIN-only navigation', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('hides Users nav item from VIEWER and SAFETY_OFFICER and shows it to ADMIN', () => {
    const { rerender } = render(<Sidebar activePage="Overview" onNavigate={vi.fn()} userRole="VIEWER" />)
    expect(screen.queryByRole('button', { name: 'Users' })).not.toBeInTheDocument()

    rerender(<Sidebar activePage="Overview" onNavigate={vi.fn()} userRole="SAFETY_OFFICER" />)
    expect(screen.queryByRole('button', { name: 'Users' })).not.toBeInTheDocument()

    rerender(<Sidebar activePage="Overview" onNavigate={vi.fn()} userRole="ADMIN" />)
    expect(screen.getByRole('button', { name: 'Users' })).toBeInTheDocument()
  })

  it('denies access directly when rendered for non-ADMIN roles', () => {
    const fetchSpy = vi.spyOn(globalThis, 'fetch')
    render(<UsersPage currentUser={{ role: 'SAFETY_OFFICER' }} />)
    expect(screen.getByRole('heading', { level: 1, name: 'Access denied' })).toBeInTheDocument()
    expect(fetchSpy).not.toHaveBeenCalled()
  })

  it('lists users, views details, and searches by name/email for ADMIN', async () => {
    const user = userEvent.setup()
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
      const target = String(url)
      if (target.includes(`/api/v1/users/${SAMPLE_USERS[1].id}`)) {
        return { ok: true, status: 200, json: async () => SAMPLE_USERS[1] }
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({ items: SAMPLE_USERS, total: 2, limit: 20, offset: 0 }),
      }
    })

    render(<UsersPage currentUser={{ role: 'ADMIN' }} />)
    expect(await screen.findByText('Alice Admin')).toBeInTheDocument()
    expect(screen.getByText('Bob Officer')).toBeInTheDocument()

    await user.type(screen.getByLabelText(/Search users/i), 'bob@')
    expect(screen.queryByText('Alice Admin')).not.toBeInTheDocument()
    expect(screen.getByText('Bob Officer')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'View' }))
    expect(await screen.findByRole('heading', { level: 2, name: 'Bob Officer' })).toBeInTheDocument()
    expect(screen.getByText('bob@constructsafe.test')).toBeInTheDocument()
  })

  it('creates a new user and handles duplicate-email 409 error', async () => {
    const user = userEvent.setup()
    let postAttempt = 0
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (_url, options = {}) => {
      if (options.method === 'POST') {
        postAttempt += 1
        if (postAttempt === 1) {
          return {
            ok: false,
            status: 409,
            json: async () => ({ error: { code: 'DUPLICATE_EMAIL', message: 'A user with this email already exists.' } }),
          }
        }
        return {
          ok: true,
          status: 201,
          json: async () => ({
            ...SAMPLE_USERS[1],
            id: '00000000-0000-0000-0000-000000000003',
            full_name: 'Cara Viewer',
            email: 'cara@constructsafe.test',
            role: 'VIEWER',
          }),
        }
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({ items: SAMPLE_USERS, total: 2, limit: 20, offset: 0 }),
      }
    })

    render(<UsersPage currentUser={{ role: 'ADMIN' }} />)
    await screen.findByText('Alice Admin')

    await user.click(screen.getByRole('button', { name: 'Create User' }))
    await user.type(screen.getByLabelText(/Full name/i), 'Cara Viewer')
    await user.type(screen.getByLabelText(/Email address/i), 'cara@constructsafe.test')
    await user.type(screen.getByLabelText(/Password/i), 'StrongPass123!')
    await user.click(screen.getByRole('button', { name: 'Save user' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('A user with this email already exists.')

    await user.click(screen.getByRole('button', { name: 'Save user' }))
    expect(await screen.findByText('User account created.')).toBeInTheDocument()
  })

  it('edits user role and surfaces LAST_ADMIN_PROTECTED 409 on deactivate', async () => {
    const user = userEvent.setup()
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, options = {}) => {
      const target = String(url)
      if (target.endsWith('/status') && options.method === 'PATCH') {
        return {
          ok: false,
          status: 409,
          json: async () => ({
            error: {
              code: 'LAST_ADMIN_PROTECTED',
              message: 'Cannot deactivate or demote the last active administrator.',
            },
          }),
        }
      }
      if (options.method === 'PATCH') {
        return {
          ok: true,
          status: 200,
          json: async () => ({ ...SAMPLE_USERS[1], role: 'ADMIN' }),
        }
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({ items: SAMPLE_USERS, total: 2, limit: 20, offset: 0 }),
      }
    })

    render(<UsersPage currentUser={{ role: 'ADMIN' }} />)
    await screen.findByText('Alice Admin')

    // Attempt to deactivate last active admin
    const deactivateButtons = screen.getAllByRole('button', { name: 'Deactivate' })
    await user.click(deactivateButtons[0])
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Cannot deactivate or demote the last active administrator.',
    )

    // Edit second user's role
    const editButtons = screen.getAllByRole('button', { name: 'Edit' })
    await user.click(editButtons[1])
    await user.selectOptions(screen.getByLabelText(/Role/i), 'ADMIN')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    await waitFor(() => {
      expect(screen.getByText('User account updated.')).toBeInTheDocument()
      expect(fetchSpy).toHaveBeenCalledWith(
        expect.stringContaining(`/api/v1/users/${SAMPLE_USERS[1].id}`),
        expect.objectContaining({ method: 'PATCH' }),
      )
    })
  })
})
