import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { AuthField, AuthLayout } from '../components/AuthLayout.jsx'
import {
  acceptSupplierInvitation,
  getApiErrorMessage,
} from '../services/api.js'

export default function SupplierInvitationAcceptPage() {
  const location = useLocation()
  const navigate = useNavigate()
  const token = new URLSearchParams(location.hash.slice(1)).get('token') || ''
  const [values, setValues] = useState({
    username: '',
    first_name: '',
    last_name: '',
    password: '',
    confirmPassword: '',
  })
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  function update(field, value) {
    setValues((current) => ({ ...current, [field]: value }))
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    if (!token) {
      setError('This invitation link is invalid or expired. Ask the Main Supplier Admin to send another.')
      return
    }
    if (values.password !== values.confirmPassword) {
      setError('The passwords do not match.')
      return
    }

    setSubmitting(true)
    try {
      const result = await acceptSupplierInvitation({
        token,
        username: values.username,
        first_name: values.first_name,
        last_name: values.last_name,
        password: values.password,
      })
      navigate(`/verify-email?email=${encodeURIComponent(result.email)}`, { replace: true })
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      eyebrow="STAFF INVITATION"
      title="Join the supplier workspace"
      description="Set your account details, then verify your email before signing in."
      footer={<>Already have an account? <Link to="/login">Sign in</Link></>}
    >
      <form className="auth-form" onSubmit={handleSubmit}>
        {!token && (
          <p className="form-message error" role="alert">
            This invitation link is invalid or expired. Ask the Main Supplier Admin to send another.
          </p>
        )}
        {error && <p className="form-message error" role="alert">{error}</p>}
        <div className="field-pair">
          <AuthField label="First name" name="first_name" autoComplete="given-name" value={values.first_name} onChange={(event) => update('first_name', event.target.value)} />
          <AuthField label="Last name" name="last_name" autoComplete="family-name" value={values.last_name} onChange={(event) => update('last_name', event.target.value)} />
        </div>
        <AuthField label="Username" name="username" autoComplete="username" minLength={3} required value={values.username} onChange={(event) => update('username', event.target.value)} />
        <AuthField label="Password" name="password" type="password" autoComplete="new-password" minLength={8} required value={values.password} onChange={(event) => update('password', event.target.value)} />
        <AuthField label="Confirm password" name="confirmPassword" type="password" autoComplete="new-password" minLength={8} required value={values.confirmPassword} onChange={(event) => update('confirmPassword', event.target.value)} />
        <button className="primary-button" type="submit" disabled={submitting || !token}>
          {submitting ? 'Accepting invitation…' : 'Accept invitation'}
        </button>
      </form>
    </AuthLayout>
  )
}
