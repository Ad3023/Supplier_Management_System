import { useState } from 'react'
import {
  createProduct,
  deleteProduct,
  getApiErrorMessage,
  updateProduct,
} from '../services/api.js'

export default function useProductActions(categories, onChanged) {
  const [formMode, setFormMode] = useState('')
  const [editingProduct, setEditingProduct] = useState(null)
  const [selectedProduct, setSelectedProduct] = useState(null)
  const [busyProduct, setBusyProduct] = useState(null)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')

  function openCreateForm() {
    if (!categories.some((category) => category.is_active)) {
      setError('Create or activate a category before adding a product.')
      return
    }
    setError('')
    setSuccess('')
    setSelectedProduct(null)
    setEditingProduct(null)
    setFormMode('create')
  }

  function openEditForm(product) {
    setError('')
    setSuccess('')
    setSelectedProduct(null)
    setEditingProduct(product)
    setFormMode('edit')
  }

  async function saveProduct(payload) {
    if (formMode === 'create') {
      await createProduct(payload)
      setSuccess('Product created.')
    } else {
      await updateProduct(editingProduct.id, payload)
      setSuccess('Product updated.')
    }
    setFormMode('')
    setEditingProduct(null)
    setSelectedProduct(null)
    onChanged()
  }

  async function toggleProduct(product) {
    setBusyProduct(product.id)
    setError('')
    setSuccess('')
    try {
      const status = product.status === 'active' ? 'inactive' : 'active'
      await updateProduct(product.id, { status })
      setSuccess(`Product ${status === 'active' ? 'activated' : 'deactivated'}.`)
      setSelectedProduct(null)
      onChanged()
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusyProduct(null)
    }
  }

  async function removeProduct(product) {
    if (!window.confirm(`Delete "${product.name}" from the catalog?`)) return
    setBusyProduct(product.id)
    setError('')
    setSuccess('')
    try {
      await deleteProduct(product.id)
      setSuccess('Product deleted.')
      setSelectedProduct(null)
      onChanged()
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusyProduct(null)
    }
  }

  return {
    formMode,
    editingProduct,
    selectedProduct,
    busyProduct,
    error,
    success,
    setError,
    setFormMode,
    setEditingProduct,
    setSelectedProduct,
    openCreateForm,
    openEditForm,
    saveProduct,
    toggleProduct,
    removeProduct,
  }
}
