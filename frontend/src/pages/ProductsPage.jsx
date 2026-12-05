import { useEffect, useState } from 'react'
import CatalogPagination from '../components/CatalogPagination.jsx'
import ProductListContent from '../components/ProductListContent.jsx'
import ProductPageHeader from '../components/ProductPageHeader.jsx'
import ProductPageMessages from '../components/ProductPageMessages.jsx'
import ProductPagePanels from '../components/ProductPagePanels.jsx'
import ProductImportPanel from '../components/ProductImportPanel.jsx'
import ProductsToolbar from '../components/ProductsToolbar.jsx'
import { getApiErrorMessage, getCategories, getProducts } from '../services/api.js'
import useProductActions from '../hooks/useProductActions.js'

export default function ProductsPage() {
  const [products, setProducts] = useState([])
  const [categories, setCategories] = useState([])
  const [page, setPage] = useState(1)
  const [pageInfo, setPageInfo] = useState({ count: 0, next: null, previous: null })
  const [searchInput, setSearchInput] = useState('')
  const [search, setSearch] = useState('')
  const [categoryFilter, setCategoryFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [categoryError, setCategoryError] = useState('')
  const [loadError, setLoadError] = useState('')
  const [categoryLoad, setCategoryLoad] = useState(0)
  const [refreshKey, setRefreshKey] = useState(0)
  const [importPanelOpen, setImportPanelOpen] = useState(false)
  const actions = useProductActions(categories, () => {
    setLoading(true)
    setPage(1)
    setRefreshKey((current) => current + 1)
    setCategoryLoad((current) => current + 1)
  })

  useEffect(() => {
    let active = true
    getCategories({ page_size: 100 })
      .then((result) => {
        if (active) {
          setCategories(result.results)
          setCategoryError('')
        }
      })
      .catch((requestError) => {
        if (active) setCategoryError(getApiErrorMessage(requestError))
      })
    return () => {
      active = false
    }
  }, [categoryLoad])

  useEffect(() => {
    let active = true
    getProducts({
      page,
      search: search || undefined,
      category: categoryFilter || undefined,
      status: statusFilter || undefined,
    })
      .then((result) => {
        if (!active) return
        setProducts(result.results)
        setPageInfo({ count: result.count, next: result.next, previous: result.previous })
        setLoadError('')
      })
      .catch((requestError) => {
        if (!active) return
        setLoadError(getApiErrorMessage(requestError))
        setProducts([])
        setPageInfo({ count: 0, next: null, previous: null })
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [page, search, categoryFilter, statusFilter, refreshKey])

  function applySearch(event) {
    event.preventDefault()
    setLoading(true)
    setPage(1)
    setSearch(searchInput.trim())
  }

  function openCreateForm() {
    setImportPanelOpen(false)
    actions.openCreateForm()
  }

  function toggleImportPanel() {
    actions.setFormMode('')
    actions.setEditingProduct(null)
    actions.setSelectedProduct(null)
    actions.setError('')
    setImportPanelOpen((open) => !open)
  }

  function refreshAfterImport() {
    setLoading(true)
    setPage(1)
    setRefreshKey((current) => current + 1)
    setCategoryLoad((current) => current + 1)
  }

  return (
    <section className="business-page">
      <ProductPageHeader
        count={pageInfo.count}
        onAdd={openCreateForm}
        onImport={toggleImportPanel}
      />
      <ProductPageMessages
        error={actions.error}
        loadError={loadError}
        success={actions.success}
        categoryError={categoryError}
        hasActiveCategory={categories.some((category) => category.is_active)}
        onRetryCategories={() => setCategoryLoad((value) => value + 1)}
      />
      {importPanelOpen && (
        <ProductImportPanel
          categories={categories}
          onClose={() => setImportPanelOpen(false)}
          onImported={refreshAfterImport}
        />
      )}
      <ProductPagePanels
        formMode={actions.formMode}
        editingProduct={actions.editingProduct}
        selectedProduct={actions.selectedProduct}
        categories={categories}
        onSave={actions.saveProduct}
        onCancel={() => {
          actions.setFormMode('')
          actions.setEditingProduct(null)
        }}
        onEdit={actions.openEditForm}
        onCloseDetails={() => actions.setSelectedProduct(null)}
      />

      <ProductsToolbar
        searchInput={searchInput}
        categories={categories}
        categoryFilter={categoryFilter}
        statusFilter={statusFilter}
        onSearchInputChange={setSearchInput}
        onSearch={applySearch}
        onCategoryChange={(value) => {
          setLoading(true)
          setPage(1)
          setCategoryFilter(value)
        }}
        onStatusChange={(value) => {
          setLoading(true)
          setPage(1)
          setStatusFilter(value)
        }}
      />
      <ProductListContent
        loading={loading}
        loadError={loadError}
        products={products}
        filtersActive={Boolean(search || categoryFilter || statusFilter)}
        busyProduct={actions.busyProduct}
        onRetry={() => {
          setLoading(true)
          setRefreshKey((current) => current + 1)
        }}
        onAdd={openCreateForm}
        onView={actions.setSelectedProduct}
        onEdit={actions.openEditForm}
        onToggle={actions.toggleProduct}
        onDelete={actions.removeProduct}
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
