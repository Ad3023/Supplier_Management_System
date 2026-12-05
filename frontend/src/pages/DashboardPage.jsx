import { useEffect, useState } from 'react'
import { getApiHealth } from '../services/api.js'

function ApiStatus() {
  const [state, setState] = useState({ status: 'loading', error: '' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    getApiHealth({ signal: controller.signal })
      .then(() => setState({ status: 'online', error: '' }))
      .catch((error) => {
        if (controller.signal.aborted) return
        setState({
          status: 'offline',
          error: error.response?.data?.detail || error.message || 'The API could not be reached.',
        })
      })

    return () => controller.abort()
  }, [attempt])

  const statusText = {
    loading: 'Checking connection',
    online: 'Connected',
    offline: 'Not connected',
  }[state.status]

  return (
    <section className="status-card" aria-labelledby="api-status-heading">
      <div className="status-card-heading">
        <div className="status-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none">
            <path d="M12 3.5v4M12 16.5v4M3.5 12h4M16.5 12h4" />
            <circle cx="12" cy="12" r="4.5" />
          </svg>
        </div>
        <div>
          <h2 id="api-status-heading">Backend connection</h2>
          <p>Live status from the supplier API</p>
        </div>
      </div>

      <div className="connection-row" aria-live="polite">
        <span className={`connection-indicator ${state.status}`} aria-hidden="true" />
        <strong>{statusText}</strong>
      </div>

      {state.status === 'offline' && (
        <div className="connection-error" role="status">
          <p>{state.error}</p>
          <button
            type="button"
            className="retry-button"
            onClick={() => {
              setState({ status: 'loading', error: '' })
              setAttempt((value) => value + 1)
            }}
          >
            Try again
          </button>
        </div>
      )}
    </section>
  )
}

export default function DashboardPage() {
  return (
    <div className="dashboard">
      <section className="welcome-panel">
        <div className="welcome-copy">
          <p className="eyebrow">BUSINESS-TO-BUSINESS PLATFORM</p>
          <h2>Welcome to your supplier workspace</h2>
          <p>
            A central workspace for wholesale operations, built to connect suppliers with
            independent business buyers.
          </p>
        </div>
        <div className="welcome-art" aria-hidden="true">
          <div className="art-building building-back" />
          <div className="art-building building-front">
            <span />
            <span />
            <span />
          </div>
          <div className="art-base" />
        </div>
      </section>

      <div className="section-heading">
        <div>
          <h2>System status</h2>
          <p>Check that the frontend can reach the backend API.</p>
        </div>
      </div>

      <ApiStatus />

      <section className="foundation-note">
        <div className="note-mark" aria-hidden="true">i</div>
        <div>
          <h2>Foundation phase</h2>
          <p>
            Business modules will be added in sequence. No supplier, buyer, or transaction
            records are shown until they are connected to the database.
          </p>
        </div>
      </section>
    </div>
  )
}
