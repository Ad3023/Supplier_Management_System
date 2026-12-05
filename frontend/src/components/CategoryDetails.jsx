export default function CategoryDetails({ category, onClose }) {
  return (
    <section className="catalog-panel">
      <div className="section-heading">
        <div>
          <h3>{category.name}</h3>
          <p>{category.description || 'No description provided.'}</p>
        </div>
        <button type="button" className="secondary-button" onClick={onClose}>Close</button>
      </div>
      <p>Assigned products: {category.product_count}</p>
      <p>Status: {category.is_active ? 'Active' : 'Inactive'}</p>
    </section>
  )
}
