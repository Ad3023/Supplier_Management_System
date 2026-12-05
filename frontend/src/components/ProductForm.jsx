import { useEffect, useState } from 'react'
import ProductImage from './ProductImage.jsx'
import { getApiErrorMessage } from '../services/api.js'

const MAX_IMAGE_SIZE = 5 * 1024 * 1024

function initialValues(product) {
  return {
    name: product?.name || '',
    sku: product?.sku || '',
    category: product ? String(product.category) : '',
    description: product?.description || '',
    wholesale_price: product?.wholesale_price || '',
    minimum_order_quantity: product?.minimum_order_quantity || 1,
    is_published: Boolean(product?.is_published),
    initial_stock: 0,
  }
}

export default function ProductForm({ mode, product, categories, onSave, onCancel }) {
  const [values, setValues] = useState(() => initialValues(product))
  const [imageFile, setImageFile] = useState(null)
  const [imagePreviewUrl, setImagePreviewUrl] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const isCreate = mode === 'create'

  useEffect(() => () => {
    if (imagePreviewUrl) URL.revokeObjectURL(imagePreviewUrl)
  }, [imagePreviewUrl])

  function update(field, value) {
    setValues((current) => ({ ...current, [field]: value }))
  }

  function chooseImage(event) {
    const file = event.target.files?.[0]
    setError('')
    if (!file) return
    if ((file.type && !file.type.startsWith('image/')) || file.size > MAX_IMAGE_SIZE) {
      event.target.value = ''
      setImageFile(null)
      setImagePreviewUrl('')
      setError(
        file.size > MAX_IMAGE_SIZE
          ? 'Choose an image that is 5 MB or smaller.'
          : 'Choose a valid image file.',
      )
      return
    }
    setImageFile(file)
    setImagePreviewUrl(URL.createObjectURL(file))
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    const payload = new FormData()
    Object.entries(values).forEach(([field, value]) => {
      if (field !== 'initial_stock' || isCreate) payload.append(field, String(value))
    })
    if (imageFile) payload.append('image', imageFile)

    try {
      await onSave(payload)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="catalog-panel">
      <div className="section-heading">
        <div>
          <h3>{isCreate ? 'Add product' : `Edit ${product.name}`}</h3>
          <p>Product information is saved to the supplier catalog.</p>
        </div>
        <button type="button" className="secondary-button" onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </div>
      {error && <p className="form-message error" role="alert">{error}</p>}
      <form className="business-form" onSubmit={handleSubmit}>
        <div className="business-form-grid">
          <label className="auth-field">
            Product name
            <input
              name="name"
              maxLength={255}
              required
              value={values.name}
              onChange={(event) => update('name', event.target.value)}
            />
          </label>
          <label className="auth-field">
            SKU
            <input
              name="sku"
              maxLength={64}
              required
              value={values.sku}
              onChange={(event) => update('sku', event.target.value)}
            />
          </label>
          <label className="auth-field">
            Category
            <select
              name="category"
              required
              value={values.category}
              onChange={(event) => update('category', event.target.value)}
            >
              <option value="">Choose a category</option>
              {categories
                .filter((category) => (
                  category.is_active || String(category.id) === values.category
                ))
                .map((category) => (
                <option key={category.id} value={category.id} disabled={!category.is_active}>
                  {category.name}{category.is_active ? '' : ' (inactive)'}
                </option>
              ))}
            </select>
          </label>
          <label className="auth-field">
            Wholesale price (ETB)
            <input
              name="wholesale_price"
              type="number"
              min="0.01"
              step="0.01"
              required
              value={values.wholesale_price}
              onChange={(event) => update('wholesale_price', event.target.value)}
            />
          </label>
          <label className="auth-field">
            Minimum order quantity (MOQ)
            <input
              name="minimum_order_quantity"
              type="number"
              min="1"
              step="1"
              required
              value={values.minimum_order_quantity}
              onChange={(event) => update('minimum_order_quantity', event.target.value)}
            />
          </label>
          {isCreate && (
            <label className="auth-field">
              Initial physical stock
              <input
                name="initial_stock"
                type="number"
                min="0"
                step="1"
                value={values.initial_stock}
                onChange={(event) => update('initial_stock', event.target.value)}
              />
            </label>
          )}
          <label className="auth-field business-form-wide">
            Description
            <textarea
              name="description"
              rows="3"
              value={values.description}
              onChange={(event) => update('description', event.target.value)}
            />
          </label>
          <label className="publish-option business-form-wide">
            <input
              name="is_published"
              type="checkbox"
              checked={values.is_published}
              onChange={(event) => update('is_published', event.target.checked)}
            />
            <span>
              <strong>Publish in public catalog</strong>
              <small>Only active products in active categories are visible to visitors.</small>
            </span>
          </label>
          <label className="auth-field business-form-wide">
            Product image
            <input
              name="image"
              type="file"
              accept="image/*"
              onChange={chooseImage}
            />
          </label>
          {(imagePreviewUrl || product?.image) && (
            <div className="product-form-image business-form-wide">
              <ProductImage
                key={imagePreviewUrl || product.image}
                imageUrl={imagePreviewUrl || product.image}
                alt={`${product?.name || 'Product'} preview`}
                className="product-form-preview"
                placeholderClassName="product-form-preview product-form-preview-empty"
                placeholderText="Preview unavailable"
              />
              <span>{imageFile ? 'New image preview' : 'Current product image'}</span>
            </div>
          )}
        </div>
        <button className="primary-button business-submit" type="submit" disabled={saving}>
          {saving ? 'Saving…' : isCreate ? 'Create product' : 'Save changes'}
        </button>
      </form>
    </section>
  )
}
