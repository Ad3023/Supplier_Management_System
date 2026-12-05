import { Link } from 'react-router-dom'

export default function ModuleNoticePage({ title, description }) {
  return (
    <section className="module-notice">
      <p className="eyebrow">WORKSPACE MODULE</p>
      <h2>{title}</h2>
      <p>{description}</p>
      <p className="module-notice-state">
        This module is scheduled for a later development phase. No sample business data is shown.
      </p>
      <Link className="secondary-button" to="/dashboard">Return to dashboard</Link>
    </section>
  )
}
