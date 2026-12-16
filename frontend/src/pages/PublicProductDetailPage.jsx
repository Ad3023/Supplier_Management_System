import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import ProductImage from '../components/ProductImage.jsx'
import {
  addBuyerCartItem,
  getApiErrorMessage,
  getPublicCatalogProduct,
} from '../services/api.js'

function formatPrice(value) {
  return `${Number(value).toLocaleString('en-ET', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} ETB`
}

export default function PublicProductDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [productState, setProductState] = useState({
    id: null,
    product: null,
    error: '',
  })
  const [cartError, setCartError] = useState('')
  const [adding, setAdding] = useState(false)
  const [selectedColorId, setSelectedColorId] = useState('')

  useEffect(() => {
    let active = true
    getPublicCatalogProduct(id)
      .then((result) => {
        if (active) {
          setProductState({ id, product: result, error: '' })
        }
      })
      .catch((requestError) => {
        if (active) {
          setProductState({
            id,
            product: null,
            error: getApiErrorMessage(requestError),
          })
        }
      })
    return () => {
      active = false
    }
  }, [id])

  useEffect(() => {
    setSelectedColorId('')
  }, [id])

  const loading = productState.id !== id
  const product = loading ? null : productState.product
  const error = loading ? '' : productState.error
  const colors = product?.colors || []
  const selectedColor = colors.find(
    (color) => String(color.id) === selectedColorId,
  )
  const displayedImage = selectedColor?.image || product?.image

  async function addToCart() {
    if (colors.length > 0 && !selectedColor) {
      setCartError('Please choose a product color.')
      return
    }

    const item = {
      product_id: product.id,
      quantity: product.minimum_order_quantity,
      ...(selectedColor ? { color_id: selectedColor.id } : {}),
    }
    setCartError('')
    setAdding(true)
    try {
      await addBuyerCartItem(item)
      navigate('/buyer/cart')
    } catch (requestError) {
      if ([401, 403].includes(requestError.response?.status)) {
        navigate('/buyer/login', { state: { pendingCartProduct: item } })
        return
      }
      setCartError(getApiErrorMessage(requestError))
    } finally {
      setAdding(false)
    }
  }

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
        <h1>Product details</h1>
      </section>

      <section className="public-catalog-content">
        {loading && <p className="empty-state" role="status">Loading product…</p>}
        {!loading && error && <p className="form-message error" role="alert">{error}</p>}
        {!loading && product && (
          <article className="public-product-detail-page">
            <ProductImage
              key={displayedImage || product.name}
              imageUrl={displayedImage}
              alt={`${product.name}${selectedColor ? ` - ${selectedColor.name}` : ''}`}
              className="public-product-detail-image"
              placeholderClassName="public-product-detail-image public-product-image-empty"
            />
            <div className="public-product-detail-copy">
              <p className="public-product-category">{product.category_name}</p>
              <h2>{product.name}</h2>
              <p className="public-product-full-description">
                {product.description || 'Product details available on request.'}
              </p>
              {colors.length > 0 && (
                <section className="public-product-colors">
                  <h3>Choose a color</h3>
                  <div className="public-product-color-options">
                    {colors.map((color) => (
                      <button
                        key={color.id}
                        type="button"
                        className={`public-product-color-option ${
                          selectedColorId === String(color.id) ? 'selected' : ''
                        }`}
                        onClick={() => {
                          setSelectedColorId(String(color.id))
                          setCartError('')
                        }}
                        aria-pressed={selectedColorId === String(color.id)}
                      >
                        <img src={color.image} alt="" />
                        <span>{color.name}</span>
                      </button>
                    ))}
                  </div>
                  {!selectedColor && (
                    <small>Please select a color before adding to cart.</small>
                  )}
                </section>
              )}

              <p className="public-product-price">{formatPrice(product.wholesale_price)}</p>
              <p><strong>Minimum order quantity:</strong> {product.minimum_order_quantity}</p>
              <p>
                <strong>Availability:</strong>{' '}
                <span className={product.is_available ? 'availability-available' : 'availability-unavailable'}>
                  {product.is_available ? 'In stock' : 'Currently unavailable'}
                </span>
              </p>
              {cartError && <p className="form-message error" role="alert">{cartError}</p>}
              <div className="public-product-detail-actions">
                <button
                  type="button"
                  className="primary-button"
                  disabled={!product.is_available || adding || (colors.length > 0 && !selectedColor)}
                  onClick={addToCart}
                >
                  {adding ? 'Adding to cart…' : product.is_available ? 'Add MOQ to cart' : 'Unavailable'}
                </button>
                <Link className="secondary-button" to="/products">Back to products</Link>
              </div>
            </div>
          </article>
        )}
      </section>
    </main>
  )
}
