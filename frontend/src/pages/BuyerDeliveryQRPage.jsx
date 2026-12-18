import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import {
  confirmBuyerDeliveryQr,
  getApiErrorMessage,
  getBuyerDeliveryQr,
  getBusinessBuyerSession,
} from '../services/api.js'

export default function BuyerDeliveryQRPage() {
  const { token } = useParams()
  const location = useLocation()
  const navigate = useNavigate()

  const [delivery, setDelivery] = useState(null)
  const [loading, setLoading] = useState(true)
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState(null)

  useEffect(() => {
    let active = true

    async function loadDelivery() {
      try {
        const preview = await getBuyerDeliveryQr(token)

        if (!active) return
        setDelivery(preview)

        try {
          await getBusinessBuyerSession()
        } catch (sessionError) {
          if (!active) return

          if ([401, 403].includes(sessionError.response?.status)) {
            navigate('/buyer/login', {
              replace: true,
              state: { from: location.pathname },
            })
            return
          }

          throw sessionError
        }
      } catch (requestError) {
        if (active) {
          setError(getApiErrorMessage(requestError))
        }
      } finally {
        if (active) setLoading(false)
      }
    }

    loadDelivery()

    return () => {
      active = false
    }
  }, [token, location.pathname, navigate])

  async function confirmReceipt() {
    if (!window.confirm(
      'Have you physically received this product unit? Confirming will record its delivery.'
    )) {
      return
    }

    setError('')
    setConfirming(true)

    try {
      const result = await confirmBuyerDeliveryQr(token)
      setSuccess(result)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setConfirming(false)
    }
  }

  if (loading) {
    return (
      <main className="auth-screen">
        <p className="loading-message">Loading delivery information...</p>
      </main>
    )
  }

  if (error && !delivery) {
    return (
      <main className="auth-screen">
        <section className="auth-card">
          <h1>Delivery QR unavailable</h1>
          <p className="form-message error" role="alert">{error}</p>
          <Link className="secondary-button" to="/buyer/orders">
            Go to my orders
          </Link>
        </section>
      </main>
    )
  }

  return (
    <main className="auth-screen">
      <section className="auth-card buyer-delivery-card">
        <p className="eyebrow">BUYER DELIVERY CONFIRMATION</p>
        <h1>{success ? 'Receipt confirmed' : 'Confirm product receipt'}</h1>

        {delivery && (
          <>
            <p className="auth-description">
              Order: <strong>{delivery.order_number}</strong>
            </p>

            <div className="buyer-delivery-details">
              <p>
                <strong>Company:</strong> {delivery.company_name}
              </p>
              <p>
                <strong>Product:</strong> {delivery.product_name}
              </p>
              <p>
                <strong>SKU:</strong> {delivery.sku || 'Not provided'}
              </p>
              {delivery.color && (
                <p><strong>Color:</strong> {delivery.color}</p>
              )}
              <p>
                <strong>Unit:</strong> {delivery.unit_number}
              </p>
            </div>
          </>
        )}

        {error && (
          <p className="form-message error" role="alert">{error}</p>
        )}

        {success ? (
          <div className="form-message success" role="status">
            <p>{success.detail}</p>
            <p>
              Delivered units: {success.delivered_quantity} / {success.shipped_quantity}
            </p>
            <p>
              Order status: {success.order_status.replaceAll('_', ' ')}
            </p>
            {success.order_delivered && (
              <p>All shipped units have been confirmed. This order is delivered.</p>
            )}
          </div>
        ) : (
          <>
            <p className="auth-description">
              Scanning this QR code does not confirm delivery. Confirm only
              after you have physically received this product unit.
            </p>

            <button
              type="button"
              className="primary-button"
              disabled={confirming || !delivery?.valid}
              onClick={confirmReceipt}
            >
              {confirming ? 'Confirming receipt...' : 'I received this product'}
            </button>
          </>
        )}

        <Link className="secondary-button buyer-activation-link" to="/buyer/orders">
          Go to my orders
        </Link>
      </section>
    </main>
  )
}
