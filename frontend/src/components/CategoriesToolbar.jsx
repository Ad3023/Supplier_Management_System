export default function CategoriesToolbar({
  searchInput,
  activeFilter,
  onSearchInputChange,
  onSearch,
  onActiveChange,
}) {
  return (
    <div className="business-toolbar">
      <form className="buyer-search" onSubmit={onSearch}>
        <label className="sr-only" htmlFor="category-search">Search categories</label>
        <input
          id="category-search"
          value={searchInput}
          onChange={(event) => onSearchInputChange(event.target.value)}
          placeholder="Search category name or description"
        />
        <button type="submit" className="secondary-button">Search</button>
      </form>
      <label className="buyer-status-filter">
        <span>Status</span>
        <select value={activeFilter} onChange={(event) => onActiveChange(event.target.value)}>
          <option value="">All statuses</option>
          <option value="true">Active</option>
          <option value="false">Inactive</option>
        </select>
      </label>
    </div>
  )
}
