import { useEffect, useState } from 'react'
import { useAuth } from '../context/useAuth.js'
import {
  createSupplierInvitation,
  getApiErrorMessage,
  getSupplierUsers,
  updateSupplierUserRole,
} from '../services/api.js'

export default function UserManagementPage() {
  const { user: currentUser } = useAuth()
  const [users, setUsers] = useState([])
  const [page, setPage] = useState(1)
  const [pageInfo, setPageInfo] = useState({ count: 0, next: null, previous: null })
  const [loading, setLoading] = useState(true)
  const [pendingUser, setPendingUser] = useState(null)
  const [error, setError] = useState('')
  const [invitationEmail, setInvitationEmail] = useState('')
  const [invitationNotice, setInvitationNotice] = useState('')
  const [inviting, setInviting] = useState(false)
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    let active = true
    getSupplierUsers(page)
      .then((result) => {
        if (!active) return
        setUsers(result.results)
        setPageInfo({ count: result.count, next: result.next, previous: result.previous })
        setError('')
      })
      .catch((requestError) => {
        if (active) setError(getApiErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [page, refreshKey])

  async function changeRole(userId, role) {
    setPendingUser(userId)
    setError('')
    try {
      await updateSupplierUserRole(userId, role)
      setRefreshKey((current) => current + 1)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setPendingUser(null)
    }
  }

  async function inviteStaff(event) {
    event.preventDefault()
    setError('')
    setInvitationNotice('')
    setInviting(true)
    try {
      await createSupplierInvitation(invitationEmail)
      setInvitationNotice(
        `Invitation sent to ${invitationEmail}. The staff member must accept it and verify their email before signing in.`,
      )
      setInvitationEmail('')
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setInviting(false)
    }
  }

  return (
    <section className="users-page">
      <div className="section-heading">
        <div>
          <h2>User management</h2>
          <p>Manage supplier workspace accounts and their access roles.</p>
        </div>
        <span className="workspace-label">{pageInfo.count} USERS</span>
      </div>

      {error && <p className="form-message error" role="alert">{error}</p>}
      {currentUser.role === 'main_supplier_admin' && (
        <form className="auth-form" onSubmit={inviteStaff}>
          <div>
            <h3>Invite supplier staff</h3>
            <p>Only Supplier Staff access can be granted through an invitation.</p>
          </div>
          <label className="auth-field">
            <span>Staff email</span>
            <input
              type="email"
              name="invitationEmail"
              autoComplete="email"
              required
              value={invitationEmail}
              onChange={(event) => setInvitationEmail(event.target.value)}
            />
          </label>
          {invitationNotice && (
            <p className="form-message success" role="status">{invitationNotice}</p>
          )}
          <button className="primary-button" type="submit" disabled={inviting}>
            {inviting ? 'Sending invitation…' : 'Invite staff'}
          </button>
        </form>
      )}
      {loading ? (
        <p className="empty-state" role="status">Loading supplier users…</p>
      ) : users.length === 0 ? (
        <p className="empty-state">No supplier user accounts were found.</p>
      ) : (
        <div className="table-scroll">
          <table className="users-table">
            <thead>
              <tr><th>User</th><th>Email</th><th>Role</th><th>Status</th></tr>
            </thead>
            <tbody>
              {users.map((user) => (
                <tr key={user.id}>
                  <td>{user.first_name || user.username} {user.last_name}</td>
                  <td>{user.email}</td>
                  <td>
                    {user.role === 'main_supplier_admin' ? (
                      <strong>Main Supplier Admin</strong>
                    ) : (
                      <select
                        aria-label={`Role for ${user.username}`}
                        value={user.role}
                        disabled={pendingUser === user.id}
                        onChange={(event) => changeRole(user.id, event.target.value)}
                      >
                        <option value="supplier_admin">Supplier administrator</option>
                        <option value="supplier_staff">Supplier staff</option>
                      </select>
                    )}
                  </td>
                  <td><span className={`user-status ${user.is_active ? 'active' : 'inactive'}`}>{user.is_active ? 'Active' : 'Inactive'}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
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
