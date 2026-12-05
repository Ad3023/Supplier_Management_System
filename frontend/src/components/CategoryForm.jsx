import { useState } from 'react'
import { getApiErrorMessage } from '../services/api.js'

export default function CategoryForm({ category, onSave, onCancel }) {
  const [name, setName] = useState(category?.name || '')
  const [description, setDescription] = useState(category?.description || '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      await onSave({ name, description })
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
          <h3>{category ? `Edit ${category.name}` : 'Add category'}</h3>
          <p>Products can be assigned to active categories in the catalog.</p>
        </div>
        <button type="button" className="secondary-button" onClick={onCancel} disabled={saving}>
          Cancel
        </button>
      </div>
      {error && <p className="form-message error" role="alert">{error}</p>}
      <form className="business-form" onSubmit={handleSubmit}>
        <div className="business-form-grid">
          <label className="auth-field">
            Category name
            <input
              name="name"
              maxLength={100}
              required
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </label>
          <label className="auth-field business-form-wide">
            Description
            <textarea
              name="description"
              rows="3"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
            />
          </label>
        </div>
        <button className="primary-button business-submit" type="submit" disabled={saving}>
          {saving ? 'Saving…' : category ? 'Save changes' : 'Create category'}
        </button>
      </form>
    </section>
  )
}
