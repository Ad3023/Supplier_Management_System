import { useState } from 'react'
import { Link } from 'react-router-dom'
import { AuthField, AuthLayout } from '../components/AuthLayout.jsx'
import { requestPasswordReset, getApiErrorMessage } from '../services/api.js'

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [error, setError] = useState('')
  const [sent, setSent] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      await requestPasswordReset(email)
      setSent(true)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      eyebrow="ACCOUNT RECOVERY"
      title="Reset your password"
      description="Enter your account email to request password reset instructions."
      footer={<Link to="/login">Back to sign in</Link>}
    >
      {sent ? (
        <p className="form-message success" role="status">
          If an eligible account exists, reset instructions may arrive by email.
          Check your spam folder; this page cannot confirm delivery.
        </p>
      ) : (
        <form className="auth-form" onSubmit={handleSubmit}>
          {error && <p className="form-message error" role="alert">{error}</p>}
          <AuthField label="Email" name="email" type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} />
          <button className="primary-button" type="submit" disabled={submitting}>
            {submitting ? 'Sending…' : 'Send reset link'}
          </button>
        </form>
      )}
    </AuthLayout>
  )
}
