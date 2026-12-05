import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import ProductImage from './ProductImage.jsx'
import { getApiErrorMessage, getPublicPromotions } from '../services/api.js'

function formatPrice(value) {
  return `${Number(value).toLocaleString('en-ET', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })} ETB`
}

export default function PublicPromotionsSection() {
  const [promotions, setPromotions] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    getPublicPromotions()
      .then((result) => {
        if (active) setPromotions(result.results)
      })
      .catch((requestError) => {
        if (active) setError(getApiErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  return (
    <section className="public-promotions" aria-labelledby="public-promotions-title">
      <div className="public-promotions-heading">
        <p className="eyebrow">CURRENT OFFERS</p>
        <h2 id="public-promotions-title">Promotions</h2>
        <p>Supplier offers currently available to business buyers.</p>
      </div>
      {loading && <p className="empty-state" role="status">Loading promotions…</p>}
      {!loading && error && <p className="form-message error" role="alert">{error}</p>}
      {!loading && !error && promotions.length === 0 && (
        <p className="empty-state">There are no active promotions at this time.</p>
      )}
      {!loading && !error && promotions.length > 0 && (
        <div className="public-promotion-grid">
          {promotions.map((promotion) => {
            const product = promotion.product
            return (
              <article className="public-promotion-card" key={promotion.id}>
                <ProductImage
                  imageUrl={promotion.banner_image || product?.image}
                  alt={product?.name || promotion.title}
                  className="public-promotion-image"
                  placeholderClassName="public-promotion-image public-product-image-empty"
                />
                <div className="public-promotion-copy">
                  <p className="public-promotion-label">Wholesale offer</p>
                  <h3>{promotion.title}</h3>
                  {promotion.offer_text && (
                    <p className="public-promotion-offer">{promotion.offer_text}</p>
                  )}
                  {promotion.description && <p>{promotion.description}</p>}
                  {product && (
                    <>
                      <p className="public-promotion-product">{product.name}</p>
                      <p className="public-product-price">{formatPrice(product.wholesale_price)}</p>
                      <p className="public-product-moq">
                        Minimum order: {Number(product.minimum_order_quantity).toLocaleString()} units
                      </p>
                      <Link className="primary-button" to={`/products/${product.id}`}>
                        View product offer
                      </Link>
                    </>
                  )}
                </div>
              </article>
            )
          })}
        </div>
      )}
    </section>
  )
}
