import { useState } from 'react'
import { resolveProductImageUrl } from '../services/api.js'

export default function ProductImage({
  imageUrl,
  alt,
  className,
  placeholderClassName,
  placeholderText = 'No image',
}) {
  const resolvedUrl = resolveProductImageUrl(imageUrl)
  const [failedUrl, setFailedUrl] = useState('')

  if (!resolvedUrl || failedUrl === resolvedUrl) {
    return (
      <span
        className={placeholderClassName || `${className || ''} product-image-placeholder`}
        role="img"
        aria-label={alt ? `${alt}: ${placeholderText}` : placeholderText}
      >
        <svg className="product-image-placeholder-icon" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <rect x="3.5" y="4.5" width="17" height="15" rx="2" />
          <circle cx="9" cy="10" r="1.5" />
          <path d="m5 17 4-4 3 3 2-2 5 4" />
        </svg>
        <span>{placeholderText}</span>
      </span>
    )
  }

  return (
    <img
      className={className}
      src={resolvedUrl}
      alt={alt}
      loading="lazy"
      onError={() => setFailedUrl(resolvedUrl)}
    />
  )
}
