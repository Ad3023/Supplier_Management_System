import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { AuthField, AuthLayout } from '../components/AuthLayout.jsx'
import { confirmPasswordReset, getApiErrorMessage } from '../services/api.js'

export default function ResetPasswordPage() {
  const [searchParams] = useSearchParams()
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [complete, setComplete] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const fragmentParams = new URLSearchParams(window.location.hash.slice(1))
  const uid = searchParams.get('uid') || fragmentParams.get('uid')
  const token = searchParams.get('token') || fragmentParams.get('token')

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      await confirmPasswordReset({ uid, token, new_password: password })
      setComplete(true)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      eyebrow="ACCOUNT RECOVERY"
      title="Choose a new password"
      description="Use a strong password that you have not used before."
      footer={<Link to="/login">Back to sign in</Link>}
    >
      {complete ? (
        <p className="form-message success" role="status">
          Your password has been updated. <Link to="/login">Sign in</Link>
        </p>
      ) : !uid || !token ? (
        <p className="form-message error" role="alert">
          This reset link is incomplete. Request a new link from the sign-in page.
        </p>
      ) : (
        <form className="auth-form" onSubmit={handleSubmit}>
          {error && <p className="form-message error" role="alert">{error}</p>}
          <AuthField label="New password" name="new_password" type="password" autoComplete="new-password" minLength={8} required value={password} onChange={(event) => setPassword(event.target.value)} />
          <button className="primary-button" type="submit" disabled={submitting}>
            {submitting ? 'Updating…' : 'Update password'}
          </button>
        </form>
      )}
    </AuthLayout>
  )
}
