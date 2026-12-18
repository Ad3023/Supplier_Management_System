
import { useEffect, useState } from 'react'
import {
  getApiErrorMessage,
  getSupplierOrders,
  updateSupplierOrder,
} from '../services/api.js'

function formatPrice(value, currency) {
  return `${Number(value || 0).toLocaleString('en-ET', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} ${currency || 'ETB'}`
}

function ProductPhoto({ image, name }) {
  const [imageFailed, setImageFailed] = useState(false)

  if (!image || imageFailed) {
    return (
      <div className="supplier-order-product-placeholder">
        <span>No image</span>
      </div>
    )
  }

  return (
    <img
      className="supplier-order-product-image"
      src={image}
      alt={name || 'Ordered product'}
      loading="lazy"
      onError={() => setImageFailed(true)}
    />
  )
}

export default function SupplierOrdersPage({ title = 'Purchase orders' }) {
  const [orders, setOrders] = useState([])
  const [page, setPage] = useState(1)
  const [pageInfo, setPageInfo] = useState({
    count: 0,
    next: null,
    previous: null,
  })
  const [statusFilter, setStatusFilter] = useState('')
  const [tracking, setTracking] = useState({})
  const [loading, setLoading] = useState(true)
  const [busyOrder, setBusyOrder] = useState(null)
  const [error, setError] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    let active = true

    getSupplierOrders({
      page,
      status: statusFilter || undefined,
    })
      .then((result) => {
        if (!active) return

        setOrders(result.results || [])
        setPageInfo({
          count: result.count || 0,
          next: result.next,
          previous: result.previous,
        })
        setError('')
      })
      .catch((requestError) => {
        if (!active) return

        setOrders([])
        setPageInfo({ count: 0, next: null, previous: null })
        setError(getApiErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [page, statusFilter, refreshKey])

  async function updateOrder(order, payload) {
    setError('')
    setBusyOrder(order.order_number)

    try {
      await updateSupplierOrder(order.order_number, payload)
      setLoading(true)
      setRefreshKey((current) => current + 1)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusyOrder(null)
    }
  }

  async function cancelOrder(order) {
    if (!window.confirm(
      `Cancel unpaid order ${order.order_number}? Reserved stock will be released.`
    )) {
      return
    }

    await updateOrder(order, { status: 'cancelled' })
  }

  function fulfillmentAction(order) {
    if (order.status === 'awaiting_payment') {
      return (
        <button
          type="button"
          className="secondary-button danger-button"
          disabled={busyOrder === order.order_number}
          onClick={() => cancelOrder(order)}
        >
          Cancel unpaid order
        </button>
      )
    }

    if (order.status === 'confirmed') {
      return (
        <button
          type="button"
          className="primary-button"
          disabled={busyOrder === order.order_number}
          onClick={() => updateOrder(order, { status: 'processing' })}
        >
          Start processing
        </button>
      )
    }

    if (order.status === 'processing') {
      const current = tracking[order.order_number] || {
        carrier: order.tracking_carrier || '',
        number: order.tracking_number || '',
      }

      return (
        <div className="supplier-tracking-form">
          <label>
            Carrier
            <input
              value={current.carrier}
              onChange={(event) => setTracking((values) => ({
                ...values,
                [order.order_number]: {
                  ...current,
                  carrier: event.target.value,
                },
              }))}
            />
          </label>

          <label>
            Tracking number
            <input
              value={current.number}
              onChange={(event) => setTracking((values) => ({
                ...values,
                [order.order_number]: {
                  ...current,
                  number: event.target.value,
                },
              }))}
              required
            />
          </label>

          <button
            type="button"
            className="primary-button"
            disabled={
              busyOrder === order.order_number ||
              !current.number.trim()
            }
            onClick={() => updateOrder(order, {
              status: 'shipped',
              tracking_carrier: current.carrier,
              tracking_number: current.number,
            })}
          >
            Mark shipped
          </button>
        </div>
      )
    }

    if (order.status === 'shipped') {
      return (
        <button
          type="button"
          className="primary-button"
          disabled={busyOrder === order.order_number}
          onClick={() => updateOrder(order, { status: 'delivered' })}
        >
          Mark delivered
        </button>
      )
    }

    return null
  }

  return (
    <section className="business-page">
      <div className="section-heading">
        <div>
          <h2>{title}</h2>
          <p>
            Review buyer orders, product photos, payment state,
            reserved stock, and fulfillment tracking.
          </p>
        </div>

        <span className="workspace-label">
          {pageInfo.count} ORDERS
        </span>
      </div>

      <div className="business-toolbar">
        <label className="buyer-status-filter">
          <span>Order status</span>

          <select
            value={statusFilter}
            onChange={(event) => {
              setLoading(true)
              setPage(1)
              setStatusFilter(event.target.value)
            }}
          >
            <option value="">All orders</option>
            <option value="awaiting_payment">Awaiting payment</option>
            <option value="confirmed">Confirmed</option>
            <option value="processing">Processing</option>
            <option value="shipped">Shipped</option>
            <option value="delivered">Delivered</option>
            <option value="cancelled">Cancelled</option>
          </select>
        </label>
      </div>

      {error && (
        <p className="form-message error" role="alert">
          {error}
        </p>
      )}

      {loading ? (
        <p className="empty-state" role="status">
          Loading orders…
        </p>
      ) : orders.length === 0 ? (
        <p className="empty-state">
          No orders match this status.
        </p>
      ) : (
        <div className="supplier-order-list">
          {orders.map((order) => (
            <article
              className="supplier-order-card"
              key={order.order_number}
            >
              <header>
                <div>
                  <p className="eyebrow">
                    ORDER {order.order_number}
                  </p>

                  <h3>{order.buyer_company_name}</h3>

                  <p>
                    {order.buyer_email} ·{' '}
                    {new Date(order.created_at).toLocaleString()}
                  </p>
                </div>

                <div className="supplier-order-badges">
                  <span className={`buyer-status ${order.status}`}>
                    {order.status.replaceAll('_', ' ')}
                  </span>

                  <span className={`buyer-status ${order.payment_status}`}>
                    Payment: {order.payment_status}
                  </span>
                </div>
              </header>

              <div className="supplier-order-items">
                <h4 className="supplier-order-items-heading">
                  Ordered products ({(order.items || []).length})
                </h4>

                {(order.items || []).map((item, index) => (
                  <div
                    className="supplier-order-product"
                    key={`${item.sku}-${index}`}
                  >
                    <ProductPhoto
                      image={item.product_image}
                      name={item.product_name}
                    />

                    <div className="supplier-order-product-info">
                      <h4>{item.product_name || 'Product'}</h4>

                      <p className="supplier-order-product-sku">
                        SKU: {item.sku || 'N/A'}
                      </p>

                      {item.category_name && (
                        <p>Category: {item.category_name}</p>
                      )}

                      {item.color_name && (
                        <p>Color: {item.color_name}</p>
                      )}

                      {item.variant_sku && (
                        <p>Variant SKU: {item.variant_sku}</p>
                      )}
                    </div>

                    <div className="supplier-order-product-quantity">
                      <span>Quantity</span>
                      <strong>{item.quantity}</strong>
                    </div>

                    <div className="supplier-order-product-price">
                      <span>Unit price</span>
                      <strong>
                        {formatPrice(item.unit_price, order.currency)}
                      </strong>
                    </div>

                    <div className="supplier-order-product-subtotal">
                      <span>Subtotal</span>
                      <strong>
                        {formatPrice(item.line_total, order.currency)}
                      </strong>
                    </div>
                  </div>
                ))}
              </div>

              <div className="supplier-order-footer">
                <strong>
                  Total: {formatPrice(order.total, order.currency)}
                </strong>

                {order.payment_status === 'refund_required' && (
                  <span className="form-message error" role="alert">
                    Chapa reports a successful payment for a cancelled
                    order. Refund action is required.
                  </span>
                )}

                {order.tracking_number && (
                  <span>
                    Tracking: {order.tracking_carrier}{' '}
                    {order.tracking_number}
                  </span>
                )}

                {fulfillmentAction(order)}
              </div>
            </article>
          ))}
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
