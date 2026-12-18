
import { useEffect, useState } from 'react'
import QRCode from 'react-qr-code'
import html2canvas from 'html2canvas'
import { jsPDF } from 'jspdf'
import {
  getApiErrorMessage,
  getSupplierOrders,
  getSupplierOrderDeliveryQr,
  shipSupplierOrderWithQr,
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
  const [loading, setLoading] = useState(true)
  const [busyOrder, setBusyOrder] = useState(null)
  const [error, setError] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)
  const [qrLabels, setQrLabels] = useState({})
  const [qrWarnings, setQrWarnings] = useState({})
  const [pendingQrDownload, setPendingQrDownload] = useState(null)

  // Load supplier orders and restore existing labels for shipped orders.
  useEffect(() => {
    let active = true

    getSupplierOrders({
      page,
      status: statusFilter || undefined,
    })
      .then((result) => {
        if (!active) return

        const loadedOrders = result.results || []
        setOrders(loadedOrders)

        // Only shipped orders should have supplier-ready delivery labels.
        const qrOrders = loadedOrders.filter(
          (order) => order.status === 'shipped'
        )

        Promise.all(
          qrOrders.map(async (order) => {
            try {
              const qrResult = await getSupplierOrderDeliveryQr(
                order.order_number
              )

              if (!active) return

              setQrLabels((current) => ({
                ...current,
                [order.order_number]: qrResult.labels || [],
              }))

              const legacyCount = Number(
                qrResult.unrecoverable_legacy_labels || 0
              )

              setQrWarnings((current) => ({
                ...current,
                [order.order_number]: legacyCount > 0
                  ? `${legacyCount} older QR label(s) cannot be restored because their original tokens were not encrypted. Previously printed labels remain valid.`
                  : '',
              }))
            } catch (qrError) {
              // Keep the order list available if QR restoration fails.
            }
          })
        )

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
        setPageInfo({
          count: 0,
          next: null,
          previous: null,
        })
        setError(getApiErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
    }
  }, [page, statusFilter, refreshKey])

  // Automatically download labels after the first shipment.
  useEffect(() => {
    if (!pendingQrDownload) return

    const order = orders.find(
      (item) => item.order_number === pendingQrDownload
    )

    if (!order || !qrLabels[pendingQrDownload]?.length) return

    setPendingQrDownload(null)
    downloadQrLabels(order)
  }, [pendingQrDownload, qrLabels, orders])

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

    await updateOrder(order, {
      status: 'cancelled',
    })
  }

  // First shipment and subsequent QR reprints are deliberately separate.
  async function generateQrLabels(order) {
    setError('')
    setBusyOrder(order.order_number)

    try {
      let result

      if (order.status === 'processing') {
        // First shipment:
        // The backend must deduct inventory exactly once,
        // update the order to SHIPPED, and create QR labels.
        result = await shipSupplierOrderWithQr(order.order_number)
      } else if (order.status === 'shipped') {
        // Reprint:
        // Retrieve existing QR tokens without shipping again.
        result = await getSupplierOrderDeliveryQr(order.order_number)
      } else {
        throw new Error(
          'Only processing or shipped orders can generate or reprint QR labels.'
        )
      }

      const labels = result.labels || []

      setQrLabels((current) => ({
        ...current,
        [order.order_number]: labels,
      }))

      const legacyCount = Number(
        result.unrecoverable_legacy_labels || 0
      )

      setQrWarnings((current) => ({
        ...current,
        [order.order_number]: legacyCount > 0
          ? `${legacyCount} older QR label(s) cannot be restored because their original tokens were not encrypted. Previously printed labels remain valid.`
          : '',
      }))

      if (order.status === 'processing') {
        if (!labels.length) {
          setError(
            'The order was shipped, but no recoverable QR labels were returned. Check the order before retrying.'
          )
        } else {
          setPendingQrDownload(order.order_number)
        }

        // Reload to display the updated SHIPPED status and delivery progress.
        setLoading(true)
        setRefreshKey((current) => current + 1)
      } else if (!labels.length) {
        setError('No recoverable QR labels were returned for this order.')
      }
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusyOrder(null)
    }
  }

  function handleQrAction(order) {
    // Always retrieve fresh labels when explicitly requesting shipment
    // or reprinting. Do not rely on potentially stale in-memory tokens.
    generateQrLabels(order)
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
          onClick={() => updateOrder(order, {
            status: 'processing',
          })}
        >
          {busyOrder === order.order_number
            ? 'Starting...'
            : 'Start processing'}
        </button>
      )
    }

    if (order.status === 'processing') {
      return (
        <button
          type="button"
          className="primary-button"
          disabled={busyOrder === order.order_number}
          onClick={() => handleQrAction(order)}
        >
          {busyOrder === order.order_number
            ? 'Shipping and generating QR...'
            : 'Ship & Generate QR Labels'}
        </button>
      )
    }

    if (order.status === 'shipped') {
      return (
        <button
          type="button"
          className="secondary-button"
          disabled={busyOrder === order.order_number}
          onClick={() => handleQrAction(order)}
        >
          {busyOrder === order.order_number
            ? 'Restoring QR labels...'
            : 'Download / Reprint QR Labels'}
        </button>
      )
    }

    return null
  }

  function printLabels() {
    window.print()
  }

  async function downloadQrLabels(order) {
    const labels = document.querySelectorAll('.supplier-qr-label')

    const matchingLabels = Array.from(labels).filter(
      (element) => (
        element.dataset.orderNumber === String(order.order_number)
      )
    )

    if (!matchingLabels.length) {
      setError('No QR labels are available to download.')
      return
    }

    setError('')
    setBusyOrder(order.order_number)

    try {
      const pdf = new jsPDF({
        orientation: 'portrait',
        unit: 'mm',
        format: [80, 110],
      })

      for (let index = 0; index < matchingLabels.length; index += 1) {
        const canvas = await html2canvas(matchingLabels[index], {
          scale: 3,
          backgroundColor: '#ffffff',
          useCORS: true,
        })

        if (index > 0) {
          pdf.addPage([80, 110], 'portrait')
        }

        pdf.addImage(
          canvas.toDataURL('image/png'),
          'PNG',
          4,
          4,
          72,
          102
        )
      }

      pdf.save(`QR-Labels-${order.order_number}.pdf`)
    } catch (downloadError) {
      setError(
        'Could not create the QR PDF. Please try printing instead.'
      )
    } finally {
      setBusyOrder(null)
    }
  }

  return (
    <section className="business-page">
      <div className="section-heading">
        <div>
          <h2>{title}</h2>
          <p>
            Review buyer orders, product photos, payment state,
            delivery progress, and QR shipment labels.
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
          Loading orders...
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

                      {(order.status === 'shipped' ||
                        order.status === 'delivered') && (
                        <p className="supplier-delivery-progress">
                          Delivered: {item.delivered_quantity ?? 0} /{' '}
                          {item.shipped_quantity ?? 0}
                        </p>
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

                {fulfillmentAction(order)}
              </div>

              {qrWarnings[order.order_number] && (
                <p className="form-message error" role="alert">
                  {qrWarnings[order.order_number]}
                </p>
              )}

              {qrLabels[order.order_number]?.length > 0 && (
                <div className="supplier-qr-section">
                  <div className="supplier-qr-heading">
                    <div>
                      <h4>Product QR labels</h4>
                      <p>
                        {qrLabels[order.order_number].length} labels available.
                        Print and attach each label to its matching product unit.
                      </p>
                    </div>

                    <div
                      className="no-print"
                      style={{
                        display: 'flex',
                        gap: 8,
                        flexWrap: 'wrap',
                      }}
                    >
                      <button
                        type="button"
                        className="primary-button"
                        disabled={busyOrder === order.order_number}
                        onClick={() => downloadQrLabels(order)}
                      >
                        {busyOrder === order.order_number
                          ? 'Creating PDF...'
                          : 'Download QR Labels (PDF)'}
                      </button>

                      <button
                        type="button"
                        className="secondary-button"
                        onClick={printLabels}
                      >
                        Print QR Labels
                      </button>
                    </div>
                  </div>

                  <div className="supplier-qr-label-grid">
                    {qrLabels[order.order_number].map((label) => {
                      const qrUrl =
                        `${window.location.origin}/buyer/delivery/${encodeURIComponent(label.token)}`

                      return (
                        <article
                          className="supplier-qr-label"
                          data-order-number={order.order_number}
                          key={`${order.order_number}-${label.token}`}
                        >
                          <strong>
                            {order.buyer_company_name || 'Buyer'}
                          </strong>

                          <span>
                            Product: {label.product_name}
                          </span>

                          <span>
                            SKU: {label.sku || 'N/A'}
                          </span>

                          {label.color && (
                            <span>Color: {label.color}</span>
                          )}

                          <span>Unit {label.unit_number}</span>

                          <small>
                            Order: {order.order_number}
                          </small>

                          <QRCode value={qrUrl} size={144} />
                        </article>
                      )
                    })}
                  </div>
                </div>
              )}
            </article>
          ))}
        </div>
      )}

      <div className="pagination-controls no-print">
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
