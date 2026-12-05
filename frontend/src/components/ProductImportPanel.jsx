import { useMemo, useState } from 'react'
import {
  downloadProductImportTemplate,
  getApiErrorMessage,
  importProducts,
  previewProductImport,
  validateProductImportRows,
} from '../services/api.js'
import ProductImportTable from './ProductImportTable.jsx'

const MAX_IMAGE_SIZE = 5 * 1024 * 1024

function requestRows(rows) {
  return rows.map((row) => {
    const data = { ...row }
    delete data.imageFile
    delete data.errors
    delete data.is_valid
    return data
  })
}

function saveTemplate(blob) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = 'product-import-template.xlsx'
  document.body.append(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 0)
}

export default function ProductImportPanel({ categories, onClose, onImported }) {
  const [file, setFile] = useState(null)
  const [rows, setRows] = useState([])
  const [dirty, setDirty] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)
  const [templateBusy, setTemplateBusy] = useState(false)
  const validCount = useMemo(() => rows.filter((row) => row.is_valid).length, [rows])

  async function handleTemplateDownload() {
    setTemplateBusy(true)
    setError('')
    try {
      saveTemplate(await downloadProductImportTemplate())
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setTemplateBusy(false)
    }
  }

  async function handlePreview(event) {
    event.preventDefault()
    if (!file) {
      setError('Choose an .xlsx or .csv file first.')
      return
    }
    setBusy(true)
    setError('')
    setResult(null)
    try {
      const response = await previewProductImport(file)
      setRows(response.rows.map((row) => ({ ...row, imageFile: null })))
      setDirty(false)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
      setRows([])
    } finally {
      setBusy(false)
    }
  }

  function changeRow(clientId, field, value) {
    setRows((current) => current.map((row) => (
      row.client_id === clientId ? { ...row, [field]: value } : row
    )))
    setDirty(true)
    setResult(null)
  }

  function changeImage(clientId, imageFile) {
    if (imageFile && imageFile.size > MAX_IMAGE_SIZE) {
      setError('Each product image must be 5 MB or smaller.')
      return
    }
    setError('')
    setRows((current) => current.map((row) => (
      row.client_id === clientId
        ? {
          ...row,
          imageFile,
          image_filename: imageFile ? imageFile.name : '',
        }
        : row
    )))
    setDirty(true)
    setResult(null)
  }

  function matchImagesToRows(files) {
    const selectedFiles = Array.from(files)
    if (selectedFiles.some((image) => image.size > MAX_IMAGE_SIZE)) {
      setError('Each product image must be 5 MB or smaller.')
      return
    }
    setError('')
    const rowFilenameCounts = new Map()
    rows.forEach((row) => {
      const filename = row.image_filename.trim().toLowerCase()
      if (filename) rowFilenameCounts.set(filename, (rowFilenameCounts.get(filename) || 0) + 1)
    })
    const filesByName = new Map()
    selectedFiles.forEach((image) => {
      const filename = image.name.toLowerCase()
      filesByName.set(filename, [...(filesByName.get(filename) || []), image])
    })
    setRows((current) => current.map((row) => {
      const filename = row.image_filename.trim().toLowerCase()
      const matches = filesByName.get(filename) || []
      return filename
        && rowFilenameCounts.get(filename) === 1
        && matches.length === 1
        ? { ...row, imageFile: matches[0] }
        : row
    }))
    setDirty(true)
    setResult(null)
  }

  async function validateRows() {
    setBusy(true)
    setError('')
    try {
      const response = await validateProductImportRows(requestRows(rows))
      const previousImages = new Map(rows.map((row) => [row.client_id, row.imageFile]))
      setRows(response.rows.map((row) => ({
        ...row,
        imageFile: previousImages.get(row.client_id) || null,
      })))
      setDirty(false)
      setResult(null)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  async function submitImport() {
    setBusy(true)
    setError('')
    try {
      const response = await importProducts(requestRows(rows).map((row, index) => ({
        ...row,
        imageFile: rows[index].imageFile,
      })))
      const importedIds = new Set(response.imported.map((item) => item.client_id))
      const failedById = new Map(response.failed_rows.map((item) => [item.client_id, item]))
      setRows((current) => current
        .filter((row) => !importedIds.has(row.client_id))
        .map((row) => {
          const failure = failedById.get(row.client_id)
          return failure
            ? { ...row, errors: failure.errors, is_valid: false }
            : row
        }))
      setDirty(false)
      setResult(response)
      if (response.imported_count) onImported()
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setBusy(false)
    }
  }

  function removeRow(clientId) {
    setRows((current) => current.filter((row) => row.client_id !== clientId))
    setDirty(true)
    setResult(null)
  }

  return (
    <section className="catalog-panel product-import-panel" aria-labelledby="product-import-heading">
      <div className="section-heading">
        <div>
          <h3 id="product-import-heading">Import products in bulk</h3>
          <p>
            Review and validate the spreadsheet before importing. New products stay inactive
            until you review and activate them.
          </p>
        </div>
        <button type="button" className="secondary-button" onClick={onClose} disabled={busy}>
          Close
        </button>
      </div>

      {error && <p className="form-message error" role="alert">{error}</p>}
      {result && (
        <div className="form-message success" role="status">
          Imported {result.imported_count} product{result.imported_count === 1 ? '' : 's'}.
          {' '}{result.failed_count} row{result.failed_count === 1 ? '' : 's'} failed.
        </div>
      )}

      <div className="product-import-controls">
        <form className="product-import-upload" onSubmit={handlePreview}>
          <label className="auth-field">
            Spreadsheet (.xlsx or .csv)
            <input
              type="file"
              accept=".xlsx,.csv"
              onChange={(event) => {
                setFile(event.target.files?.[0] || null)
                setRows([])
                setResult(null)
                setError('')
              }}
            />
          </label>
          <button type="submit" className="primary-button" disabled={busy || !file}>
            {busy && rows.length === 0 ? 'Reading…' : 'Preview spreadsheet'}
          </button>
        </form>
        <button
          type="button"
          className="secondary-button"
          onClick={handleTemplateDownload}
          disabled={templateBusy}
        >
          {templateBusy ? 'Preparing template…' : 'Download Excel template'}
        </button>
      </div>

      <p className="product-import-note">
        Images are optional. Upload files matching unique Product Image filenames for automatic
        row mapping, or attach them individually below. Maximum 200 rows, 5 MB per image, and 25 MB
        combined.
      </p>
      {rows.length > 0 && (
        <label className="auth-field product-import-image-library">
          Match image files by filename
          <input
            type="file"
            accept="image/*"
            multiple
            onChange={(event) => matchImagesToRows(event.target.files || [])}
          />
        </label>
      )}
      {categories.length === 0 && (
        <p className="form-message error" role="alert">
          Categories are not loaded. Retry the product page before importing.
        </p>
      )}

      {rows.length > 0 && (
        <>
          {dirty && (
            <p className="form-message" role="status">
              Rows changed. Validate them again before importing.
            </p>
          )}
          <ProductImportTable
            rows={rows}
            categories={categories}
            onChange={changeRow}
            onImageChange={changeImage}
            onRemove={removeRow}
          />
          <div className="product-import-actions">
            <span>
              {dirty
                ? `${rows.length} rows need validation`
                : `${validCount} ready, ${rows.length - validCount} need review`}
            </span>
            <button
              type="button"
              className="secondary-button"
              onClick={validateRows}
              disabled={busy || !dirty}
            >
              {busy ? 'Validating…' : 'Validate rows'}
            </button>
            <button
              type="button"
              className="primary-button"
              onClick={submitImport}
              disabled={busy || dirty || validCount === 0}
            >
              {busy ? 'Importing…' : `Import ${validCount} valid products`}
            </button>
          </div>
        </>
      )}

      {result?.failed_rows.length > 0 && (
        <div className="product-import-failures" role="alert">
          <strong>Rows that need correction</strong>
          <ul>
            {result.failed_rows.map((row) => (
              <li key={row.client_id}>
                Row {row.row_number} (SKU {row.sku || 'not set'}):{' '}
                {Object.entries(row.errors)
                  .map(([field, messages]) => `${field}: ${messages.join('; ')}`)
                  .join(' ')}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
