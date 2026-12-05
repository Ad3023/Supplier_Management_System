import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { AuthField, AuthLayout } from '../components/AuthLayout.jsx'
import {
  activateBusinessBuyerAccount,
  getApiErrorMessage,
} from '../services/api.js'

export default function BuyerAccountActivationPage() {
  const [searchParams] = useSearchParams()
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState('')
  const [activated, setActivated] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const buyerId = searchParams.get('buyer_id')
  const token = searchParams.get('token')

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    if (password !== confirmPassword) {
      setError('The passwords do not match.')
      return
    }
    if (!buyerId || !token) {
      setError('This activation link is invalid or expired.')
      return
    }
    setSubmitting(true)
    try {
      await activateBusinessBuyerAccount({
        buyer_id: Number(buyerId),
        token,
        password,
      })
      setActivated(true)
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      eyebrow="BUSINESS BUYER ACCOUNT"
      title={activated ? 'Account activated' : 'Set your password'}
      description={activated
        ? 'Your buyer account is ready. Sign in to manage your wholesale cart.'
        : 'Create a secure password to activate your approved buyer account.'}
      footer={<>Browse products? <Link to="/shop">Visit the public catalog</Link></>}
    >
      {activated ? (
        <Link className="primary-button buyer-activation-link" to="/buyer/login">
          Continue to buyer sign in
        </Link>
      ) : (
        <form className="auth-form" onSubmit={handleSubmit}>
          {error && <p className="form-message error" role="alert">{error}</p>}
          <AuthField
            label="Password"
            name="password"
            type="password"
            autoComplete="new-password"
            minLength={8}
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
          <AuthField
            label="Confirm password"
            name="confirm_password"
            type="password"
            autoComplete="new-password"
            minLength={8}
            required
            value={confirmPassword}
            onChange={(event) => setConfirmPassword(event.target.value)}
          />
          <button className="primary-button" type="submit" disabled={submitting}>
            {submitting ? 'Activating…' : 'Activate buyer account'}
          </button>
        </form>
      )}
    </AuthLayout>
  )
}
