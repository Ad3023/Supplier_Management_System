import { Link } from 'react-router-dom'

export default function ProductPageMessages({
  error,
  loadError,
  success,
  categoryError,
  hasActiveCategory,
  onRetryCategories,
}) {
  return (
    <>
      {error && <p className="form-message error" role="alert">{error}</p>}
      {loadError && <p className="form-message error" role="alert">{loadError}</p>}
      {success && <p className="form-message success" role="status">{success}</p>}
      {categoryError && (
        <p className="form-message error" role="alert">
          Could not load categories for product assignment: {categoryError}{' '}
          <button type="button" className="inline-retry" onClick={onRetryCategories}>
            Retry
          </button>
        </p>
      )}
      {!categoryError && !hasActiveCategory && (
        <p className="form-message">
          Products require an active category. <Link to="/categories">Create a category</Link> first.
        </p>
      )}
    </>
  )
}
