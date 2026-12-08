import { useState } from 'react'
import { Link } from 'react-router-dom'
import { AuthLayout, AuthField } from '../components/AuthLayout.jsx'
import { getApiErrorMessage, registerBusinessBuyer } from '../services/api.js'

const initialValues = {
  company_name: '',
  contact_name: '',
  email: '',
  phone: '',
  address: '',
  city: '',
  country: 'Ethiopia',
}

function RequiredLabel({ children }) {
  return (
    <>
      {children}
      <span className="buyer-application-field-meta">Required</span>
    </>
  )
}

function OptionalLabel({ children }) {
  return (
    <>
      {children}
      <span className="buyer-application-field-meta">Optional</span>
    </>
  )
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
      const application = Object.fromEntries(
        Object.entries(values).map(([field, value]) => [field, value.trim()]),
      )
      await registerBusinessBuyer(application)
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
      className="buyer-application-card"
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
        <form className="buyer-application-form" onSubmit={handleSubmit}>
          {error && <p className="form-message error" role="alert">{error}</p>}
          <section className="buyer-application-section" aria-labelledby="buyer-company-heading">
            <div className="buyer-application-section-heading">
              <h2 id="buyer-company-heading">Company Information</h2>
              <p>Tell us which business is applying for a wholesale account.</p>
            </div>
            <div className="buyer-application-fields buyer-application-company">
              <AuthField
                label={<RequiredLabel>Company Name</RequiredLabel>}
                name="company_name"
                autoComplete="organization"
                required
                value={values.company_name}
                onChange={updateField}
              />
            </div>
          </section>

          <section className="buyer-application-section" aria-labelledby="buyer-contact-heading">
            <div className="buyer-application-section-heading">
              <h2 id="buyer-contact-heading">Contact Information</h2>
              <p>Provide the person and details we can reach about this application.</p>
            </div>
            <div className="buyer-application-fields">
              <AuthField
                label={<RequiredLabel>Contact Person</RequiredLabel>}
                name="contact_name"
                autoComplete="name"
                required
                value={values.contact_name}
                onChange={updateField}
              />
              <AuthField
                label={<RequiredLabel>Business Email</RequiredLabel>}
                name="email"
                type="email"
                autoComplete="email"
                required
                value={values.email}
                onChange={updateField}
              />
              <AuthField
                label={<RequiredLabel>Phone Number</RequiredLabel>}
                name="phone"
                type="tel"
                autoComplete="tel"
                required
                value={values.phone}
                onChange={updateField}
              />
            </div>
          </section>

          <section className="buyer-application-section" aria-labelledby="buyer-location-heading">
            <div className="buyer-application-section-heading">
              <h2 id="buyer-location-heading">Business Location</h2>
              <p>Let us know where your business is based.</p>
            </div>
            <div className="buyer-application-fields">
              <AuthField
                label={<RequiredLabel>City</RequiredLabel>}
                name="city"
                autoComplete="address-level2"
                required
                value={values.city}
                onChange={updateField}
              />
              <AuthField
                label={<RequiredLabel>Country</RequiredLabel>}
                name="country"
                autoComplete="country-name"
                required
                value={values.country}
                onChange={updateField}
              />
              <label className="auth-field buyer-application-address">
                <span><OptionalLabel>Business Address</OptionalLabel></span>
                <textarea
                  name="address"
                  rows="3"
                  autoComplete="street-address"
                  value={values.address}
                  onChange={updateField}
                />
              </label>
            </div>
          </section>

          <button className="primary-button buyer-application-submit" type="submit" disabled={submitting}>
            {submitting ? 'Submitting…' : 'Submit buyer application'}
          </button>
        </form>
      )}
    </AuthLayout>
  )
}
