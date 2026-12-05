import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import ProductImage from '../components/ProductImage.jsx'
import PublicPromotionsSection from '../components/PublicPromotionsSection.jsx'
import {
  addBuyerCartItem,
  getApiErrorMessage,
  getPublicCatalogCategories,
  getPublicCatalogProducts,
} from '../services/api.js'

function formatPrice(value) {
  return `${Number(value).toLocaleString('en-ET', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} ETB`
}

export default function PublicCatalogPage() {
  const navigate = useNavigate()
  const [categories, setCategories] = useState([])
  const [products, setProducts] = useState([])
  const [category, setCategory] = useState('')
  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')
  const [selectedProduct, setSelectedProduct] = useState(null)
  const [page, setPage] = useState(1)
  const [pageInfo, setPageInfo] = useState({ count: 0 })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [categoryError, setCategoryError] = useState('')
  const [cartNotice, setCartNotice] = useState('')
  const [cartError, setCartError] = useState('')
  const [addingProduct, setAddingProduct] = useState(null)

  useEffect(() => {
    let active = true
    getPublicCatalogCategories()
      .then((result) => {
        if (active) setCategories(Array.isArray(result) ? result : result.results)
      })
      .catch((requestError) => {
        if (active) setCategoryError(getApiErrorMessage(requestError))
      })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    let active = true
    getPublicCatalogProducts({
      page,
      page_size: 24,
      search: search || undefined,
      category: category || undefined,
    })
      .then((result) => {
        if (!active) return
        setProducts(result.results)
        setPageInfo({ count: result.count })
        setError('')
      })
      .catch((requestError) => {
        if (!active) return
        setProducts([])
        setPageInfo({ count: 0 })
        setError(getApiErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [page, search, category])

  function applySearch(event) {
    event.preventDefault()
    if (searchInput.trim() !== search || page !== 1) setLoading(true)
    setPage(1)
    setSearch(searchInput.trim())
  }

  async function addToCart(product) {
    setCartError('')
    setCartNotice('')
    setAddingProduct(product.id)
    const item = {
      product_id: product.id,
      quantity: product.minimum_order_quantity,
    }
    try {
      await addBuyerCartItem(item)
      setCartNotice(`${product.name} added to your cart.`)
    } catch (requestError) {
      if ([401, 403].includes(requestError.response?.status)) {
        navigate('/buyer/login', { state: { pendingCartProduct: item } })
        return
      }
      setCartError(getApiErrorMessage(requestError))
    } finally {
      setAddingProduct(null)
    }
  }

  const pageCount = Math.max(1, Math.ceil(pageInfo.count / 24))

  return (
    <main className="public-catalog">
      <header className="public-catalog-header">
        <Link className="public-catalog-brand" to="/">Wholesale catalog</Link>
        <nav aria-label="Account navigation">
          <Link to="/register">Business Register</Link>
          <Link to="/buyer/login">Business Login</Link>
          <Link to="/buyer/cart">Cart</Link>
          <Link className="primary-button" to="/login">Supplier Login</Link>
        </nav>
      </header>

      <section className="public-catalog-intro">
        <p className="eyebrow">BUSINESS-TO-BUSINESS WHOLESALE</p>
        <h1>Explore the catalog</h1>
        <p>Browse published wholesale products, compare prices, and review minimum order quantities.</p>
      </section>

      <PublicPromotionsSection />

      <section className="public-catalog-content" aria-label="Wholesale products">
        <form className="public-catalog-filters" onSubmit={applySearch}>
          <label>
            <span>Search products</span>
            <input
              type="search"
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
              placeholder="Search by name, description, or category"
            />
          </label>
          <label>
            <span>Category</span>
            <select
              value={category}
              onChange={(event) => {
                setLoading(true)
                setPage(1)
                setCategory(event.target.value)
              }}
            >
              <option value="">All categories</option>
              {categories.map((item) => (
                <option key={item.id} value={item.id}>{item.name}</option>
              ))}
            </select>
          </label>
          <button className="primary-button" type="submit">Search</button>
        </form>

        {categoryError && <p className="form-message error" role="alert">{categoryError}</p>}
        {error && <p className="form-message error" role="alert">{error}</p>}
        {cartError && <p className="form-message error" role="alert">{cartError}</p>}
        {cartNotice && (
          <p className="form-message success" role="status">
            {cartNotice} <Link to="/buyer/cart">View cart</Link>
          </p>
        )}
        {!error && loading && <p className="empty-state" role="status">Loading products…</p>}
        {!error && !loading && products.length === 0 && (
          <p className="empty-state">
            {search || category
              ? 'No published products match your search.'
              : 'No published products are available yet. Please check back soon.'}
          </p>
        )}

        {!loading && products.length > 0 && (
          <>
            <p className="public-catalog-count">{pageInfo.count} wholesale products</p>
            <div className="public-product-grid">
              {products.map((product) => (
                <article className="public-product-card" key={product.id}>
                  <ProductImage
                    imageUrl={product.image}
                    alt={product.name}
                    className="public-product-image"
                    placeholderClassName="public-product-image public-product-image-empty"
                  />
                  <div className="public-product-copy">
                    <p className="public-product-category">{product.category_name}</p>
                    <h2>{product.name}</h2>
                    <p className="public-product-description">
                      {product.description || 'Product details available on request.'}
                    </p>
                    <p className="public-product-price">{formatPrice(product.wholesale_price)}</p>
                    <p className="public-product-moq">
                      Minimum order: {Number(product.minimum_order_quantity).toLocaleString()} units
                    </p>
                    <p className={`public-product-availability ${product.is_available ? 'available' : 'unavailable'}`}>
                      {product.is_available ? 'In stock' : 'Currently unavailable'}
                    </p>
                    <button
                      type="button"
                      className="secondary-button"
                      aria-expanded={selectedProduct?.id === product.id}
                      onClick={() => setSelectedProduct(
                        selectedProduct?.id === product.id ? null : product,
                      )}
                    >
                      {selectedProduct?.id === product.id ? 'Hide details' : 'View details'}
                    </button>
                    <Link className="secondary-button" to={`/products/${product.id}`}>
                      Open product page
                    </Link>
                    <button
                      type="button"
                      className="primary-button public-add-cart-button"
                      disabled={!product.is_available || addingProduct === product.id}
                      onClick={() => addToCart(product)}
                    >
                      {addingProduct === product.id
                        ? 'Adding…'
                        : product.is_available
                          ? 'Add MOQ to cart'
                          : 'Unavailable'}
                    </button>
                    {selectedProduct?.id === product.id && (
                      <div className="public-product-detail">
                        <h3>{product.name}</h3>
                        <p>{product.description || 'No additional description provided.'}</p>
                        <p><strong>Category:</strong> {product.category_name}</p>
                        <p><strong>Wholesale price:</strong> {formatPrice(product.wholesale_price)}</p>
                        <p><strong>Minimum order quantity:</strong> {product.minimum_order_quantity}</p>
                        <p><strong>Availability:</strong> {product.is_available ? 'In stock' : 'Currently unavailable'}</p>
                      </div>
                    )}
                  </div>
                </article>
              ))}
            </div>
            {pageCount > 1 && (
              <nav className="public-catalog-pagination" aria-label="Catalog pages">
                <button
                  type="button"
                  className="secondary-button"
                  disabled={page <= 1}
                  onClick={() => {
                    setLoading(true)
                    setPage((current) => current - 1)
                  }}
                >
                  Previous
                </button>
                <span>Page {page} of {pageCount}</span>
                <button
                  type="button"
                  className="secondary-button"
                  disabled={page >= pageCount}
                  onClick={() => {
                    setLoading(true)
                    setPage((current) => current + 1)
                  }}
                >
                  Next
                </button>
              </nav>
            )}
          </>
        )}
      </section>
      <footer className="public-catalog-footer">
        Looking to buy wholesale? <Link to="/register">Register your business</Link>
      </footer>
    </main>
  )
}
