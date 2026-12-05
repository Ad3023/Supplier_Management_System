import CategoryTable from './CategoryTable.jsx'

export default function CategoryListContent({
  loading,
  loadError,
  categories,
  filtersActive,
  busyCategory,
  onRetry,
  onAdd,
  onView,
  onEdit,
  onToggle,
  onDelete,
}) {
  if (loading) return <p className="empty-state" role="status">Loading categories…</p>
  if (loadError && categories.length === 0) {
    return (
      <button type="button" className="secondary-button" onClick={onRetry}>
        Retry loading categories
      </button>
    )
  }
  if (categories.length === 0) {
    return (
      <div className="empty-state">
        {filtersActive ? (
          'No categories match these filters.'
        ) : (
          <>
            <p>No product categories have been created.</p>
            <button type="button" className="primary-button" onClick={onAdd}>
              Add the first category
            </button>
          </>
        )}
      </div>
    )
  }
  return (
    <CategoryTable
      categories={categories}
      busyCategory={busyCategory}
      onView={onView}
      onEdit={onEdit}
      onToggle={onToggle}
      onDelete={onDelete}
    />
  )
}
