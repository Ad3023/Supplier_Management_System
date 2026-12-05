import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AuthField, AuthLayout } from '../components/AuthLayout.jsx'
import { useAuth } from '../context/useAuth.js'
import { getApiErrorMessage } from '../services/api.js'

export default function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const [values, setValues] = useState({ email: '', password: '' })
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      await login(values)
      navigate('/dashboard', { replace: true })
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      eyebrow="SUPPLIER ACCOUNT"
      title="Sign in"
      description="Sign in to manage your supplier workspace."
      footer={<>Supplier staff? <Link to="/supplier/register">Accounts are invitation-only</Link><br /><Link to="/verify-email">Resend email verification</Link><br />Business buyer? <Link to="/register">Register your business</Link><br /><Link to="/">Browse the public catalog</Link></>}
    >
      <form className="auth-form" onSubmit={handleSubmit}>
        {error && <p className="form-message error" role="alert">{error}</p>}
        <AuthField
          label="Business email"
          name="email"
          type="email"
          autoComplete="email"
          required
          value={values.email}
          onChange={(event) => setValues({ ...values, email: event.target.value })}
        />
        <AuthField
          label="Password"
          name="password"
          type="password"
          autoComplete="current-password"
          required
          value={values.password}
          onChange={(event) => setValues({ ...values, password: event.target.value })}
        />
        <div className="form-link-row">
          <Link to="/forgot-password">Forgot password?</Link>
        </div>
        <button className="primary-button" type="submit" disabled={submitting}>
          {submitting ? 'Signing in…' : 'Sign in'}
        </button>
      </form>
    </AuthLayout>
  )
}
