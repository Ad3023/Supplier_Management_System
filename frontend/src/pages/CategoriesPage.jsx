import { useEffect, useState } from 'react'
import CatalogPagination from '../components/CatalogPagination.jsx'
import CategoriesToolbar from '../components/CategoriesToolbar.jsx'
import CategoryForm from '../components/CategoryForm.jsx'
import CategoryDetails from '../components/CategoryDetails.jsx'
import CategoryListContent from '../components/CategoryListContent.jsx'
import {
  createCategory,
  deleteCategory,
  getApiErrorMessage,
  getCategories,
  updateCategory,
} from '../services/api.js'

export default function CategoriesPage() {
  const [categories, setCategories] = useState([])
  const [page, setPage] = useState(1)
  const [pageInfo, setPageInfo] = useState({ count: 0, next: null, previous: null })
  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')
  const [activeFilter, setActiveFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)
  const [categoryForm, setCategoryForm] = useState(null)
  const [selectedCategory, setSelectedCategory] = useState(null)
  const [busyCategory, setBusyCategory] = useState(null)

  useEffect(() => {
    let active = true
    getCategories({
      page,
      search: search || undefined,
      is_active: activeFilter || undefined,
    })
      .then((result) => {
        if (!active) return
        setCategories(result.results)
        setPageInfo({ count: result.count, next: result.next, previous: result.previous })
        setLoadError('')
      })
      .catch((requestError) => {
        if (!active) return
        setLoadError(getApiErrorMessage(requestError))
        setCategories([])
        setPageInfo({ count: 0, next: null, previous: null })
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [page, search, activeFilter, refreshKey])

  async function saveCategory(values) {
    if (categoryForm?.id) {
      await updateCategory(categoryForm.id, values)
      setSuccess('Category updated.')
    } else {
      await createCategory(values)
      setSuccess('Category created.')
    }
    setLoading(true)
    setCategoryForm(null)
    setSelectedCategory(null)
    setPage(1)
    setRefreshKey((current) => current + 1)
  }

  async function toggleCategory(category) {
    setBusyCategory(category.id)
    setError('')
    setSuccess('')
    try {
      await updateCategory(category.id, { is_active: !category.is_active })
      setSuccess(`Category ${category.is_active ? 'deactivated' : 'activated'}.`)
      setLoading(true)
      setSelectedCategory(null)
      setRefreshKey((current) => current + 1)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusyCategory(null)
    }
  }

  async function removeCategory(category) {
    if (category.product_count > 0) {
      setError('This category has products assigned to it and cannot be deleted.')
      return
    }
    if (!window.confirm(`Delete category "${category.name}"?`)) return
    setBusyCategory(category.id)
    setError('')
    setSuccess('')
    try {
      await deleteCategory(category.id)
      setSuccess('Category deleted.')
      setLoading(true)
      setSelectedCategory(null)
      setRefreshKey((current) => current + 1)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusyCategory(null)
    }
  }

  function applySearch(event) {
    event.preventDefault()
    setLoading(true)
    setPage(1)
    setSearch(searchInput.trim())
  }

  return (
    <section className="business-page">
      <div className="section-heading">
        <div>
          <h2>Categories</h2>
          <p>Organize wholesale products and manage the categories available to the catalog.</p>
        </div>
        <div className="catalog-heading-actions">
          <span className="workspace-label">{pageInfo.count} CATEGORIES</span>
          <button
            type="button"
            className="primary-button"
            onClick={() => {
              setCategoryForm(null)
              setSelectedCategory(null)
              setError('')
              setSuccess('')
              setCategoryForm({})
            }}
          >
            Add Category
          </button>
        </div>
      </div>

      {error && <p className="form-message error" role="alert">{error}</p>}
      {loadError && <p className="form-message error" role="alert">{loadError}</p>}
      {success && <p className="form-message success" role="status">{success}</p>}
      {categoryForm && (
        <CategoryForm
          key={categoryForm.id || 'new'}
          category={categoryForm.id ? categoryForm : null}
          onSave={saveCategory}
          onCancel={() => setCategoryForm(null)}
        />
      )}
      {selectedCategory && (
        <CategoryDetails category={selectedCategory} onClose={() => setSelectedCategory(null)} />
      )}
      <CategoriesToolbar
        searchInput={searchInput}
        activeFilter={activeFilter}
        onSearchInputChange={setSearchInput}
        onSearch={applySearch}
        onActiveChange={(value) => {
          setLoading(true)
          setPage(1)
          setActiveFilter(value)
        }}
      />
      <CategoryListContent
        loading={loading}
        loadError={loadError}
        categories={categories}
        filtersActive={Boolean(search || activeFilter)}
        busyCategory={busyCategory}
        onRetry={() => {
          setLoading(true)
          setRefreshKey((current) => current + 1)
        }}
        onAdd={() => setCategoryForm({})}
        onView={setSelectedCategory}
        onEdit={(category) => {
          setSelectedCategory(null)
          setCategoryForm(category)
        }}
        onToggle={toggleCategory}
        onDelete={removeCategory}
      />
      <CatalogPagination
        page={page}
        pageInfo={pageInfo}
        loading={loading}
        onPageChange={(nextPage) => {
          setLoading(true)
          setPage(nextPage)
        }}
      />
    </section>
  )
}
