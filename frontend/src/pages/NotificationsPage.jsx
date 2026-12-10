import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  getAdminNotifications,
  markAdminNotificationRead,
  getApiErrorMessage,
} from '../services/api.js'

export default function NotificationsPage() {
  const [notifications, setNotifications] = useState([])
  const [unreadCount, setUnreadCount] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [workingId, setWorkingId] = useState(null)

  const loadNotifications = useCallback(async () => {
    setError('')
    try {
      const data = await getAdminNotifications()
      setNotifications(data.notifications || [])
      setUnreadCount(data.unread_count || 0)
    } catch (err) {
      setError(getApiErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadNotifications()
  }, [loadNotifications])

  async function handleMarkRead(id) {
    setWorkingId(id)
    try {
      await markAdminNotificationRead(id)
      setNotifications((items) =>
        items.map((item) => item.id === id ? { ...item, is_read: true } : item)
      )
      setUnreadCount((count) => Math.max(0, count - 1))
    } catch (err) {
      setError(getApiErrorMessage(err))
    } finally {
      setWorkingId(null)
    }
  }

  return (
    <section className="data-page notifications-page">
      <div className="page-heading">
        <div>
          <p className="eyebrow">SUPPLIER WORKSPACE</p>
          <h2>Notifications</h2>
          <p>Updates about business buyer applications and supplier activity.</p>
        </div>
        <span className="notification-count">{unreadCount} unread</span>
      </div>

      {loading && <p>Loading notifications...</p>}
      {error && <p className="form-message error" role="alert">{error}</p>}

      {!loading && !error && notifications.length === 0 && (
        <div className="empty-state">
          <h3>No notifications yet</h3>
          <p>New supplier activity alerts will appear here.</p>
        </div>
      )}

      <div className="notification-list">
        {notifications.map((item) => (
          <article className={`notification-item${item.is_read ? ' is-read' : ' is-unread'}`} key={item.id}>
            <div className="notification-item-content">
              <div className="notification-item-heading">
                <h3>{item.title}</h3>
                {!item.is_read && <span className="unread-indicator">New</span>}
              </div>
              <p>{item.message}</p>
              <time dateTime={item.created_at}>
                {item.created_at ? new Date(item.created_at).toLocaleString() : ''}
              </time>
              {item.buyer_id && (
                <p><Link to="/business-buyers">View business buyers</Link></p>
              )}
            </div>
            {!item.is_read && (
              <button
                type="button"
                className="secondary-button"
                disabled={workingId === item.id}
                onClick={() => handleMarkRead(item.id)}
              >
                {workingId === item.id ? 'Saving...' : 'Mark as read'}
              </button>
            )}
          </article>
        ))}
      </div>
    </section>
  )
}
