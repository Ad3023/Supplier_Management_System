import { useState } from 'react'
import { getApiErrorMessage } from '../services/api.js'

export default function InventoryStockForm({ row, onSave, onCancel }) {
  const [physicalStock, setPhysicalStock] = useState(String(row.physical_stock))
  const [minimumStockLevel, setMinimumStockLevel] = useState(
    String(row.minimum_stock_level),
  )
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function handleSubmit(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      await onSave(row.id, {
        physical_stock: Number(physicalStock),
        minimum_stock_level: Number(minimumStockLevel),
      })
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="catalog-panel inventory-edit-panel">
      <div className="section-heading">
        <div>
          <h3>Adjust stock: {row.name}</h3>
          <p>Reserved stock is managed by order processing and cannot be edited here.</p>
        </div>
        <button
          type="button"
          className="secondary-button"
          onClick={onCancel}
          disabled={saving}
        >
          Cancel
        </button>
      </div>
      {error && <p className="form-message error" role="alert">{error}</p>}
      <form className="business-form" onSubmit={handleSubmit}>
        <div className="business-form-grid">
          <label className="auth-field">
            Physical stock
            <input
              type="number"
              min={row.reserved_stock}
              step="1"
              required
              value={physicalStock}
              onChange={(event) => setPhysicalStock(event.target.value)}
            />
          </label>
          <label className="auth-field">
            Minimum stock level
            <input
              type="number"
              min="0"
              step="1"
              required
              value={minimumStockLevel}
              onChange={(event) => setMinimumStockLevel(event.target.value)}
            />
          </label>
        </div>
        <button className="primary-button business-submit" type="submit" disabled={saving}>
          {saving ? 'Saving…' : 'Save stock levels'}
        </button>
      </form>
    </section>
  )
}
