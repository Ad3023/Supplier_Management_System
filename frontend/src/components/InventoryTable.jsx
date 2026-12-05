function formatStock(value) {
  return Number(value || 0).toLocaleString()
}

const stockLabels = {
  in_stock: 'In stock',
  low_stock: 'Low stock',
  out_of_stock: 'Out of stock',
}

export default function InventoryTable({ rows, onEdit }) {
  return (
    <div className="table-scroll">
      <table className="users-table inventory-table">
        <thead>
          <tr>
            <th>Product</th>
            <th>SKU</th>
            <th>Category</th>
            <th>Physical stock</th>
            <th>Reserved stock</th>
            <th>Available stock</th>
            <th>Minimum level</th>
            <th>Status</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id}>
              <td><strong>{row.name}</strong></td>
              <td>{row.sku}</td>
              <td>{row.category_name}</td>
              <td>{formatStock(row.physical_stock)}</td>
              <td>{formatStock(row.reserved_stock)}</td>
              <td>{formatStock(row.available_stock)}</td>
              <td>{formatStock(row.minimum_stock_level)}</td>
              <td>
                <span className={`inventory-status ${row.stock_status}`}>
                  {stockLabels[row.stock_status] || row.stock_status}
                </span>
              </td>
              <td>
                <button
                  type="button"
                  className="secondary-button compact-button"
                  onClick={() => onEdit(row)}
                  aria-label={`Adjust stock for ${row.name}`}
                >
                  Adjust stock
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
