export default function CatalogPagination({ page, pageInfo, loading, onPageChange }) {
  return (
    <div className="pagination-controls">
      <button
        type="button"
        className="secondary-button"
        disabled={!pageInfo.previous || loading}
        onClick={() => onPageChange(page - 1)}
      >
        Previous
      </button>
      <span>Page {page}</span>
      <button
        type="button"
        className="secondary-button"
        disabled={!pageInfo.next || loading}
        onClick={() => onPageChange(page + 1)}
      >
        Next
      </button>
    </div>
  )
}
