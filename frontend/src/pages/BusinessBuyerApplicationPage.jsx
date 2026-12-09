import { useState } from 'react'
import { Link } from 'react-router-dom'
import { AuthLayout, AuthField } from '../components/AuthLayout.jsx'
import {
  getApiErrorMessage,
  registerBusinessBuyer,
  verifyBusinessBuyerEmail,
  resendBusinessBuyerVerification,
} from '../services/api.js'

const initialValues = {
  company_name: '',
  contact_name: '',
  email: '',
  phone: '',
  address: '',
  city: '',
  country: 'Ethiopia',
  password: '',
  password_confirm: '',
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
  const [otp, setOtp] = useState('')
  const [stage, setStage] = useState('details')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [submitting, setSubmitting] = useState(false)

  function updateField(event) {
    setValues((current) => ({
      ...current,
      [event.target.name]: event.target.value,
    }))
  }

  async function handleRegistration(event) {
    event.preventDefault()
    setError('')
    setNotice('')
    setSubmitting(true)

    try {
      const application = Object.fromEntries(
        Object.entries(values).map(([field, value]) => [
          field,
          field === 'password' || field === 'password_confirm'
            ? value
            : value.trim(),
        ]),
      )

      await registerBusinessBuyer(application)
      setStage('verify')
      setNotice(`A verification code has been sent to ${values.email.trim()}.`)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  async function handleVerification(event) {
    event.preventDefault()
    setError('')
    setNotice('')
    setSubmitting(true)

    try {
      await verifyBusinessBuyerEmail({
        email: values.email.trim(),
        otp,
      })
      setStage('success')
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  async function handleResend() {
    setError('')
    setNotice('')
    setSubmitting(true)

    try {
      const result = await resendBusinessBuyerVerification(values.email.trim())
      setNotice(result.detail || 'A new verification code has been sent.')
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  const isSuccess = stage === 'success'
  const isVerifying = stage === 'verify'

  return (
    <AuthLayout
      eyebrow="BUSINESS BUYER CONNECTION"
      title={
        isSuccess
          ? 'Email verified'
          : isVerifying
            ? 'Verify your business email'
            : 'Connect your business'
      }
      description={
        isSuccess
          ? 'Your email has been verified. Your business buyer application is now awaiting admin review.'
          : isVerifying
            ? `Enter the six-digit verification code sent to ${values.email}. Email verification is required before your application can be submitted for review.`
            : 'Create a business buyer account. Verify your email first, then your application will be reviewed by an administrator.'
      }
      footer={<>Supplier account? <Link to="/login">Supplier login</Link></>}
      className="buyer-application-card"
    >
      {isSuccess ? (
        <div className="business-application-success">
          <p className="form-message success" role="status">
            Your email address has been verified successfully. Your business
            application is pending admin approval. Email verification does not
            automatically approve your buyer account.
          </p>
          <Link className="secondary-button application-back-link" to="/">
            Return to catalog
          </Link>
        </div>
      ) : isVerifying ? (
        <form className="buyer-application-form" onSubmit={handleVerification}>
          {error && <p className="form-message error" role="alert">{error}</p>}
          {notice && <p className="form-message success" role="status">{notice}</p>}

          <section className="buyer-application-section">
            <div className="buyer-application-section-heading">
              <h2>Email verification</h2>
              <p>Check your inbox and enter the six-digit code.</p>
            </div>

            <AuthField
              label={<RequiredLabel>Verification Code</RequiredLabel>}
              name="otp"
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              placeholder="Enter 6-digit code"
              maxLength={6}
              pattern="[0-9]{6}"
              required
              value={otp}
              onChange={(event) =>
                setOtp(event.target.value.replace(/\D/g, '').slice(0, 6))
              }
            />
          </section>

          <button
            className="primary-button buyer-application-submit"
            type="submit"
            disabled={submitting || otp.length !== 6}
          >
            {submitting ? 'Verifying...' : 'Verify email'}
          </button>

          <button
            className="secondary-button"
            type="button"
            onClick={handleResend}
            disabled={submitting}
          >
            Resend verification code
          </button>

          <button
            className="secondary-button"
            type="button"
            onClick={() => {
              setStage('details')
              setOtp('')
              setError('')
              setNotice('')
            }}
            disabled={submitting}
          >
            Back to registration details
          </button>
        </form>
      ) : (
        <form className="buyer-application-form" onSubmit={handleRegistration}>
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

          <section className="buyer-application-section" aria-labelledby="buyer-password-heading">
            <div className="buyer-application-section-heading">
              <h2 id="buyer-password-heading">Account Password</h2>
              <p>Create a password for your future business buyer login.</p>
            </div>
            <div className="buyer-application-fields">
              <AuthField
                label={<RequiredLabel>Password</RequiredLabel>}
                name="password"
                type="password"
                autoComplete="new-password"
                minLength={8}
                required
                value={values.password}
                onChange={updateField}
              />
              <AuthField
                label={<RequiredLabel>Confirm Password</RequiredLabel>}
                name="password_confirm"
                type="password"
                autoComplete="new-password"
                minLength={8}
                required
                value={values.password_confirm}
                onChange={updateField}
              />
            </div>
          </section>

          <button
            className="primary-button buyer-application-submit"
            type="submit"
            disabled={submitting}
          >
            {submitting ? 'Sending verification code...' : 'Continue to email verification'}
          </button>
        </form>
      )}
    </AuthLayout>
  )
}
