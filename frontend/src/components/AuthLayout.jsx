export function AuthLayout({ eyebrow, title, description, children, footer, className = '' }) {
  return (
    <main className="auth-screen">
      <section className={`auth-card ${className}`}>
        <a className="auth-brand" href="/" aria-label="Supplier Management home">
          <span className="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none">
              <path d="M4 19V9l8-5 8 5v10h-6v-6h-4v6H4Z" />
              <path d="M8 10h.01M12 10h.01M16 10h.01" />
            </svg>
          </span>
          <span>
            <strong>Supplier</strong>
            <small>MANAGEMENT SYSTEM</small>
          </span>
        </a>
        <p className="eyebrow">{eyebrow}</p>
        <h1>{title}</h1>
        <p className="auth-description">{description}</p>
        {children}
        <div className="auth-footer">{footer}</div>
      </section>
    </main>
  )
}

export function AuthField({ label, ...inputProps }) {
  return (
    <label className="auth-field">
      <span>{label}</span>
      <input {...inputProps} />
    </label>
  )
}
