import { useEffect, useState } from 'react'
import ProductImage from './ProductImage.jsx'
import { getApiErrorMessage, getProductColors } from '../services/api.js'

const MAX_IMAGE_SIZE = 5 * 1024 * 1024

function initialValues(product) {
  return {
    name: product?.name || '',
    name_am: product?.name_am || '',
    sku: product?.sku || '',
    brand: product?.brand || '',
    tags: product?.tags || '',
    category: product ? String(product.category) : '',
    description: product?.description || '',
    wholesale_price: product?.wholesale_price || '',
    discount_price: product?.discount_price || '',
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
  const [colorOptions, setColorOptions] = useState([])
  const [removedColorIds, setRemovedColorIds] = useState([])
  const [loadingColors, setLoadingColors] = useState(false)
  const isCreate = mode === 'create'

  useEffect(() => () => {
    if (imagePreviewUrl) URL.revokeObjectURL(imagePreviewUrl)
  }, [imagePreviewUrl])

  useEffect(() => {
    if (!product?.id) return

    let active = true
    setLoadingColors(true)

    getProductColors(product.id)
      .then((data) => {
        if (!active) return
        const items = Array.isArray(data) ? data : (data.results || [])
        setColorOptions(items.map((color) => ({
          ...color,
          imageFile: null,
          previewUrl: '',
          changed: false,
        })))
      })
      .catch((requestError) => {
        if (active) setError(getApiErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setLoadingColors(false)
      })

    return () => {
      active = false
    }
  }, [product?.id])

  function addColor() {
    setColorOptions((current) => [
      ...current,
      {
        clientId: `${Date.now()}-${Math.random()}`,
        name: '',
        image: '',
        imageFile: null,
        previewUrl: '',
        changed: true,
      },
    ])
  }

  function updateColor(index, field, value) {
    setColorOptions((current) => current.map((color, colorIndex) => (
      colorIndex === index
        ? { ...color, [field]: value, changed: true }
        : color
    )))
  }

  function chooseColorImage(index, event) {
    const file = event.target.files?.[0]
    if (!file) return

    if (
      (file.type && !file.type.startsWith('image/')) ||
      file.size > MAX_IMAGE_SIZE
    ) {
      event.target.value = ''
      setError(
        file.size > MAX_IMAGE_SIZE
          ? 'Each color image must be 5 MB or smaller.'
          : 'Choose a valid image file for the color.',
      )
      return
    }

    setError('')
    const previewUrl = URL.createObjectURL(file)

    setColorOptions((current) => current.map((color, colorIndex) => {
      if (colorIndex !== index) return color
      if (color.previewUrl) URL.revokeObjectURL(color.previewUrl)
      return { ...color, imageFile: file, previewUrl, changed: true }
    }))
  }

  function removeColor(index) {
    setColorOptions((current) => {
      const color = current[index]
      if (color?.previewUrl) URL.revokeObjectURL(color.previewUrl)
      if (color?.id) {
        setRemovedColorIds((ids) => [...ids, color.id])
      }
      return current.filter((_, colorIndex) => colorIndex !== index)
    })
  }

  useEffect(() => {
    function handleKeyDown(event) {
      if (event.key === 'Escape' && !saving) onCancel()
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [onCancel, saving])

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

    if (imagePreviewUrl) URL.revokeObjectURL(imagePreviewUrl)
    setImageFile(file)
    setImagePreviewUrl(URL.createObjectURL(file))
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setSaving(true)
    setError('')

    const regularPrice = Number(values.wholesale_price)
    const discountPrice = values.discount_price === '' ? null : Number(values.discount_price)

    if (
      discountPrice !== null &&
      (!Number.isFinite(discountPrice) || discountPrice <= 0 || discountPrice >= regularPrice)
    ) {
      setError('Discount price must be greater than zero and lower than the regular price.')
      setSaving(false)
      return
    }

    const invalidColor = colorOptions.find((color) => (
      !color.name.trim() || (!color.id && !color.imageFile) ||
      (color.id && !color.image && !color.imageFile)
    ))

    if (invalidColor) {
      setError('Every color needs a name and an image.')
      setSaving(false)
      return
    }

    const colorNames = colorOptions.map((color) => color.name.trim().toLowerCase())
    if (new Set(colorNames).size !== colorNames.length) {
      setError('Each color must have a different name.')
      setSaving(false)
      return
    }

    const payload = new FormData()
    Object.entries(values).forEach(([field, value]) => {
      if (field !== 'initial_stock' || isCreate) {
        payload.append(field, String(value))
      }
    })
    if (imageFile) payload.append('image', imageFile)

    try {
      await onSave(payload, {
        colors: colorOptions,
        removedColorIds,
      })
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="product-editor-overlay">
      <section
        className="product-editor-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="product-editor-title"
      >
        <header className="product-editor-header">
          <div>
            <span className="product-editor-eyebrow">SUPPLIER CATALOG</span>
            <h2 id="product-editor-title">
              {isCreate ? 'New Product' : 'Edit Product'}
            </h2>
            <p>
              {isCreate
                ? 'Add product details to your catalog.'
                : 'Update the information for this product.'}
            </p>
          </div>
          <button
            type="button"
            className="product-editor-close"
            onClick={onCancel}
            disabled={saving}
            aria-label="Close product form"
          >
            ×
          </button>
        </header>

        {error && (
          <p className="form-message error product-editor-error" role="alert">
            {error}
          </p>
        )}

        <form className="product-editor-form" onSubmit={handleSubmit}>
          <div className="product-editor-fields">
            <label className="auth-field product-editor-wide">
              Product Name
              <input
                name="name"
                placeholder="Enter product name"
                maxLength={255}
                required
                value={values.name}
                onChange={(event) => update('name', event.target.value)}
              />
            </label>

            <label className="auth-field product-editor-wide">
              Amharic Product Name
              <input
                name="name_am"
                placeholder="የምርት ስም"
                maxLength={255}
                value={values.name_am}
                onChange={(event) => update('name_am', event.target.value)}
              />
            </label>

            <label className="auth-field">
              SKU
              <input
                name="sku"
                placeholder="Enter product SKU"
                maxLength={64}
                required
                value={values.sku}
                onChange={(event) => update('sku', event.target.value)}
              />
            </label>

            <label className="auth-field">
              Brand
              <input
                name="brand"
                placeholder="Enter brand name"
                maxLength={150}
                value={values.brand}
                onChange={(event) => update('brand', event.target.value)}
              />
            </label>

            <label className="auth-field">
              Price (ETB)
              <input
                name="wholesale_price"
                type="number"
                min="0.01"
                step="0.01"
                placeholder="0.00"
                required
                value={values.wholesale_price}
                onChange={(event) => update('wholesale_price', event.target.value)}
              />
            </label>

            <label className="auth-field">
              Discount Price (ETB)
              <input
                name="discount_price"
                type="number"
                min="0.01"
                step="0.01"
                placeholder="Optional"
                value={values.discount_price}
                onChange={(event) => update('discount_price', event.target.value)}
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
                    <option
                      key={category.id}
                      value={category.id}
                      disabled={!category.is_active}
                    >
                      {category.name}{category.is_active ? '' : ' (inactive)'}
                    </option>
                  ))}
              </select>
            </label>

            <label className="auth-field">
              Minimum Order Quantity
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

            <label className="auth-field product-editor-wide">
              Tags
              <input
                name="tags"
                maxLength={500}
                placeholder="Example: electronics, mobile, accessories"
                value={values.tags}
                onChange={(event) => update('tags', event.target.value)}
              />
              <small className="product-editor-hint">Separate tags with commas.</small>
            </label>

            <label className="auth-field product-editor-wide">
              Description
              <textarea
                name="description"
                rows="4"
                placeholder="Describe your product..."
                value={values.description}
                onChange={(event) => update('description', event.target.value)}
              />
            </label>

            {isCreate && (
              <label className="auth-field">
                Initial Physical Stock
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

            <label className="auth-field product-editor-wide">
              Product Image
              <input
                name="image"
                type="file"
                accept="image/*"
                onChange={chooseImage}
              />
              <small className="product-editor-hint">Maximum image size: 5 MB.</small>
            </label>

            {(imagePreviewUrl || product?.image) && (
              <div className="product-form-image product-editor-wide">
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

            <section className="product-editor-wide product-color-editor">
              <div className="product-color-editor-heading">
                <div>
                  <strong>Product Colors</strong>
                  <small>Add a separate image for each available color.</small>
                </div>
                <button
                  type="button"
                  className="secondary-button"
                  onClick={addColor}
                  disabled={saving || loadingColors}
                >
                  + Add Color
                </button>
              </div>

              {loadingColors && (
                <p className="product-editor-hint">Loading existing colors...</p>
              )}

              {!loadingColors && colorOptions.length === 0 && (
                <p className="product-editor-hint">
                  No color options added. Buyers can order this product without choosing a color.
                </p>
              )}

              {colorOptions.map((color, index) => (
                <div
                  className="product-color-row"
                  key={color.id || color.clientId}
                >
                  <label className="auth-field">
                    Color Name
                    <input
                      type="text"
                      maxLength={50}
                      placeholder="Example: Red"
                      required
                      value={color.name}
                      disabled={saving}
                      onChange={(event) => updateColor(index, 'name', event.target.value)}
                    />
                  </label>

                  <label className="auth-field">
                    Color Image
                    <input
                      type="file"
                      accept="image/*"
                      disabled={saving}
                      onChange={(event) => chooseColorImage(index, event)}
                    />
                    <small className="product-editor-hint">Maximum 5 MB.</small>
                  </label>

                  {(color.previewUrl || color.image) && (
                    <div className="product-color-preview">
                      <img
                        src={color.previewUrl || color.image}
                        alt={`${color.name || 'Color'} preview`}
                      />
                    </div>
                  )}

                  <button
                    type="button"
                    className="secondary-button product-color-remove"
                    onClick={() => removeColor(index)}
                    disabled={saving}
                  >
                    Remove
                  </button>
                </div>
              ))}
            </section>

            <label className="publish-option product-editor-wide">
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
          </div>

          <footer className="product-editor-footer">
            <button
              type="button"
              className="secondary-button"
              onClick={onCancel}
              disabled={saving}
            >
              Cancel
            </button>
            <button className="primary-button" type="submit" disabled={saving}>
              {saving ? 'Saving...' : isCreate ? 'Create Product' : 'Save Changes'}
            </button>
          </footer>
        </form>
      </section>
    </div>
  )
}
