export default function CategoryTable({
  categories,
  busyCategory,
  onView,
  onEdit,
  onToggle,
  onDelete,
}) {
  return (
    <div className="table-scroll">
      <table className="users-table categories-table">
        <thead>
          <tr>
            <th>Category</th>
            <th>Description</th>
            <th>Products</th>
            <th>Status</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {categories.map((category) => (
            <tr key={category.id}>
              <td><strong>{category.name}</strong></td>
              <td>{category.description || '—'}</td>
              <td>{category.product_count}</td>
              <td>
                <span className={`product-status ${category.is_active ? 'active' : 'inactive'}`}>
                  {category.is_active ? 'Active' : 'Inactive'}
                </span>
              </td>
              <td>
                <div className="product-actions">
                  <button
                    type="button"
                    className="secondary-button compact-button"
                    onClick={() => onView(category)}
                  >
                    View
                  </button>
                  <button
                    type="button"
                    className="secondary-button compact-button"
                    onClick={() => onEdit(category)}
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    className="secondary-button compact-button"
                    disabled={busyCategory === category.id}
                    onClick={() => onToggle(category)}
                  >
                    {category.is_active ? 'Deactivate' : 'Activate'}
                  </button>
                  <button
                    type="button"
                    className="secondary-button compact-button danger-button"
                    disabled={busyCategory === category.id || category.product_count > 0}
                    title={category.product_count ? 'Products are assigned to this category' : ''}
                    onClick={() => onDelete(category)}
                  >
                    Delete
                  </button>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
