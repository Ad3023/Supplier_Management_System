import { useEffect, useState } from 'react'
import QRCode from 'react-qr-code'
import html2canvas from 'html2canvas'
import { jsPDF } from 'jspdf'
import {
  getApiErrorMessage,
  getSupplierOrders,
  getSupplierOrderDeliveryQr,
  generateSupplierOrderDeliveryQr,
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

export default function SupplierOrdersPage({
  title = 'Purchase orders',
}) {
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
  const [expandedOrders, setExpandedOrders] = useState({})

  function toggleOrderDetails(orderNumber) {
    setExpandedOrders((current) => ({
      ...current,
      [orderNumber]: !current[orderNumber],
    }))
  }

  // Load orders and restore existing QR labels.
  // Restoring labels must never ship an order or deduct inventory.
  useEffect(() => {
    let active = true

    setLoading(true)

    getSupplierOrders({
      page,
      status: statusFilter || undefined,
    })
      .then((result) => {
        if (!active) return

        const loadedOrders = result.results || []
        setOrders(loadedOrders)

        const qrOrders = loadedOrders.filter(
          (order) =>
            ['processing', 'shipped'].includes(order.status)
        )

        Promise.all(
          qrOrders.map(async (order) => {
            try {
              const qrResult =
                await getSupplierOrderDeliveryQr(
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
            } catch {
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

  async function updateOrder(order, payload) {
    setError('')
    setBusyOrder(order.order_number)

    try {
      await updateSupplierOrder(
        order.order_number,
        payload
      )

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

  // Generate QR codes while the order remains PROCESSING.
  // This action must not ship the order or deduct inventory.
  async function generateQrLabels(order) {
    setError('')
    setBusyOrder(order.order_number)

    try {
      const result =
        await generateSupplierOrderDeliveryQr(
          order.order_number
        )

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
          ? `${legacyCount} older QR label(s) cannot be restored. Previously printed labels remain valid.`
          : '',
      }))

      if (!labels.length) {
        setError(
          'No QR labels were returned. Check the order and backend response.'
        )
      }
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusyOrder(null)
    }
  }

  // Retrieve existing QR tokens for reprinting.
  // Never create a new token just because the supplier wants to reprint.
  async function restoreQrLabels(order) {
    setError('')
    setBusyOrder(order.order_number)

    try {
      const result =
        await getSupplierOrderDeliveryQr(
          order.order_number
        )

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
          ? `${legacyCount} older QR label(s) cannot be restored. Previously printed labels remain valid.`
          : '',
      }))

      if (!labels.length) {
        setError('No recoverable QR labels were returned.')
      }
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusyOrder(null)
    }
  }

  // Shipping is a separate action.
  // Backend must deduct inventory exactly once and set SHIPPED.
  async function shipOrder(order) {
    if (!window.confirm(
      `Confirm that order ${order.order_number} is ready to ship?`
    )) {
      return
    }

    setError('')
    setBusyOrder(order.order_number)

    try {
      const result =
        await shipSupplierOrderWithQr(
          order.order_number
        )

      if (result.labels) {
        setQrLabels((current) => ({
          ...current,
          [order.order_number]: result.labels,
        }))
      }

      const legacyCount = Number(
        result.unrecoverable_legacy_labels || 0
      )

      setQrWarnings((current) => ({
        ...current,
        [order.order_number]: legacyCount > 0
          ? `${legacyCount} older QR label(s) cannot be restored. Previously printed labels remain valid.`
          : '',
      }))

      setLoading(true)
      setRefreshKey((current) => current + 1)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusyOrder(null)
    }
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
            : 'Order Processing'}
        </button>
      )
    }

    if (order.status === 'processing') {
      return (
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
            onClick={() => generateQrLabels(order)}
          >
            {busyOrder === order.order_number
              ? 'Generating QR...'
              : 'Generate QR Codes'}
          </button>

          <button
            type="button"
            className="secondary-button"
            disabled={busyOrder === order.order_number}
            onClick={() => shipOrder(order)}
          >
            {busyOrder === order.order_number
              ? 'Shipping...'
              : 'Ship Order'}
          </button>
        </div>
      )
    }

    if (order.status === 'shipped') {
      return (
        <button
          type="button"
          className="secondary-button no-print"
          disabled={busyOrder === order.order_number}
          onClick={() => restoreQrLabels(order)}
        >
          {busyOrder === order.order_number
            ? 'Restoring QR labels...'
            : 'Restore / Reprint QR Labels'}
        </button>
      )
    }

    return null
  }

  function printLabels() {
    window.print()
  }

  async function downloadQrLabels(order) {
    const labels = document.querySelectorAll(
      '.supplier-qr-label'
    )

    const matchingLabels = Array.from(labels).filter(
      (element) =>
        element.dataset.orderNumber ===
        String(order.order_number)
    )

    if (!matchingLabels.length) {
      setError('No QR labels are available to download.')
      return
    }

    setError('')
    setBusyOrder(order.order_number)

    try {
      // Larger page so the full label (photo + text + QR) fits
      // without being cropped or shrunk into unreadable size.
      const pageWidth = 100
      const pageHeight = 150
      const margin = 4

      const pdf = new jsPDF({
        orientation: 'portrait',
        unit: 'mm',
        format: [pageWidth, pageHeight],
      })

      await document.fonts.ready

      for (let index = 0; index < matchingLabels.length; index += 1) {
        const element = matchingLabels[index]

        // Wait for every <img> inside the label to finish loading.
        const images = Array.from(element.querySelectorAll('img'))

        await Promise.all(
          images.map((img) => {
            if (img.complete && img.naturalWidth > 0) {
              return Promise.resolve()
            }

            return new Promise((resolve) => {
              img.addEventListener('load', resolve, { once: true })
              img.addEventListener('error', resolve, { once: true })
            })
          })
        )

        // Give the browser a frame so layout/SVG (QR) paints fully.
        await new Promise((resolve) =>
          requestAnimationFrame(() => requestAnimationFrame(resolve))
        )

        const canvas = await html2canvas(element, {
          scale: 4,
          backgroundColor: '#ffffff',
          useCORS: true,
          allowTaint: false,
          logging: false,
          imageTimeout: 15000,
          scrollX: 0,
          scrollY: 0,
          // Capture the element's full scroll size, not clipped viewport.
          windowWidth: element.scrollWidth,
          windowHeight: element.scrollHeight,
        })

        if (!canvas.width || !canvas.height) {
          throw new Error('The QR label could not be captured.')
        }

        if (index > 0) {
          pdf.addPage([pageWidth, pageHeight], 'portrait')
        }

        const availableWidth = pageWidth - margin * 2
        const availableHeight = pageHeight - margin * 2

        // Fit by aspect ratio using the canvas's own dimensions.
        const aspect = canvas.width / canvas.height
        let imageWidth = availableWidth
        let imageHeight = imageWidth / aspect

        if (imageHeight > availableHeight) {
          imageHeight = availableHeight
          imageWidth = imageHeight * aspect
        }

        const x = (pageWidth - imageWidth) / 2
        const y = (pageHeight - imageHeight) / 2

        pdf.addImage(
          canvas.toDataURL('image/png'),
          'PNG',
          x,
          y,
          imageWidth,
          imageHeight
        )
      }

      pdf.save(`QR-Labels-${order.order_number}.pdf`)
    } catch (error) {
      console.error('QR PDF generation failed:', error)

      setError(
        'Could not create the complete QR PDF. Please try printing instead.'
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

      <div className="business-toolbar no-print">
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
            <option value="awaiting_payment">
              Awaiting payment
            </option>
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
                    {order.buyer_email} Ã‚Â·{' '}
                    {new Date(
                      order.created_at
                    ).toLocaleString()}
                  </p>
                </div>

                <div className="supplier-order-badges">
                  <span
                    className={`buyer-status ${order.status}`}
                  >
                    {order.status.replaceAll('_', ' ')}
                  </span>

                  <span
                    className={`buyer-status ${order.payment_status}`}
                  >
                    Payment: {order.payment_status}
                  </span>
                </div>
              </header>

              <div className="supplier-order-summary">
                <div className="supplier-order-summary-info">
                  <span>
                    {(order.items || []).length} product
                    {(order.items || []).length === 1 ? '' : 's'}
                  </span>
                  <strong>
                    Total: {formatPrice(order.total, order.currency)}
                  </strong>
                </div>

                <button
                  type="button"
                  className="supplier-order-toggle"
                  aria-expanded={Boolean(expandedOrders[order.order_number])}
                  aria-controls={`order-details-${order.order_number}`}
                  onClick={() => toggleOrderDetails(order.order_number)}
                >
                  {expandedOrders[order.order_number]
                    ? 'Hide Details'
                    : 'View Details'}
                  <span aria-hidden="true">
                    {expandedOrders[order.order_number] ? '−' : '+'}
                  </span>
                </button>
              </div>

              {expandedOrders[order.order_number] && (
                <div
                  className="supplier-order-details"
                  id={`order-details-${order.order_number}`}
                >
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
                      <h4>
                        {item.product_name || 'Product'}
                      </h4>

                      <p className="supplier-order-product-sku">
                        SKU: {item.sku || 'N/A'}
                      </p>

                      {item.category_name && (
                        <p>
                          Category: {item.category_name}
                        </p>
                      )}

                      {item.color_name && (
                        <p>
                          Color: {item.color_name}
                        </p>
                      )}

                      {item.variant_sku && (
                        <p>
                          Variant SKU: {item.variant_sku}
                        </p>
                      )}

                      {(order.status === 'processing' ||
                        order.status === 'shipped' ||
                        order.status === 'delivered') && (
                        <p className="supplier-delivery-progress">
                          Delivered: {item.delivered_quantity ?? 0} /{' '}
                          {item.shipped_quantity ??
                            item.quantity ??
                            0}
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
                        {formatPrice(
                          item.unit_price,
                          order.currency
                        )}
                      </strong>
                    </div>

                    <div className="supplier-order-product-subtotal">
                      <span>Subtotal</span>
                      <strong>
                        {formatPrice(
                          item.line_total,
                          order.currency
                        )}
                      </strong>
                    </div>
                  </div>
                ))}
              </div>

              <div className="supplier-order-footer">
                {order.payment_status === 'refund_required' && (
                  <span
                    className="form-message error"
                    role="alert"
                  >
                    Chapa reports a successful payment for a
                    cancelled order. Refund action is required.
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
                        {qrLabels[order.order_number].length}{' '}
                        product labels available. Attach each label to
                        its matching product.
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
                        disabled={
                          busyOrder === order.order_number
                        }
                        onClick={() =>
                          downloadQrLabels(order)
                        }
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
                    {qrLabels[order.order_number].map(
                      (label) => {
                        const normalize = (value) =>
                          String(value || '').trim().toLowerCase()

                        const labelSku = normalize(label.sku)
                        const labelName = normalize(label.product_name)
                        const labelColor = normalize(label.color)

                        const matchingItem = [...(order.items || [])]
                          .filter((item) => {
                            const skuMatch =
                              labelSku &&
                              [item.sku, item.variant_sku].some(
                                (sku) => normalize(sku) === labelSku
                              )

                            const nameMatch =
                              labelName &&
                              normalize(item.product_name) === labelName

                            return skuMatch || nameMatch
                          })
                          .sort((a, b) => {
                            const score = (item) => {
                              let value = 0

                              if (
                                labelSku &&
                                [item.sku, item.variant_sku].some(
                                  (sku) => normalize(sku) === labelSku
                                )
                              ) value += 4

                              if (
                                labelName &&
                                normalize(item.product_name) === labelName
                              ) value += 2

                              if (
                                labelColor &&
                                normalize(item.color_name) === labelColor
                              ) value += 3

                              return value
                            }

                            return score(b) - score(a)
                          })[0]

                        return (
                          <article
                            className="supplier-qr-label"
                            data-order-number={order.order_number}
                            key={`${order.order_number}-${label.token}`}
                          >
                            <div className="supplier-qr-brand">
  <strong>SUPPLIER DELIVERY RECEIPT</strong>
  <span>PRODUCT IDENTIFICATION LABEL</span>
</div>

<strong className="supplier-qr-buyer">
  {order.buyer_company_name || 'Buyer'}
</strong>

                            {matchingItem?.product_image && (
                              <img
                                className="supplier-qr-product-photo"
                                src={matchingItem.product_image}
                                alt={label.product_name || 'Ordered product'}
                              />
                            )}
                            <span>
                              Product: {label.product_name}
                            </span>

                            <span>
                              SKU: {label.sku || 'N/A'}
                            </span>

                            {label.color && (
                              <span>
                                Color: {label.color}
                              </span>
                            )}

                            <span>
                              Quantity: {label.quantity || label.shipped_quantity || label.ordered_quantity || 1}
                            </span>

                            <small>
                              Order: {order.order_number}
                            </small>

                            <QRCode
                              value={label.token}
                              size={220}
                            />
                          </article>
                        )
                      }
                    )}
                  </div>
                </div>
              )}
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