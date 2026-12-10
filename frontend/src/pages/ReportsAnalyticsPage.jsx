import { useEffect, useState } from 'react'
import { getApiErrorMessage, getReportsAnalytics } from '../services/api.js'

const money = (value, currency) =>
  new Intl.NumberFormat('en-US', {
    style: 'currency',
    currency: currency || 'ETB',
    maximumFractionDigits: 2,
  }).format(Number(value || 0))

export default function ReportsAnalyticsPage() {
  const [period, setPeriod] = useState('30d')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function loadReport(selectedPeriod = period) {
    setLoading(true)
    setError('')
    try {
      const params = selectedPeriod === 'custom'
        ? { period: 'custom', start_date: startDate, end_date: endDate }
        : { period: selectedPeriod }
      setReport(await getReportsAnalytics(params))
    } catch (err) {
      setError(getApiErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (period !== 'custom') loadReport(period)
  }, [period])

  const currencies = report?.revenue_by_currency || []
  const trend = report?.sales_trend || []
  const maxRevenue = Math.max(1, ...trend.map((item) => Number(item.revenue)))

  const statusEntries = Object.entries(report?.status_counts || {})
    .filter(([, count]) => Number(count) > 0)
  const statusTotal = statusEntries.reduce((sum, [, count]) => sum + Number(count), 0)
  const chartColors = ['#e0a52e', '#2563eb', '#16a34a', '#8b5cf6', '#ef4444', '#64748b']
  let chartProgress = 0
  const statusGradient = statusTotal
    ? statusEntries.map(([, count], index) => {
        const start = chartProgress
        chartProgress += Number(count) / statusTotal * 100
        return `${chartColors[index % chartColors.length]} ${start}% ${chartProgress}%`
      }).join(', ')
    : '#e5eaf1 0% 100%'


  return (
    <section className="reports-page">
      <div className="reports-heading">
        <div>
          <h2>Business performance</h2>
          <p>Analyze real orders, paid sales, and product performance.</p>
        </div>
        <button type="button" onClick={() => loadReport()} disabled={loading}>
          Refresh report
        </button>
      </div>

      <div className="reports-filters">
        <label>
          Reporting period
          <select value={period} onChange={(e) => setPeriod(e.target.value)}>
            <option value="today">Today</option>
            <option value="7d">Last 7 days</option>
            <option value="30d">Last 30 days</option>
            <option value="90d">Last 90 days</option>
            <option value="custom">Custom range</option>
          </select>
        </label>
        {period === 'custom' && (
          <>
            <label>Start date
              <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
            </label>
            <label>End date
              <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
            </label>
            <button type="button" disabled={!startDate || !endDate || loading} onClick={() => loadReport('custom')}>
              Apply dates
            </button>
          </>
        )}
      </div>

      {error && <p className="form-message error" role="alert">{error}</p>}
      {loading && <p>Loading reports...</p>}

      {!loading && report && (
        <>
          <div className="reports-summary-grid">
            {[
              ['Total orders', report.summary.total_orders],
              ['Paid orders', report.summary.paid_orders],
              ['Pending payments', report.summary.pending_orders],
              ['Delivered orders', report.summary.completed_orders],
            ].map(([label, value]) => (
              <article className="report-card" key={label}>
                <span>{label}</span>
                <strong>{value}</strong>
              </article>
            ))}
          </div>

          <section className="report-panel">
            <h3>Paid sales</h3>
            {currencies.length === 0 ? <p>No paid sales recorded.</p> : (
              <div className="reports-revenue-list">
                {currencies.map((item) => (
                  <article key={item.currency}>
                    <span>{item.currency} revenue</span>
                    <strong>{money(item.revenue, item.currency)}</strong>
                    <small>{item.orders} paid orders</small>
                  </article>
                ))}
              </div>
            )}
          </section>

          <div className="reports-two-columns">
            <section className="report-panel">
              <h3>Sales trend</h3>
              {trend.length === 0 ? <p>No paid sales in this period.</p> : (
                <div className="sales-trend-list">
                  {trend.map((item, index) => (
                    <div className="sales-trend-row" key={`${item.day}-${item.currency}-${index}`}>
                      <span>{item.day}</span>
                      <div className="sales-trend-track">
                        <div className="sales-trend-bar" style={{
                          width: `${Math.max(2, Number(item.revenue) / maxRevenue * 100)}%`,
                        }} />
                      </div>
                      <strong>{money(item.revenue, item.currency)}</strong>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="report-panel">
              <h3>Orders by status</h3>
              <div className="status-report-list">
                {Object.entries(report.status_counts).map(([status, count]) => (
                  <div key={status}>
                    <span>{status.replaceAll('_', ' ')}</span>
                    <strong>{count}</strong>
                  </div>
                ))}
              </div>
            </section>
          </div>

          <section className="report-panel">
            <h3>Best-selling products</h3>
            {report.top_products.length === 0 ? <p>No paid product sales recorded.</p> : (
              <div className="report-table-wrap">
                <table className="report-table">
                  <thead>
                    <tr><th>Product</th><th>SKU</th><th>Quantity sold</th><th>Sales value</th></tr>
                  </thead>
                  <tbody>
                    {report.top_products.map((product) => (
                      <tr key={`${product.sku}-${product.product_name}`}>
                        <td>{product.product_name}</td>
                        <td>{product.sku}</td>
                        <td>{product.quantity_sold}</td>
                        <td>{money(product.revenue)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
          <section className="reports-chart-grid">
            <article className="report-panel">
              <h3>Paid sales chart</h3>
              {trend.length === 0 ? <p>No paid sales available.</p> : (
                <div className="reports-column-chart">
                  {trend.slice(-14).map((item, index) => (
                    <div className="reports-column-item" key={`${item.day}-${item.currency}-${index}`}>
                      <strong>{money(item.revenue, item.currency)}</strong>
                      <div className="reports-column-track">
                        <div className="reports-column-bar" style={{
                          height: `${Math.max(4, Number(item.revenue) / maxRevenue * 160)}px`,
                        }} />
                      </div>
                      <span>{item.day.slice(5)}</span>
                    </div>
                  ))}
                </div>
              )}
            </article>

            <article className="report-panel">
              <h3>Order status chart</h3>
              {statusTotal === 0 ? <p>No orders recorded.</p> : (
                <div className="reports-donut-layout">
                  <div className="reports-donut" style={{
                    background: `conic-gradient(${statusGradient})`,
                  }}>
                    <div className="reports-donut-hole">
                      <strong>{statusTotal}</strong>
                      <span>Orders</span>
                    </div>
                  </div>
                  <div className="reports-chart-legend">
                    {statusEntries.map(([status, count], index) => (
                      <div key={status}>
                        <span className="reports-legend-dot" style={{
                          background: chartColors[index % chartColors.length],
                        }} />
                        <span>{status.replaceAll('_', ' ')}</span>
                        <strong>{count}</strong>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </article>
          </section>

          <p className="reports-date-range">
            Period: {report.start_date} to {report.end_date}
          </p>
        </>
      )}
    </section>
  )
}
