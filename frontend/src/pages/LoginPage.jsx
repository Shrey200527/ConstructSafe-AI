import { useState } from 'react'
import Icon from '../components/layout/Icon.jsx'
import { ApiError, loginUser } from '../services/videoAnalysisService.js'

function LoginPage({ backendStatus = 'checking', sessionMessage = '', onLoginSuccess }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [validationError, setValidationError] = useState('')
  const [authError, setAuthError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event) {
    event.preventDefault()
    if (submitting) {
      return
    }

    const trimmedEmail = email.trim()
    if (!trimmedEmail || !trimmedEmail.includes('@')) {
      setValidationError('Enter a valid email address.')
      setAuthError('')
      return
    }
    if (!password) {
      setValidationError('Enter your password.')
      setAuthError('')
      return
    }

    setValidationError('')
    setAuthError('')
    setSubmitting(true)

    try {
      const response = await loginUser(trimmedEmail, password)
      if (!response?.access_token || !response?.user) {
        setAuthError('Received an unexpected authentication response from the server.')
        return
      }
      onLoginSuccess(response.access_token, response.user)
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 401) {
          setAuthError('Invalid email or password.')
        } else if (error.status === 503) {
          setAuthError('Authentication is not configured on the backend server.')
        } else if (error.status === 0) {
          setAuthError('Could not reach the ConstructSafe AI backend. Verify the server is running.')
        } else {
          setAuthError(error.message || 'Sign-in failed. Please try again.')
        }
      } else {
        setAuthError('Sign-in failed. Please try again.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  const displayError = validationError || authError
  const statusLabel =
    backendStatus === 'connected'
      ? 'API connected'
      : backendStatus === 'unavailable'
        ? 'Backend unavailable'
        : 'Checking backend…'

  return (
    <div className="login-page">
      <main className="login-card" aria-labelledby="login-title">
        <div className="login-brand">
          <span className="brand-mark">
            <Icon name="shield" size={24} />
          </span>
          <div className="login-brand-copy">
            <strong>ConstructSafe AI</strong>
            <span>SAFETY INTELLIGENCE PLATFORM</span>
          </div>
        </div>

        <div className="login-heading">
          <h1 id="login-title">Sign in</h1>
          <p>Use your ConstructSafe AI account to access safety operations.</p>
        </div>

        {sessionMessage && !displayError && (
          <div className="login-alert login-alert-info" role="status">
            <Icon name="clock" size={16} />
            <span>{sessionMessage}</span>
          </div>
        )}

        {displayError && (
          <div className="login-alert login-alert-error" role="alert">
            <Icon name="warning" size={16} />
            <span>{displayError}</span>
          </div>
        )}

        <form className="login-form" noValidate onSubmit={handleSubmit}>
          <div className="login-field">
            <label htmlFor="login-email">Email address</label>
            <input
              autoComplete="email"
              disabled={submitting}
              id="login-email"
              name="email"
              onChange={(event) => setEmail(event.target.value)}
              placeholder="name@company.com"
              required
              type="email"
              value={email}
            />
          </div>

          <div className="login-field">
            <label htmlFor="login-password">Password</label>
            <input
              autoComplete="current-password"
              disabled={submitting}
              id="login-password"
              name="password"
              onChange={(event) => setPassword(event.target.value)}
              placeholder="Enter your password"
              required
              type="password"
              value={password}
            />
          </div>

          <button className="login-submit" disabled={submitting} type="submit">
            {submitting ? 'Signing in…' : 'Sign in'}
          </button>
        </form>

        <div className="login-footer">
          <span className="environment-badge" role="status" aria-live="polite">
            <span
              className={`environment-dot${backendStatus === 'connected' ? ' is-connected' : backendStatus === 'unavailable' ? ' is-unavailable' : ''}`}
              aria-hidden="true"
            />
            {statusLabel}
          </span>
          <p className="login-security-note">
            Session tokens are kept in memory only. Reloading this tab requires signing in again.
          </p>
        </div>
      </main>
    </div>
  )
}

export default LoginPage
