import { useState } from 'react'
import { Link } from 'react-router-dom'
import { AuthLayout, AuthField } from '../components/AuthLayout.jsx'
import { getApiErrorMessage, registerBusinessBuyer } from '../services/api.js'

const initialValues = {
  company_name: '',
  registration_number: '',
  tax_id: '',
  contact_name: '',
  email: '',
  phone: '',
  website: '',
  api_base_url: '',
  address: '',
  city: '',
  country: '',
}

export default function BusinessBuyerApplicationPage() {
  const [values, setValues] = useState(initialValues)
  const [error, setError] = useState('')
  const [submitted, setSubmitted] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  function updateField(event) {
    setValues((current) => ({ ...current, [event.target.name]: event.target.value }))
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      await registerBusinessBuyer(values)
      setSubmitted(true)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      eyebrow="BUSINESS BUYER CONNECTION"
      title={submitted ? 'Application received' : 'Connect your business'}
      description={submitted
        ? 'Your application is pending supplier review. If approved, you will receive an email with a secure link to activate your buyer login.'
        : 'Request a wholesale buyer account. Supplier approval is required before you can activate your login and access the buyer cart.'}
      footer={<>Supplier account? <Link to="/login">Supplier login</Link></>}
    >
      {submitted ? (
        <div className="business-application-success">
          <p className="form-message success" role="status">
            Your application was submitted for review. You can close this page; no API credential
            has been issued yet.
          </p>
          <Link className="secondary-button application-back-link" to="/">Return to catalog</Link>
        </div>
      ) : (
        <form className="auth-form" onSubmit={handleSubmit}>
          {error && <p className="form-message error" role="alert">{error}</p>}
          <AuthField label="Company name" name="company_name" required value={values.company_name} onChange={updateField} />
          <AuthField label="Contact person" name="contact_name" required value={values.contact_name} onChange={updateField} />
          <AuthField label="Business email" name="email" type="email" required value={values.email} onChange={updateField} />
          <AuthField label="Phone" name="phone" type="tel" value={values.phone} onChange={updateField} />
          <AuthField label="Business registration number" name="registration_number" value={values.registration_number} onChange={updateField} />
          <AuthField label="Tax identification number" name="tax_id" value={values.tax_id} onChange={updateField} />
          <AuthField label="Company website" name="website" type="url" value={values.website} onChange={updateField} />
          <AuthField label="Buyer API base URL (HTTPS)" name="api_base_url" type="url" value={values.api_base_url} onChange={updateField} />
          <AuthField label="City" name="city" value={values.city} onChange={updateField} />
          <AuthField label="Country" name="country" value={values.country} onChange={updateField} />
          <label className="auth-field">
            Business address
            <textarea name="address" rows="3" value={values.address} onChange={updateField} />
          </label>
          <button className="primary-button" type="submit" disabled={submitting}>
            {submitting ? 'Submitting…' : 'Submit buyer application'}
          </button>
        </form>
      )}
    </AuthLayout>
  )
}
