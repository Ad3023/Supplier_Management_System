import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import {
  cancelBuyerOrder,
  getApiErrorMessage,
  getBuyerOrders,
  getBusinessBuyerSession,
  initializeBuyerOrderPayment,
  logoutBusinessBuyer,
  verifyBuyerOrderPayment,
} from '../services/api.js'

function formatPrice(value, currency) {
  return `${Number(value).toLocaleString('en-ET', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} ${currency}`
}

export default function BuyerOrdersPage() {
  const location = useLocation()
  const navigate = useNavigate()
  const [buyer, setBuyer] = useState(null)
  const [orders, setOrders] = useState([])
  const [page, setPage] = useState(1)
  const [pageInfo, setPageInfo] = useState({ count: 0, next: null, previous: null })
  const [loading, setLoading] = useState(true)
  const [authenticated, setAuthenticated] = useState(true)
  const [busyOrder, setBusyOrder] = useState(null)
  const [error, setError] = useState('')
  const [paymentMessage, setPaymentMessage] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const currentBuyer = await getBusinessBuyerSession()
        const searchParams = new URLSearchParams(location.search)
        const returnedOrder = searchParams.get('order')
        if (searchParams.get('payment_return') === '1' && returnedOrder) {
          try {
            const payment = await verifyBuyerOrderPayment(returnedOrder)
            setPaymentMessage(
              payment.payment_status === 'paid'
                ? 'Payment verified. Your order is confirmed.'
                : 'Payment is not confirmed yet. Check the order status again shortly.',
            )
          } catch (requestError) {
            if ([401, 403].includes(requestError.response?.status)) throw requestError
            setError(getApiErrorMessage(requestError))
          }
        }
        const result = await getBuyerOrders({ page })
        if (!active) return
        setBuyer(currentBuyer)
        setOrders(result.results)
        setPageInfo({ count: result.count, next: result.next, previous: result.previous })
        setError('')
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
    load()
    return () => {
      active = false
    }
  }, [location.search, page, refreshKey])

  async function cancelOrder(order) {
    if (!window.confirm(`Cancel unpaid order ${order.order_number}? Reserved stock will be released.`)) {
      return
    }
    setError('')
    setBusyOrder(order.order_number)
    try {
      await cancelBuyerOrder(order.order_number)
      setLoading(true)
      setRefreshKey((current) => current + 1)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusyOrder(null)
    }
  }

  async function payOrder(order) {
    setError('')
    setBusyOrder(order.order_number)
    try {
      const { checkout_url: checkoutUrl } = await initializeBuyerOrderPayment(order.order_number)
      window.location.assign(checkoutUrl)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
      setBusyOrder(null)
    }
  }

  async function checkPayment(order) {
    setError('')
    setBusyOrder(order.order_number)
    try {
      const payment = await verifyBuyerOrderPayment(order.order_number)
      setPaymentMessage(
        payment.payment_status === 'paid'
          ? 'Payment verified. Your order is confirmed.'
          : 'Payment is not confirmed yet. Check the order status again shortly.',
      )
      setLoading(true)
      setRefreshKey((current) => current + 1)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusyOrder(null)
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

  if (loading) return <main className="auth-screen"><p className="loading-message">Loading order historyâ€¦</p></main>
  if (!authenticated) {
    return (
      <main className="auth-screen">
        <section className="auth-card">
          <h1>Buyer sign in required</h1>
          <p className="auth-description">Sign in with an approved buyer account to view order history.</p>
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
            <strong>{buyer?.company_name || "Business Buyer"}</strong>
            <small>{buyer?.email}</small>
          </div>
        </div>

        <p className="buyer-sidebar-label">WORKSPACE</p>
        <nav className="buyer-sidebar-nav" aria-label="Buyer navigation">
          <Link className="buyer-sidebar-link" to="/shop">
            <span>?</span> Dashboard
          </Link>
          <Link className="buyer-sidebar-link" to="/shop">
            <span>?</span> Shop products
          </Link>
          <Link className="buyer-sidebar-link " to="/buyer/cart">
            <span>??</span> My Cart
          </Link>
          <Link className="buyer-sidebar-link active" to="/buyer/orders">
            <span>?</span> Order History
          </Link>
          <Link className="buyer-sidebar-link" to="/buyer/integration">API Integration</Link>
        </nav>

        <div className="buyer-sidebar-bottom">
          <button type="button" className="buyer-sidebar-signout" onClick={signOut}>
            <span>?</span> Sign out
          </button>
        </div>
      </aside>

      {location.state?.placedOrder && (
        <p className="form-message success" role="status">
          Order {location.state.placedOrder} was placed and is awaiting verified payment.
        </p>
      )}
      {paymentMessage && <p className="form-message success" role="status">{paymentMessage}</p>}
      {error && <p className="form-message error" role="alert">{error}</p>}
      {orders.length === 0 ? (
        <div className="buyer-order-empty">
          <p>You have no orders yet.</p>
          <Link className="primary-button" to="/shop">Browse wholesale products</Link>
        </div>
      ) : (
        <div className="buyer-order-list">
          {orders.map((order) => (
            <article className="buyer-order-card" key={order.order_number}>
              <header>
                <div>
                  <p className="eyebrow">ORDER {order.order_number}</p>
                  <p>Placed {new Date(order.created_at).toLocaleString()}</p>
                </div>
                <div className="supplier-order-badges">
                  <span className={`buyer-status ${order.status}`}>{order.status.replaceAll('_', ' ')}</span>
                  <span className={`buyer-status ${order.payment_status}`}>
                    Payment: {order.payment_status}
                  </span>
                </div>
              </header>
              <div className="buyer-order-items">
                {order.items.map((item, index) => (
                  <div key={`${item.sku}-${index}`}>
                    <span>
                      {item.product_name} ({item.sku})
                      {item.color_name && ` ? Color: ${item.color_name}`}
                      {' ? '}{item.quantity} units
                    </span>
                    <span>{formatPrice(item.line_total, order.currency)}</span>
                  </div>
                ))}
              </div>
              <div className="buyer-order-footer">
                <strong>Total: {formatPrice(order.total, order.currency)}</strong>
                {order.tracking_number && (
                  <span>
                    Tracking: {order.tracking_carrier} {order.tracking_number}
                  </span>
                )}
                {order.payment_status === 'refund_required' && (
                  <span className="form-message error" role="alert">
                    Payment needs supplier attention. Contact support before placing another order.
                  </span>
                )}
                {order.status === 'awaiting_payment' && order.payment_status === 'pending' && (
                  <>
                    <button
                      className="primary-button"
                      type="button"
                      disabled={busyOrder === order.order_number}
                      onClick={() => payOrder(order)}
                    >
                      {busyOrder === order.order_number ? 'Connecting to Chapaâ€¦' : 'Pay securely with Chapa'}
                    </button>
                    <button
                      className="secondary-button"
                      type="button"
                      disabled={busyOrder === order.order_number}
                      onClick={() => checkPayment(order)}
                    >
                      Check payment status
                    </button>
                  </>
                )}
                {order.status === 'awaiting_payment' && (
                  <button
                    className="secondary-button danger-button"
                    type="button"
                    disabled={busyOrder === order.order_number}
                    onClick={() => cancelOrder(order)}
                  >
                    Cancel order
                  </button>
                )}
              </div>
            </article>
          ))}
        </div>
      )}

      <div className="pagination-controls buyer-order-pagination">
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
    </main>
  )
}

