import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  generateBuyerApiKey,
  getApiErrorMessage,
  getBusinessBuyerSession,
  logoutBusinessBuyer,
} from '../services/api.js'

export default function BuyerApiIntegrationPage() {
  const navigate = useNavigate()
  const [buyer, setBuyer] = useState(null)
  const [loading, setLoading] = useState(true)
  const [authenticated, setAuthenticated] = useState(true)
  const [generating, setGenerating] = useState(false)
  const [apiKey, setApiKey] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [copied, setCopied] = useState(false)

  const apiBaseUrl = new URL(import.meta.env.VITE_API_BASE_URL || '/api', window.location.origin).toString().replace(/\/$/, '')

  useEffect(() => {
    let active = true

    async function loadBuyer() {
      try {
        const currentBuyer = await getBusinessBuyerSession()
        if (active) setBuyer(currentBuyer)
      } catch (requestError) {
        if (!active) return
        if ([401, 403].includes(requestError.response?.status)) {
          setAuthenticated(false)
        } else {
          setError(getApiErrorMessage(requestError))
        }
      } finally {
        if (active) setLoading(false)
      }
    }

    loadBuyer()
    return () => {
      active = false
    }
  }, [])

  async function createApiKey() {
    const confirmation = apiKey
      ? window.confirm('Regenerate your API key? Your previous key will stop working immediately.')
      : true

    if (!confirmation) return

    setGenerating(true)
    setError('')
    setMessage('')
    setCopied(false)

    try {
      const result = await generateBuyerApiKey()
      setApiKey(result.api_key)
      setMessage(result.detail || 'API key generated. Copy and store it securely.')
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setGenerating(false)
    }
  }

  async function copyText(value, label) {
    try {
      await navigator.clipboard.writeText(value)
      setCopied(true)
      setMessage(`${label} copied to clipboard.`)
    } catch {
      setError('Clipboard access failed. Please copy the text manually.')
    }
  }

  async function signOut() {
    try {
      await logoutBusinessBuyer()
      navigate('/shop', { replace: true })
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    }
  }

  if (loading) {
    return <main className="auth-screen"><p className="loading-message">Loading integration settings...</p></main>
  }

  if (!authenticated) {
    return (
      <main className="auth-screen">
        <section className="auth-card">
          <h1>Buyer sign in required</h1>
          <p className="auth-description">Sign in with an approved buyer account to manage API integration.</p>
          <Link className="primary-button buyer-activation-link" to="/buyer/login">Buyer sign in</Link>
        </section>
      </main>
    )
  }

  return (
    <main className="buyer-portal buyer-portal-with-sidebar">
      <aside className="buyer-sidebar">
        <div className="buyer-sidebar-brand">
          <span className="buyer-brand-mark">ET</span>
          <div>
            <strong>Ethio Tech</strong>
            <small>MARKET</small>
          </div>
        </div>

        <div className="buyer-sidebar-profile">
          <span className="buyer-profile-avatar">B</span>
          <div>
            <strong>{buyer?.company_name || 'Business Buyer'}</strong>
            <small>{buyer?.email}</small>
          </div>
        </div>

        <p className="buyer-sidebar-label">WORKSPACE</p>
        <nav className="buyer-sidebar-nav" aria-label="Buyer navigation">
          <Link className="buyer-sidebar-link" to="/shop"><span>⌂</span> Dashboard</Link>
          <Link className="buyer-sidebar-link" to="/shop"><span>▦</span> Shop products</Link>
          <Link className="buyer-sidebar-link" to="/buyer/cart"><span>🛒</span> My Cart</Link>
          <Link className="buyer-sidebar-link" to="/buyer/orders"><span>▤</span> Order History</Link>
          <Link className="buyer-sidebar-link active" to="/buyer/integration"><span>⌘</span> API Integration</Link>
        </nav>

        <div className="buyer-sidebar-bottom">
          <button type="button" className="buyer-sidebar-signout" onClick={signOut}>
            <span>↪</span> Sign out
          </button>
        </div>
      </aside>

      <section className="buyer-order-list">
        <header className="buyer-order-card">
          <p className="eyebrow">BUSINESS BUYER WORKSPACE</p>
          <h1>API Integration</h1>
          <p>Connect your own website or business application to the Supplier Management System.</p>
        </header>

        {error && <p className="form-message error" role="alert">{error}</p>}
        {message && <p className="form-message success" role="status">{message}</p>}

        <article className="buyer-order-card">
          <h2>1. API connection</h2>
          <p>Use this API base URL in your external website.</p>
          <div className="buyer-order-footer">
            <code>{apiBaseUrl}</code>
            <button className="secondary-button" type="button" onClick={() => copyText(apiBaseUrl, 'API URL')}>
              Copy URL
            </button>
          </div>
        </article>

        <article className="buyer-order-card">
          <h2>2. API security key</h2>
          <p>Generate a private key for your approved buyer account. Keep it secret and never expose it in browser-side JavaScript.</p>

          {apiKey && (
            <div className="form-message success">
              <strong>Your new API key (shown only once):</strong>
              <p><code>{apiKey}</code></p>
              <button className="secondary-button" type="button" onClick={() => copyText(apiKey, 'API key')}>
                Copy API key
              </button>
            </div>
          )}

          <button className="primary-button" type="button" disabled={generating} onClick={createApiKey}>
            {generating ? 'Generating...' : apiKey ? 'Regenerate API key' : 'Generate API key'}
          </button>
        </article>

        <article className="buyer-order-card">
          <h2>3. Configure your website</h2>
          <p>Store your API key in your server-side environment file. Do not commit this file to GitHub.</p>
          <pre><code>{`SUPPLIER_API_BASE_URL=${apiBaseUrl}\nSUPPLIER_API_KEY=your_generated_api_key`}</code></pre>
        </article>

        <article className="buyer-order-card">
          <h2>4. Authentication example</h2>
          <p>Send your API key using the required request header from your backend server.</p>
          <pre><code>{`fetch(process.env.SUPPLIER_API_BASE_URL + '/buyer-integration/me/', {\n  headers: {\n    'X-Buyer-API-Key': process.env.SUPPLIER_API_KEY,\n    'Accept': 'application/json'\n  }\n})`}</code></pre>
        </article>

        <article className="buyer-order-card">
          <h2>5. Integration notes</h2>
          <ul>
            <li>Only approved buyer accounts can generate API keys.</li>
            <li>Keep your API key private on your website's backend.</li>
            <li>Regenerating a key immediately invalidates the previous key.</li>
            <li>Use HTTPS for all production API requests.</li>
            <li>Product synchronization and external order submission require the corresponding integration endpoints to be implemented.</li>
          </ul>
        </article>
      </section>
    </main>
  )
}

