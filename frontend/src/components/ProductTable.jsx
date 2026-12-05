import ProductImage from './ProductImage.jsx'

function formatStock(value) {
  return Number(value || 0).toLocaleString()
}

function formatPrice(value) {
  return `${Number(value).toLocaleString('en-ET', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} ETB`
}

export default function ProductTable({
  products,
  busyProduct,
  onView,
  onEdit,
  onToggle,
  onDelete,
}) {
  return (
    <div className="table-scroll">
      <table className="users-table products-table">
        <thead>
          <tr>
            <th>Product</th>
            <th>SKU</th>
            <th>Category</th>
            <th>Wholesale price</th>
            <th>MOQ</th>
            <th>Available stock</th>
            <th>Status</th>
            <th>Publication</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {products.map((product) => (
            <tr key={product.id}>
              <td className="product-cell">
                <ProductImage
                  key={product.image || 'no-image'}
                  imageUrl={product.image}
                  alt={product.name}
                  className="product-thumbnail"
                  placeholderClassName="product-thumbnail product-thumbnail-empty"
                />
                <span>
                  <strong>{product.name}</strong>
                  <small className="product-subtext">
                    {product.description || 'No description provided.'}
                  </small>
                </span>
              </td>
              <td>{product.sku}</td>
              <td>{product.category_name}</td>
              <td>{formatPrice(product.wholesale_price)}</td>
              <td>{formatStock(product.minimum_order_quantity)}</td>
              <td>{formatStock(product.available_stock)}</td>
              <td>
                <span className={`product-status ${product.status}`}>
                  {product.status}
                </span>
              </td>
              <td>
                <span className={`product-status ${product.is_published ? 'active' : 'inactive'}`}>
                  {product.is_published ? 'Published' : 'Unpublished'}
                </span>
              </td>
              <td>
                <div className="product-actions">
                  <button
                    className="secondary-button compact-button"
                    type="button"
                    onClick={() => onView(product)}
                  >
                    View
                  </button>
                  <button
                    className="secondary-button compact-button"
                    type="button"
                    onClick={() => onEdit(product)}
                  >
                    Edit
                  </button>
                  <button
                    className="secondary-button compact-button"
                    type="button"
                    disabled={busyProduct === product.id}
                    onClick={() => onToggle(product)}
                  >
                    {product.status === 'active' ? 'Deactivate' : 'Activate'}
                  </button>
                  <button
                    className="secondary-button compact-button danger-button"
                    type="button"
                    disabled={busyProduct === product.id}
                    onClick={() => onDelete(product)}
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

