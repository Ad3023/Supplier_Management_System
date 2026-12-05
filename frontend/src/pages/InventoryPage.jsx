import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import CatalogPagination from '../components/CatalogPagination.jsx'
import InventoryStockForm from '../components/InventoryStockForm.jsx'
import InventoryTable from '../components/InventoryTable.jsx'
import { getApiErrorMessage, getInventory, updateInventory } from '../services/api.js'

export default function InventoryPage() {
  const [rows, setRows] = useState([])
  const [page, setPage] = useState(1)
  const [pageInfo, setPageInfo] = useState({ count: 0, next: null, previous: null })
  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [success, setSuccess] = useState('')
  const [editingRow, setEditingRow] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    let active = true
    getInventory({
      page,
      search: search || undefined,
      stock_status: statusFilter || undefined,
    })
      .then((result) => {
        if (!active) return
        setRows(result.results)
        setPageInfo({ count: result.count, next: result.next, previous: result.previous })
        setLoadError('')
      })
      .catch((requestError) => {
        if (!active) return
        setLoadError(getApiErrorMessage(requestError))
        setRows([])
        setPageInfo({ count: 0, next: null, previous: null })
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [page, search, statusFilter, refreshKey])

  async function saveStock(productId, values) {
    await updateInventory(productId, values)
    setSuccess('Inventory updated.')
    setEditingRow(null)
    setLoading(true)
    setRefreshKey((current) => current + 1)
  }

  function applySearch(event) {
    event.preventDefault()
    setLoading(true)
    setPage(1)
    setSearch(searchInput.trim())
  }

  const filtersActive = Boolean(search || statusFilter)

  return (
    <section className="business-page">
      <div className="section-heading">
        <div>
          <h2>Inventory</h2>
          <p>Review physical, reserved, and available stock for catalog products.</p>
        </div>
        <div className="catalog-heading-actions">
          <span className="workspace-label">{pageInfo.count} PRODUCTS</span>
          <Link className="primary-button" to="/manage/products">Add product</Link>
        </div>
      </div>

      {success && <p className="form-message success" role="status">{success}</p>}
      {loadError && <p className="form-message error" role="alert">{loadError}</p>}
      {editingRow && (
        <InventoryStockForm
          key={editingRow.id}
          row={editingRow}
          onSave={saveStock}
          onCancel={() => setEditingRow(null)}
        />
      )}

      <div className="business-toolbar inventory-toolbar">
        <form className="buyer-search" onSubmit={applySearch}>
          <label className="sr-only" htmlFor="inventory-search">Search inventory</label>
          <input
            id="inventory-search"
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
            placeholder="Search product, SKU, or category"
          />
          <button className="secondary-button" type="submit">Search</button>
        </form>
        <label className="buyer-status-filter">
          <span>Stock status</span>
          <select
            value={statusFilter}
            onChange={(event) => {
              setLoading(true)
              setPage(1)
              setStatusFilter(event.target.value)
            }}
          >
            <option value="">All stock</option>
            <option value="in_stock">In stock</option>
            <option value="low_stock">Low stock</option>
            <option value="out_of_stock">Out of stock</option>
          </select>
        </label>
      </div>

      {loading ? (
        <p className="empty-state" role="status">Loading inventory…</p>
      ) : loadError ? (
        <button
          type="button"
          className="secondary-button"
          onClick={() => {
            setLoading(true)
            setRefreshKey((current) => current + 1)
          }}
        >
          Retry loading inventory
        </button>
      ) : rows.length ? (
        <InventoryTable rows={rows} onEdit={setEditingRow} />
      ) : (
        <div className="empty-state">
          {filtersActive ? (
            'No inventory records match these filters.'
          ) : (
            <>
              <p>No products are in inventory yet. Add a catalog product to create its inventory record.</p>
              <Link className="primary-button" to="/manage/products">Go to Product Management</Link>
            </>
          )}
        </div>
      )}

      <CatalogPagination
        page={page}
        pageInfo={pageInfo}
        loading={loading}
        onPageChange={(nextPage) => {
          setLoading(true)
          setPage(nextPage)
        }}
      />
    </section>
  )
}
