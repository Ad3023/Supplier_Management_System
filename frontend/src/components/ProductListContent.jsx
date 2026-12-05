import ProductTable from './ProductTable.jsx'

export default function ProductListContent({
  loading,
  loadError,
  products,
  filtersActive,
  busyProduct,
  onRetry,
  onAdd,
  onView,
  onEdit,
  onToggle,
  onDelete,
}) {
  if (loading) return <p className="empty-state" role="status">Loading products…</p>
  if (loadError && products.length === 0) {
    return (
      <button type="button" className="secondary-button" onClick={onRetry}>
        Retry loading products
      </button>
    )
  }
  if (products.length === 0) {
    return (
      <div className="empty-state">
        {filtersActive ? (
          'No products match these filters.'
        ) : (
          <>
            <p>No products have been added to the supplier catalog.</p>
            <button type="button" className="primary-button" onClick={onAdd}>
              Add the first product
            </button>
          </>
        )}
      </div>
    )
  }
  return (
    <ProductTable
      products={products}
      busyProduct={busyProduct}
      onView={onView}
      onEdit={onEdit}
      onToggle={onToggle}
      onDelete={onDelete}
    />
  )
}
