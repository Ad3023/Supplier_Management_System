function formatErrors(errors) {
  return Object.entries(errors || {})
    .map(([field, messages]) => `${field}: ${messages.join('; ')}`)
    .join(' ')
}

export default function ProductImportTable({
  rows,
  categories,
  onChange,
  onImageChange,
  onRemove,
}) {
  return (
    <div className="business-table-wrap product-import-table-wrap">
      <table className="business-table product-import-table">
        <thead>
          <tr>
            <th>Source row</th>
            <th>Product name</th>
            <th>SKU</th>
            <th>Category</th>
            <th>Wholesale price (ETB)</th>
            <th>MOQ</th>
            <th>Initial stock</th>
            <th>Description</th>
            <th>Image filename / upload</th>
            <th>Validation</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.client_id}>
              <td>{row.row_number}</td>
              <td>
                <input
                  aria-label={`Product name on row ${row.row_number}`}
                  value={row.name}
                  onChange={(event) => onChange(row.client_id, 'name', event.target.value)}
                />
              </td>
              <td>
                <input
                  aria-label={`SKU on row ${row.row_number}`}
                  value={row.sku}
                  onChange={(event) => onChange(row.client_id, 'sku', event.target.value)}
                />
              </td>
              <td>
                <select
                  aria-label={`Category on row ${row.row_number}`}
                  value={row.category}
                  onChange={(event) => {
                    const category = categories.find(
                      (item) => String(item.id) === event.target.value,
                    )
                    onChange(row.client_id, 'category', event.target.value)
                    onChange(row.client_id, 'category_name', category?.name || '')
                  }}
                >
                  <option value="">Choose category</option>
                  {categories.filter((item) => item.is_active).map((category) => (
                    <option key={category.id} value={category.id}>{category.name}</option>
                  ))}
                </select>
              </td>
              <td>
                <input
                  aria-label={`Wholesale price on row ${row.row_number}`}
                  value={row.wholesale_price}
                  onChange={(event) => (
                    onChange(row.client_id, 'wholesale_price', event.target.value)
                  )}
                />
              </td>
              <td>
                <input
                  aria-label={`MOQ on row ${row.row_number}`}
                  value={row.minimum_order_quantity}
                  onChange={(event) => (
                    onChange(row.client_id, 'minimum_order_quantity', event.target.value)
                  )}
                />
              </td>
              <td>
                <input
                  aria-label={`Initial stock on row ${row.row_number}`}
                  value={row.initial_stock}
                  onChange={(event) => onChange(row.client_id, 'initial_stock', event.target.value)}
                />
              </td>
              <td>
                <textarea
                  aria-label={`Description on row ${row.row_number}`}
                  rows="2"
                  value={row.description}
                  onChange={(event) => onChange(row.client_id, 'description', event.target.value)}
                />
              </td>
              <td>
                <input
                  aria-label={`Image filename on row ${row.row_number}`}
                  value={row.image_filename}
                  onChange={(event) => (
                    onChange(row.client_id, 'image_filename', event.target.value)
                  )}
                  placeholder="Optional"
                />
                <input
                  aria-label={`Image upload for row ${row.row_number}`}
                  type="file"
                  accept="image/*"
                  onChange={(event) => onImageChange(row.client_id, event.target.files?.[0] || null)}
                />
                {row.imageFile && <small>{row.imageFile.name} attached to this row</small>}
                {row.imageFile && (
                  <button
                    className="inline-action danger"
                    type="button"
                    onClick={() => onImageChange(row.client_id, null)}
                  >
                    Remove image
                  </button>
                )}
                {!row.imageFile && row.image_filename && (
                  <small>Select this image file separately to upload it.</small>
                )}
              </td>
              <td>
                <span className={`product-import-status ${row.is_valid ? 'ready' : 'invalid'}`}>
                  {row.is_valid ? 'Ready' : 'Needs review'}
                </span>
                {!row.is_valid && <small>{formatErrors(row.errors)}</small>}
              </td>
              <td>
                <button
                  className="inline-action danger"
                  type="button"
                  onClick={() => onRemove(row.client_id)}
                >
                  Remove
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
