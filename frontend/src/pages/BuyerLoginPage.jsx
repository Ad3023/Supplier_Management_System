import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { AuthField, AuthLayout } from '../components/AuthLayout.jsx'
import {
  addBuyerCartItem,
  getApiErrorMessage,
  loginBusinessBuyer,
} from '../services/api.js'

export default function BuyerLoginPage() {
  const location = useLocation()
  const navigate = useNavigate()
  const [values, setValues] = useState({ email: '', password: '' })
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setSubmitting(true)
    try {
      await loginBusinessBuyer(values)
      const pendingCartProduct = location.state?.pendingCartProduct
      if (pendingCartProduct) await addBuyerCartItem(pendingCartProduct)
      navigate(location.state?.from || '/buyer/cart', { replace: true })
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      eyebrow="BUSINESS BUYER ACCOUNT"
      title="Buyer sign in"
      description="Sign in to manage your wholesale cart. Buyer accounts are available after supplier approval."
      footer={<>Browse products? <Link to="/">Visit the public catalog</Link><br />Not approved yet? <Link to="/register">Business registration</Link></>}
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
        <button className="primary-button" type="submit" disabled={submitting}>
          {submitting ? 'Signing inâ€¦' : 'Sign in'}
        </button>
      </form>
    </AuthLayout>
  )
}
