export default function ProductPageHeader({ count, onAdd, onImport }) {
  return (
    <div className="section-heading">
      <div>
        <h2>Product Management</h2>
        <p>Manage wholesale catalog details, prices, images, and product availability.</p>
      </div>
      <div className="catalog-heading-actions">
        <span className="workspace-label">{count} PRODUCTS</span>
        <button type="button" className="secondary-button" onClick={onImport}>
          Import Products
        </button>
        <button type="button" className="primary-button" onClick={onAdd}>
          Add Product
        </button>
      </div>
    </div>
  )
}
