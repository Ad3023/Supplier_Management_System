import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import ProductImage from '../components/ProductImage.jsx'
import {
  createBuyerOrder,
  getApiErrorMessage,
  getBuyerCart,
  getBusinessBuyerSession,
  logoutBusinessBuyer,
  removeBuyerCartItem,
  updateBuyerCartItem,
} from '../services/api.js'

function formatPrice(value) {
  return `${Number(value).toLocaleString('en-ET', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} ETB`
}

export default function BuyerCartPage() {
  const navigate = useNavigate()
  const [buyer, setBuyer] = useState(null)
  const [cart, setCart] = useState({ items: [], subtotal: '0.00' })
  const [quantities, setQuantities] = useState({})
  const [loading, setLoading] = useState(true)
  const [authenticated, setAuthenticated] = useState(true)
  const [busyItem, setBusyItem] = useState(null)
  const [placingOrder, setPlacingOrder] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const currentBuyer = await getBusinessBuyerSession()
        const currentCart = await getBuyerCart()
        if (!active) return
        setBuyer(currentBuyer)
        setCart(currentCart)
        setQuantities(Object.fromEntries(
          currentCart.items.map((item) => [item.id, item.quantity]),
        ))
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
  }, [])

  async function refreshCart() {
    const updatedCart = await getBuyerCart()
    setCart(updatedCart)
    setQuantities(Object.fromEntries(
      updatedCart.items.map((item) => [item.id, item.quantity]),
    ))
  }

  async function saveQuantity(item) {
    setError('')
    setBusyItem(item.id)
    try {
      await updateBuyerCartItem(item.id, {
        quantity: Number(quantities[item.id]),
      })
      await refreshCart()
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusyItem(null)
    }
  }

  async function removeItem(item) {
    setError('')
    setBusyItem(item.id)
    try {
      await removeBuyerCartItem(item.id)
      await refreshCart()
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusyItem(null)
    }
  }

  async function signOut() {
    setError('')
    try {
      await logoutBusinessBuyer()
      navigate('/shop', { replace: true })
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    }
  }

  async function placeOrder() {
    setError('')
    setPlacingOrder(true)
    try {
      const order = await createBuyerOrder()
      navigate('/buyer/orders', {
        state: { placedOrder: order.order_number },
      })
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setPlacingOrder(false)
    }
  }

  if (loading) return <main className="auth-screen"><p className="loading-message">Loading buyer cartâ€¦</p></main>
  if (!authenticated) {
    return (
      <main className="auth-screen">
        <section className="auth-card">
          <h1>Buyer sign in required</h1>
          <p className="auth-description">Sign in with an approved business buyer account to view your cart.</p>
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
          <Link className="buyer-sidebar-link active" to="/buyer/cart">
            <span>??</span> My Cart
          </Link>
          <Link className="buyer-sidebar-link " to="/buyer/orders">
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

      <section className="buyer-cart-panel">
        {error && <p className="form-message error" role="alert">{error}</p>}
        {cart.items.length === 0 ? (
          <div className="empty-state">
            Your cart is empty. <Link to="/shop">Browse the public catalog</Link>
          </div>
        ) : (
          <>
            <div className="table-scroll">
              <table className="users-table buyer-cart-table">
                <thead>
                  <tr><th>Product</th><th>Wholesale price</th><th>MOQ</th><th>Quantity</th><th>Line total</th><th>Actions</th></tr>
                </thead>
                <tbody>
                  {cart.items.map((item) => (
                    <tr key={item.id}>
                      <td className="product-cell">
                        <ProductImage
                          imageUrl={item.color?.image || item.product.image}
                          alt={`${item.product.name}${item.color?.name ? ` - ${item.color.name}` : ''}`}
                          className="product-thumbnail"
                          placeholderClassName="product-thumbnail product-thumbnail-empty"
                        />
                        <span>
                          <strong>{item.product.name}</strong>
                          {item.color?.name && (
                            <small className="product-subtext">
                              Color: {item.color.name}
                            </small>
                          )}
                          <small className="product-subtext">{item.product.category_name}</small>
                        </span>
                      </td>
                      <td>{formatPrice(item.product.wholesale_price)}</td>
                      <td>{item.product.minimum_order_quantity}</td>
                      <td>
                        <input
                          aria-label={`Quantity for ${item.product.name}`}
                          type="number"
                          min={item.product.minimum_order_quantity}
                          step="1"
                          value={quantities[item.id] ?? item.quantity}
                          onChange={(event) => setQuantities((current) => ({
                            ...current,
                            [item.id]: event.target.value,
                          }))}
                        />
                      </td>
                      <td>{formatPrice(item.line_total)}</td>
                      <td>
                        <div className="buyer-actions">
                          <button
                            className="secondary-button compact-button"
                            type="button"
                            disabled={busyItem === item.id}
                            onClick={() => saveQuantity(item)}
                          >
                            Update
                          </button>
                          <button
                            className="secondary-button compact-button danger-button"
                            type="button"
                            disabled={busyItem === item.id}
                            onClick={() => removeItem(item)}
                          >
                            Remove
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="buyer-cart-summary">
              <span>Estimated subtotal</span>
              <strong>{formatPrice(cart.subtotal)}</strong>
            </div>
            <p className="buyer-cart-note">
              Orders remain awaiting payment until a payment provider confirms payment.
            </p>
            <div className="buyer-cart-checkout">
              <button
                className="primary-button"
                type="button"
                disabled={placingOrder}
                onClick={placeOrder}
              >
                {placingOrder ? 'Placing orderâ€¦' : 'Place wholesale order'}
              </button>
            </div>
          </>
        )}
      </section>
    </main>
  )
}

