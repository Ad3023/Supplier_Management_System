import { useEffect, useState } from 'react'
import QRCode from 'react-qr-code'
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

function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;')
}

function buildQrSvgMarkup(value, size = 220) {
  // react-qr-code renders an <svg>; read the already-rendered SVG
  // from the DOM if available, otherwise fall back to a placeholder.
  const svg = document.querySelector(
    `svg[data-qr-token="${CSS.escape(String(value))}"]`
  )

  if (svg) {
    return svg.outerHTML
  }

  return `<div style="font-size:12px;color:#b00;">QR unavailable</div>`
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

  // Build a clean, isolated print document for the order's QR labels.
  // Printing (or "Save as PDF" in the print dialog) avoids html2canvas
  // clipping, so the QR code is never cut.
  function printLabels(order) {
    const labels = qrLabels[order.order_number] || []

    if (!labels.length) {
      setError('No QR labels are available to print.')
      return
    }

    // Reuse the same matching logic as the on-screen labels so the
    // product photo shown on the label matches the printed one.
    const items = order.items || []

    const labelHtml = labels.map((label) => {
      const normalize = (value) =>
        String(value || '').trim().toLowerCase()

      const labelSku = normalize(label.sku)
      const labelName = normalize(label.product_name)
      const labelColor = normalize(label.color)

      const matchingItem = [...items]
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

      const qrSvg = document.querySelector(
        `.supplier-qr-label[data-order-number="${CSS.escape(
          String(order.order_number)
        )}"] svg[data-qr-token="${CSS.escape(String(label.token))}"]`
      )

      const qrMarkup = qrSvg
        ? qrSvg.outerHTML
        : `<div style="font-size:12px;color:#b00;">QR unavailable</div>`

      const photoMarkup = matchingItem?.product_image
        ? `<img class="photo" src="${escapeHtml(matchingItem.product_image)}" alt="${escapeHtml(label.product_name || 'Product')}" />`
        : ''

      const quantity =
        label.quantity ||
        label.shipped_quantity ||
        label.ordered_quantity ||
        1

      return `
        <article class="label">
          <div class="brand">
            <strong>SUPPLIER DELIVERY RECEIPT</strong>
            <span>PRODUCT IDENTIFICATION LABEL</span>
          </div>

          <strong class="buyer">
            ${escapeHtml(order.buyer_company_name || 'Buyer')}
          </strong>

          ${photoMarkup}

          <span>Product: ${escapeHtml(label.product_name || 'N/A')}</span>
          <span>SKU: ${escapeHtml(label.sku || 'N/A')}</span>
          ${label.color ? `<span>Color: ${escapeHtml(label.color)}</span>` : ''}
          <span>Quantity: ${escapeHtml(quantity)}</span>

          <small>Order: ${escapeHtml(order.order_number)}</small>

          <div class="qr-wrap">
            ${qrMarkup}
          </div>
        </article>
      `
    }).join('')

    const printWindow = window.open('', '_blank', 'width=900,height=1000')

    if (!printWindow) {
      setError('Please allow pop-ups to print QR labels.')
      return
    }

    printWindow.document.open()
    printWindow.document.write(`
      <!DOCTYPE html>
      <html>
        <head>
          <meta charset="utf-8" />
          <title>QR Labels - ${escapeHtml(order.order_number)}</title>
          <style>
            @page {
              size: 100mm 150mm;
              margin: 4mm;
            }

            * {
              box-sizing: border-box;
            }

            body {
              margin: 0;
              padding: 0;
              font-family: Arial, Helvetica, sans-serif;
              color: #111;
              background: #fff;
            }

            .labels {
              display: flex;
              flex-direction: column;
              gap: 0;
            }

            .label {
              width: 92mm;
              min-height: 142mm;
              padding: 4mm;
              margin: 0 auto;
              display: flex;
              flex-direction: column;
              align-items: center;
              justify-content: flex-start;
              gap: 2mm;
              text-align: center;
              border: 1px dashed #999;
              page-break-after: always;
              break-after: page;
              overflow: visible;
            }

            .label:last-child {
              page-break-after: auto;
              break-after: auto;
            }

            .brand {
              display: flex;
              flex-direction: column;
              gap: 1mm;
            }

            .brand strong {
              font-size: 11px;
              letter-spacing: 0.4px;
            }

            .brand span {
              font-size: 8px;
              letter-spacing: 0.3px;
              color: #333;
            }

            .buyer {
              font-size: 11px;
            }

            .photo {
              width: 28mm;
              height: 28mm;
              object-fit: contain;
              border: 1px solid #ddd;
              border-radius: 6px;
              padding: 1mm;
            }

            .label > span {
              font-size: 10px;
            }

            .label > small {
              font-size: 9px;
              word-break: break-all;
            }

            .qr-wrap {
              margin-top: 2mm;
              display: flex;
              align-items: center;
              justify-content: center;
              width: 60mm;
              height: 60mm;
            }

            .qr-wrap svg {
              width: 60mm !important;
              height: 60mm !important;
              display: block;
              shape-rendering: crispEdges;
            }

            @media print {
              .label {
                border: none;
              }
            }
          </style>
        </head>
        <body>
          <div class="labels">
            ${labelHtml}
          </div>

          <script>
            (function () {
              var images = Array.prototype.slice.call(document.images);
              var loaded = images.map(function (img) {
                if (img.complete && img.naturalWidth > 0) return Promise.resolve();
                return new Promise(function (resolve) {
                  img.addEventListener('load', resolve, { once: true });
                  img.addEventListener('error', resolve, { once: true });
                });
              });

              Promise.all(loaded).then(function () {
                return new Promise(function (resolve) {
                  requestAnimationFrame(function () {
                    requestAnimationFrame(resolve);
                  });
                });
              }).then(function () {
                window.focus();
                window.print();
              });
            })();
          </script>
        </body>
      </html>
    `)
    printWindow.document.close()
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
                    {order.buyer_email} ·{' '}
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
                            onClick={() => printLabels(order)}
                          >
                            Print / Save QR Labels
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

                                <div data-qr-token={label.token}>
                                  <QRCode
                                    value={label.token}
                                    size={220}
                                  />
                                </div>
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