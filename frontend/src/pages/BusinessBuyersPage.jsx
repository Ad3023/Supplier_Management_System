import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import BusinessBuyerTable from '../components/BusinessBuyerTable.jsx'
import {
  getApiErrorMessage,
  getBusinessBuyers,
  deleteBusinessBuyer,
  reviewBusinessBuyer,
  rotateBusinessBuyerKey,
} from '../services/api.js'

export default function BusinessBuyersPage() {
  const [buyers, setBuyers] = useState([])
  const [page, setPage] = useState(1)
  const [pageInfo, setPageInfo] = useState({ count: 0, next: null, previous: null })
  const [statusFilter, setStatusFilter] = useState('')
  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [busyBuyer, setBusyBuyer] = useState(null)
  const [error, setError] = useState('')
  const [credentialNotice, setCredentialNotice] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    let active = true
    getBusinessBuyers({ page, status: statusFilter, search })
      .then((result) => {
        if (!active) return
        setBuyers(result.results)
        setPageInfo({ count: result.count, next: result.next, previous: result.previous })
        setError('')
      })
      .catch((requestError) => {
        if (active) {
          setError(getApiErrorMessage(requestError))
          setBuyers([])
          setPageInfo({ count: 0, next: null, previous: null })
        }
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [page, statusFilter, search, refreshKey])

  async function performAction(buyer, action) {
    if (action === 'delete') {
      const confirmed = window.confirm(
        `Permanently delete ${buyer.company_name} (${buyer.email}) and its linked buyer login account? This cannot be undone. Buyers with purchase orders cannot be deleted.`
      )
      if (!confirmed) return
    }

    setBusyBuyer(buyer.id)
    setError('')
    setCredentialNotice(null)
    try {
      if (action === 'delete') {
        await deleteBusinessBuyer(buyer.id)
      } else {
        const result = action === 'rotate'
          ? await rotateBusinessBuyerKey(buyer.id)
          : await reviewBusinessBuyer(buyer.id, action)

        if (result.api_key) {
          setCredentialNotice({
            company: buyer.company_name,
            key: result.api_key,
            message: action === 'rotate'
              ? 'The previous credential is now revoked.'
              : 'This integration credential will not be shown again. An activation email was sent if the buyer still needed to create a web account.',
          })
        }
      }

      setLoading(true)
      setRefreshKey((current) => current + 1)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusyBuyer(null)
    }
  }

  function applySearch(event) {
    event.preventDefault()
    setLoading(true)
    setPage(1)
    setSearch(searchInput.trim())
    setRefreshKey((current) => current + 1)
  }

  return (
    <section className="business-page">
      <div className="section-heading">
        <div>
          <h2>Business buyers</h2>
          <p>Review buyer connection requests and manage their independent API access.</p>
        </div>
        <span className="workspace-label">{pageInfo.count} BUYERS</span>
      </div>

      <div className="business-toolbar">
        <form className="buyer-search" onSubmit={applySearch}>
          <label className="sr-only" htmlFor="buyer-search">Search buyers</label>
          <input
            id="buyer-search"
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
            placeholder="Search company, contact, or email"
          />
          <button className="secondary-button" type="submit">Search</button>
        </form>
        <label className="buyer-status-filter">
          <span>Status</span>
          <select
            value={statusFilter}
            onChange={(event) => {
              setLoading(true)
              setPage(1)
              setStatusFilter(event.target.value)
            }}
          >
            <option value="">All statuses</option>
            <option value="pending">Pending</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="suspended">Suspended</option>
          </select>
        </label>
        <Link className="secondary-button" to="/business-buyers/apply">Buyer application form</Link>
      </div>

      {error && <p className="form-message error" role="alert">{error}</p>}
      {credentialNotice && (
        <section className="credential-notice" aria-live="polite">
          <div>
            <h3>API credential for {credentialNotice.company}</h3>
            <p>{credentialNotice.message} Copy and deliver it to the buyer through a secure channel.</p>
          </div>
          <code>{credentialNotice.key}</code>
          <button type="button" className="secondary-button" onClick={() => setCredentialNotice(null)}>
            Dismiss
          </button>
        </section>
      )}

      {loading ? (
        <p className="empty-state" role="status">Loading business buyers…</p>
      ) : buyers.length === 0 ? (
        <div className="empty-state">
          {search || statusFilter
            ? 'No business buyers match these filters.'
            : 'No buyer applications have been received yet.'}
        </div>
      ) : (
        <BusinessBuyerTable buyers={buyers} busyBuyer={busyBuyer} onAction={performAction} />
      )}

      <div className="pagination-controls">
        <button
          type="button"
          className="secondary-button"
          disabled={!pageInfo.previous || loading}
          onClick={() => {
            setLoading(true)
            setPage((current) => current - 1)
          }}
        >
          Previous
        </button>
        <span>Page {page}</span>
        <button
          type="button"
          className="secondary-button"
          disabled={!pageInfo.next || loading}
          onClick={() => {
            setLoading(true)
            setPage((current) => current + 1)
          }}
        >
          Next
        </button>
      </div>
    </section>
  )
}
