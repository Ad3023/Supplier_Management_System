export default function ProductsToolbar({
  searchInput,
  categories,
  categoryFilter,
  statusFilter,
  onSearchInputChange,
  onSearch,
  onCategoryChange,
  onStatusChange,
}) {
  return (
    <div className="business-toolbar">
      <form className="buyer-search" onSubmit={onSearch}>
        <label className="sr-only" htmlFor="product-search">Search products</label>
        <input
          id="product-search"
          value={searchInput}
          onChange={(event) => onSearchInputChange(event.target.value)}
          placeholder="Search name, SKU, description"
        />
        <button type="submit" className="secondary-button">Search</button>
      </form>
      <label className="buyer-status-filter">
        <span>Category</span>
        <select value={categoryFilter} onChange={(event) => onCategoryChange(event.target.value)}>
          <option value="">All categories</option>
          {categories.map((category) => (
            <option key={category.id} value={category.id}>{category.name}</option>
          ))}
        </select>
      </label>
      <label className="buyer-status-filter">
        <span>Status</span>
        <select value={statusFilter} onChange={(event) => onStatusChange(event.target.value)}>
          <option value="">All statuses</option>
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
        </select>
      </label>
    </div>
  )
}
