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

  if (loading) return <main className="auth-screen"><p className="loading-message">Loading order history…</p></main>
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
    <main className="buyer-portal">
      {/* Buyer navigation */}
      <header className="buyer-portal-header buyer-navigation">
        <div className="buyer-brand">
          <p className="eyebrow">BUSINESS BUYER</p>
          <h1>Ethio Tech Market</h1>
          <p>{buyer?.company_name} ? {buyer?.email}</p>
        </div>
        <nav className="buyer-portal-actions" aria-label="Buyer navigation">
          <Link className="secondary-button" to="/shop">Dashboard</Link>
          <Link className="secondary-button" to="/shop">Shop</Link>
          <Link className="secondary-button" to="/buyer/cart">My Cart</Link>
          <Link className="secondary-button" to="/buyer/orders">Order History</Link>
          <button className="secondary-button" type="button" onClick={signOut}>Sign out</button>
        </nav>
      </header>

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
                    <span>{item.product_name} ({item.sku}) · {item.quantity} units</span>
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
                      {busyOrder === order.order_number ? 'Connecting to Chapa…' : 'Pay securely with Chapa'}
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
