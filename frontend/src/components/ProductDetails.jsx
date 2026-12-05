import ProductImage from './ProductImage.jsx'

function formatPrice(value) {
  return `${Number(value).toLocaleString('en-ET', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} ETB`
}

export default function ProductDetails({ product, onClose, onEdit }) {
  return (
    <section className="catalog-panel product-details">
      <div className="section-heading">
        <div>
          <h3>Product details</h3>
          <p>{product.name}</p>
        </div>
        <button type="button" className="secondary-button" onClick={onClose}>Close</button>
      </div>
      <div className="product-detail-content">
        <ProductImage
          key={product.image || 'no-image'}
          imageUrl={product.image}
          alt={product.name}
          className="product-detail-image"
          placeholderClassName="product-detail-image-empty"
          placeholderText="No product image"
        />
        <dl>
          <div><dt>SKU</dt><dd>{product.sku}</dd></div>
          <div><dt>Category</dt><dd>{product.category_name}</dd></div>
          <div><dt>Wholesale price</dt><dd>{formatPrice(product.wholesale_price)}</dd></div>
          <div><dt>Minimum order quantity</dt><dd>{product.minimum_order_quantity}</dd></div>
          <div><dt>Physical stock</dt><dd>{product.physical_stock}</dd></div>
          <div><dt>Reserved stock</dt><dd>{product.reserved_stock}</dd></div>
          <div><dt>Available stock</dt><dd>{product.available_stock}</dd></div>
          <div><dt>Status</dt><dd>{product.status}</dd></div>
          <div><dt>Publication</dt><dd>{product.is_published ? 'Published' : 'Unpublished'}</dd></div>
          <div className="product-detail-description">
            <dt>Description</dt><dd>{product.description || 'No description provided.'}</dd>
          </div>
        </dl>
      </div>
      <button type="button" className="primary-button business-submit" onClick={() => onEdit(product)}>
        Edit product
      </button>
    </section>
  )
}

