import { useEffect, useMemo, useRef, useState } from 'react'
import Icon from '../components/layout/Icon.jsx'
import {
  ApiError,
  createUser,
  getUser,
  listUsers,
  updateUser,
  updateUserStatus,
} from '../services/videoAnalysisService.js'

const PAGE_SIZE = 20
const ROLES = ['ADMIN', 'SAFETY_OFFICER', 'VIEWER']

function formatDateTime(iso) {
  if (!iso) {
    return 'Never'
  }
  const parsed = new Date(iso)
  if (Number.isNaN(parsed.getTime())) {
    return iso
  }
  return new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium',
    timeStyle: 'short',
    timeZone: 'UTC',
  }).format(parsed)
}

function UsersPage({ currentUser = null }) {
  const isAdmin = currentUser?.role === 'ADMIN'
  const [users, setUsers] = useState([])
  const [total, setTotal] = useState(0)
  const [offset, setOffset] = useState(0)
  const [roleFilter, setRoleFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [search, setSearch] = useState('')
  const [listStatus, setListStatus] = useState(isAdmin ? 'loading' : 'forbidden')
  const [errorMessage, setErrorMessage] = useState('')
  const [successMessage, setSuccessMessage] = useState('')
  const [reloadTick, setReloadTick] = useState(0)

  const [mode, setMode] = useState('list') // list | create | edit | detail
  const [selectedUser, setSelectedUser] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [formError, setFormError] = useState('')
  const [togglingId, setTogglingId] = useState(null)

  const [formState, setFormState] = useState({
    full_name: '',
    email: '',
    password: '',
    role: 'VIEWER',
    is_active: true,
  })
  const requestIdRef = useRef(0)

  useEffect(() => {
    if (!isAdmin) {
      return undefined
    }
    const requestId = requestIdRef.current + 1
    requestIdRef.current = requestId

    const isActiveParam =
      statusFilter === 'true' ? true : statusFilter === 'false' ? false : undefined

    listUsers({
      role: roleFilter || undefined,
      isActive: isActiveParam,
      limit: PAGE_SIZE,
      offset,
    })
      .then((res) => {
        if (requestIdRef.current !== requestId) {
          return
        }
        setUsers(Array.isArray(res?.items) ? res.items : [])
        setTotal(Number.isFinite(res?.total) ? res.total : 0)
        setListStatus('ready')
      })
      .catch((err) => {
        if (requestIdRef.current !== requestId) {
          return
        }
        setListStatus('error')
        setErrorMessage(
          err instanceof ApiError ? err.message : 'Unable to load users from the backend.',
        )
      })

    return () => {
      requestIdRef.current += 1
    }
  }, [isAdmin, roleFilter, statusFilter, offset, reloadTick])

  const filteredUsers = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) {
      return users
    }
    return users.filter(
      (u) =>
        (u.full_name ?? '').toLowerCase().includes(q)
        || (u.email ?? '').toLowerCase().includes(q),
    )
  }, [users, search])

  if (!isAdmin) {
    return (
      <section className="panel" aria-labelledby="users-denied-title">
        <span className="eyebrow">ACCESS CONTROL</span>
        <h1 id="users-denied-title">Access denied</h1>
        <p role="alert">
          User management is restricted to ADMIN accounts. Contact an administrator if you need access.
        </p>
      </section>
    )
  }

  function triggerReload() {
    setListStatus('loading')
    setErrorMessage('')
    setReloadTick((t) => t + 1)
  }

  function openCreate() {
    setFormState({
      full_name: '',
      email: '',
      password: '',
      role: 'VIEWER',
      is_active: true,
    })
    setFormError('')
    setSuccessMessage('')
    setSelectedUser(null)
    setMode('create')
  }

  function openEdit(user) {
    setSelectedUser(user)
    setFormState({
      full_name: user.full_name ?? '',
      email: user.email ?? '',
      password: '',
      role: user.role ?? 'VIEWER',
      is_active: Boolean(user.is_active),
    })
    setFormError('')
    setSuccessMessage('')
    setMode('edit')
  }

  async function openDetail(user) {
    setErrorMessage('')
    setSelectedUser(user)
    setMode('detail')
    try {
      const fresh = await getUser(user.id)
      setSelectedUser(fresh)
    } catch (err) {
      setErrorMessage(err instanceof ApiError ? err.message : 'Unable to refresh user details.')
    }
  }

  async function handleCreateSubmit(event) {
    event.preventDefault()
    if (submitting) {
      return
    }
    const fullName = formState.full_name.trim()
    const email = formState.email.trim().toLowerCase()
    if (!fullName) {
      setFormError('Full name is required.')
      return
    }
    if (!email || !email.includes('@')) {
      setFormError('Enter a valid email address.')
      return
    }
    if (formState.password.length < 8) {
      setFormError('Password must be at least 8 characters.')
      return
    }

    setSubmitting(true)
    setFormError('')
    try {
      await createUser({
        full_name: fullName,
        email,
        password: formState.password,
        role: formState.role,
        is_active: Boolean(formState.is_active),
      })
      setSuccessMessage('User account created.')
      setMode('list')
      setFormState({ full_name: '', email: '', password: '', role: 'VIEWER', is_active: true })
      triggerReload()
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : 'Failed to create user.')
    } finally {
      setSubmitting(false)
    }
  }

  async function handleEditSubmit(event) {
    event.preventDefault()
    if (submitting || !selectedUser?.id) {
      return
    }
    const fullName = formState.full_name.trim()
    if (!fullName) {
      setFormError('Full name is required.')
      return
    }

    setSubmitting(true)
    setFormError('')
    try {
      const updated = await updateUser(selectedUser.id, {
        full_name: fullName,
        role: formState.role,
        is_active: Boolean(formState.is_active),
      })
      setSelectedUser(updated)
      setSuccessMessage('User account updated.')
      setMode('list')
      triggerReload()
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : 'Failed to update user.')
    } finally {
      setSubmitting(false)
    }
  }

  async function handleToggleStatus(user) {
    if (!user?.id || togglingId) {
      return
    }
    const nextActive = !user.is_active
    const actionLabel = nextActive ? 'activate' : 'deactivate'
    if (!window.confirm(`Are you sure you want to ${actionLabel} ${user.full_name}?`)) {
      return
    }
    setTogglingId(user.id)
    setErrorMessage('')
    setSuccessMessage('')
    try {
      await updateUserStatus(user.id, nextActive)
      setSuccessMessage(`User ${nextActive ? 'activated' : 'deactivated'}.`)
      triggerReload()
    } catch (err) {
      setErrorMessage(err instanceof ApiError ? err.message : `Failed to ${actionLabel} user.`)
    } finally {
      setTogglingId(null)
    }
  }

  return (
    <div className="zone-config-page">
      <div className="dashboard-heading">
        <div>
          <span className="eyebrow">ADMINISTRATION</span>
          <h1>Users</h1>
          <p>Manage ConstructSafe AI accounts, RBAC roles, and activation status.</p>
        </div>
        <div className="zone-heading-actions">
          {mode === 'list' ? (
            <button
              className="zone-create-button zone-create-button-enabled"
              onClick={openCreate}
              type="button"
            >
              <Icon name="people" size={16} />
              <span>Create User</span>
            </button>
          ) : (
            <button
              className="incident-filter-button"
              onClick={() => {
                setMode('list')
                setFormError('')
              }}
              type="button"
            >
              Back to users
            </button>
          )}
        </div>
      </div>

      {successMessage && (
        <div className="login-alert login-alert-info" role="status">
          <Icon name="check" size={16} />
          <span>{successMessage}</span>
        </div>
      )}

      {errorMessage && (
        <div className="incident-detail-error" role="alert" style={{ marginBottom: '16px' }}>
          <div className="incident-detail-error-message">
            <Icon name="warning" size={16} />
            <span>{errorMessage}</span>
          </div>
          {listStatus === 'error' && (
            <button className="incident-detail-retry" onClick={triggerReload} type="button">
              Retry
            </button>
          )}
        </div>
      )}

      {mode === 'create' && (
        <section className="panel" aria-labelledby="create-user-title">
          <h2 id="create-user-title">Create user</h2>
          {formError && (
            <div className="login-alert login-alert-error" role="alert">
              <Icon name="warning" size={16} />
              <span>{formError}</span>
            </div>
          )}
          <form className="login-form" noValidate onSubmit={handleCreateSubmit}>
            <div className="reports-config-grid">
              <label className="incident-filter-field" htmlFor="create-user-name">
                <span>Full name</span>
                <input
                  id="create-user-name"
                  maxLength={150}
                  onChange={(e) => setFormState({ ...formState, full_name: e.target.value })}
                  required
                  type="text"
                  value={formState.full_name}
                />
              </label>
              <label className="incident-filter-field" htmlFor="create-user-email">
                <span>Email address</span>
                <input
                  id="create-user-email"
                  maxLength={255}
                  onChange={(e) => setFormState({ ...formState, email: e.target.value })}
                  required
                  type="email"
                  value={formState.email}
                />
              </label>
              <label className="incident-filter-field" htmlFor="create-user-password">
                <span>Password (min 8 chars)</span>
                <input
                  autoComplete="new-password"
                  id="create-user-password"
                  maxLength={256}
                  minLength={8}
                  onChange={(e) => setFormState({ ...formState, password: e.target.value })}
                  required
                  type="password"
                  value={formState.password}
                />
              </label>
              <label className="incident-filter-field" htmlFor="create-user-role">
                <span>Role</span>
                <select
                  id="create-user-role"
                  onChange={(e) => setFormState({ ...formState, role: e.target.value })}
                  value={formState.role}
                >
                  {ROLES.map((r) => (
                    <option key={r} value={r}>{r}</option>
                  ))}
                </select>
              </label>
            </div>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '8px' }}>
              <input
                checked={formState.is_active}
                onChange={(e) => setFormState({ ...formState, is_active: e.target.checked })}
                type="checkbox"
              />
              <span>Account active</span>
            </label>
            <div className="reports-config-footer">
              <button
                className="zone-create-button zone-create-button-enabled"
                disabled={submitting}
                type="submit"
              >
                {submitting ? 'Creating…' : 'Save user'}
              </button>
            </div>
          </form>
        </section>
      )}

      {mode === 'edit' && selectedUser && (
        <section className="panel" aria-labelledby="edit-user-title">
          <h2 id="edit-user-title">Edit user</h2>
          <p className="panel-description">{selectedUser.email}</p>
          {formError && (
            <div className="login-alert login-alert-error" role="alert">
              <Icon name="warning" size={16} />
              <span>{formError}</span>
            </div>
          )}
          <form className="login-form" noValidate onSubmit={handleEditSubmit}>
            <div className="reports-config-grid">
              <label className="incident-filter-field" htmlFor="edit-user-name">
                <span>Full name</span>
                <input
                  id="edit-user-name"
                  maxLength={150}
                  onChange={(e) => setFormState({ ...formState, full_name: e.target.value })}
                  required
                  type="text"
                  value={formState.full_name}
                />
              </label>
              <label className="incident-filter-field" htmlFor="edit-user-role">
                <span>Role</span>
                <select
                  id="edit-user-role"
                  onChange={(e) => setFormState({ ...formState, role: e.target.value })}
                  value={formState.role}
                >
                  {ROLES.map((r) => (
                    <option key={r} value={r}>{r}</option>
                  ))}
                </select>
              </label>
            </div>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '8px' }}>
              <input
                checked={formState.is_active}
                onChange={(e) => setFormState({ ...formState, is_active: e.target.checked })}
                type="checkbox"
              />
              <span>Account active</span>
            </label>
            <div className="reports-config-footer">
              <button
                className="zone-create-button zone-create-button-enabled"
                disabled={submitting}
                type="submit"
              >
                {submitting ? 'Saving…' : 'Save changes'}
              </button>
            </div>
          </form>
        </section>
      )}

      {mode === 'detail' && selectedUser && (
        <section className="panel" aria-labelledby="user-detail-title">
          <div className="panel-heading">
            <div>
              <span className="section-kicker">USER DETAILS</span>
              <h2 id="user-detail-title">{selectedUser.full_name}</h2>
            </div>
            <button
              className="incident-filter-button"
              onClick={() => openEdit(selectedUser)}
              type="button"
            >
              Edit user
            </button>
          </div>
          <dl className="selected-video-metadata">
            <div><dt>User ID</dt><dd><code>{selectedUser.id}</code></dd></div>
            <div><dt>Email</dt><dd>{selectedUser.email}</dd></div>
            <div><dt>Role</dt><dd>{selectedUser.role}</dd></div>
            <div><dt>Status</dt><dd>{selectedUser.is_active ? 'Active' : 'Inactive'}</dd></div>
            <div><dt>Last login (UTC)</dt><dd>{formatDateTime(selectedUser.last_login_at)}</dd></div>
            <div><dt>Created (UTC)</dt><dd>{formatDateTime(selectedUser.created_at)}</dd></div>
            <div><dt>Updated (UTC)</dt><dd>{formatDateTime(selectedUser.updated_at)}</dd></div>
          </dl>
        </section>
      )}

      {mode === 'list' && (
        <>
          <section className="panel zone-toolbar" aria-label="User search and filters">
            <div className="zone-toolbar-grid">
              <label className="incident-filter-field" htmlFor="user-search-input">
                <span>Search users</span>
                <input
                  id="user-search-input"
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Name or email"
                  type="search"
                  value={search}
                />
              </label>
              <label className="incident-filter-field" htmlFor="user-filter-role">
                <span>Role</span>
                <select
                  id="user-filter-role"
                  onChange={(e) => {
                    setRoleFilter(e.target.value)
                    setOffset(0)
                    setListStatus('loading')
                  }}
                  value={roleFilter}
                >
                  <option value="">All roles</option>
                  {ROLES.map((r) => (
                    <option key={r} value={r}>{r}</option>
                  ))}
                </select>
              </label>
              <label className="incident-filter-field" htmlFor="user-filter-status">
                <span>Status</span>
                <select
                  id="user-filter-status"
                  onChange={(e) => {
                    setStatusFilter(e.target.value)
                    setOffset(0)
                    setListStatus('loading')
                  }}
                  value={statusFilter}
                >
                  <option value="">All statuses</option>
                  <option value="true">Active</option>
                  <option value="false">Inactive</option>
                </select>
              </label>
            </div>
          </section>

          <section
            aria-busy={listStatus === 'loading' || undefined}
            aria-labelledby="users-table-title"
            className="panel incident-panel"
          >
            <div className="panel-heading">
              <div>
                <span className="section-kicker">DIRECTORY</span>
                <h2 id="users-table-title">User accounts ({total})</h2>
              </div>
              <span className={`demo-chip${listStatus !== 'ready' ? ' demo-chip-loading' : ''}`}>
                {listStatus === 'loading' ? 'LOADING' : listStatus === 'error' ? 'ERROR' : 'LIVE API'}
              </span>
            </div>
            <div
              aria-label="Users table; scroll horizontally on narrow screens"
              className="incident-table-wrap"
              role="region"
              tabIndex={0}
            >
              <table className="incident-table">
                <thead>
                  <tr>
                    <th scope="col">Name</th>
                    <th scope="col">Email</th>
                    <th scope="col">Role</th>
                    <th scope="col">Status</th>
                    <th scope="col">Last Login (UTC)</th>
                    <th scope="col">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {listStatus === 'loading' && (
                    <tr>
                      <td className="incident-location" colSpan={6} role="status">
                        Loading users…
                      </td>
                    </tr>
                  )}
                  {listStatus !== 'loading' && filteredUsers.length === 0 && (
                    <tr>
                      <td className="incident-location" colSpan={6}>
                        {listStatus === 'error'
                          ? 'Unable to load users.'
                          : 'No users match the current filters.'}
                      </td>
                    </tr>
                  )}
                  {listStatus === 'ready' && filteredUsers.map((user) => (
                    <tr key={user.id}>
                      <td>{user.full_name}</td>
                      <td>{user.email}</td>
                      <td><span className="role-badge">{user.role}</span></td>
                      <td>
                        <span className={`incident-pill status-pill status-${user.is_active ? 'resolved' : 'review'}`}>
                          <span className="pill-dot" aria-hidden="true" />
                          {user.is_active ? 'Active' : 'Inactive'}
                        </span>
                      </td>
                      <td className="incident-location">{formatDateTime(user.last_login_at)}</td>
                      <td>
                        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                          <button
                            className="incident-filter-button"
                            onClick={() => openDetail(user)}
                            type="button"
                          >
                            View
                          </button>
                          <button
                            className="incident-filter-button"
                            onClick={() => openEdit(user)}
                            type="button"
                          >
                            Edit
                          </button>
                          <button
                            className="incident-filter-button"
                            disabled={togglingId === user.id}
                            onClick={() => handleToggleStatus(user)}
                            type="button"
                          >
                            {togglingId === user.id
                              ? 'Updating…'
                              : user.is_active
                                ? 'Deactivate'
                                : 'Activate'}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {total > PAGE_SIZE && (
              <div style={{ display: 'flex', gap: '12px', alignItems: 'center', marginTop: '12px' }}>
                <button
                  className="incident-filter-button"
                  disabled={offset === 0}
                  onClick={() => {
                    setOffset(Math.max(0, offset - PAGE_SIZE))
                    setListStatus('loading')
                  }}
                  type="button"
                >
                  Previous
                </button>
                <span className="date-range-caption">
                  Showing {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total}
                </span>
                <button
                  className="incident-filter-button"
                  disabled={offset + PAGE_SIZE >= total}
                  onClick={() => {
                    setOffset(offset + PAGE_SIZE)
                    setListStatus('loading')
                  }}
                  type="button"
                >
                  Next
                </button>
              </div>
            )}
          </section>
        </>
      )}
    </div>
  )
}

export default UsersPage
