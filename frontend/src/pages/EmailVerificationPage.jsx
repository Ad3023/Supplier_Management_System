import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { AuthField, AuthLayout } from '../components/AuthLayout.jsx'
import {
  getApiErrorMessage,
  requestEmailVerification,
  verifySupplierEmail,
} from '../services/api.js'

export default function EmailVerificationPage() {
  const [searchParams] = useSearchParams()
  const [email, setEmail] = useState(searchParams.get('email') || '')
  const [otp, setOtp] = useState('')
  const [status, setStatus] = useState(email ? 'code' : 'request')
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [pendingAction, setPendingAction] = useState('')

  async function sendCode() {
    setError('')
    setPendingAction('send')
    try {
      await requestEmailVerification(email)
      setOtp('')
      setNotice(
        `If an unverified supplier account exists for ${email}, a new code was sent if eligible. ` +
        'If you requested one within the last minute, use the latest code. Check Inbox, Spam, and Promotions.',
      )
      setStatus('code')
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setPendingAction('')
    }
  }

  function requestCode(event) {
    event.preventDefault()
    sendCode()
  }

  async function verifyCode(event) {
    event.preventDefault()
    setError('')
    setPendingAction('verify')
    try {
      await verifySupplierEmail({ email, otp })
      setStatus('verified')
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setPendingAction('')
    }
  }

  return (
    <AuthLayout
      eyebrow="EMAIL VERIFICATION"
      title={status === 'verified' ? 'Email verified' : 'Verify your business email'}
      description="Verified business email is required before supplier sign-in."
      footer={<>Already verified? <Link to="/login">Sign in</Link></>}
    >
      {status === 'verified' ? (
        <div className="auth-form">
          <p className="form-message success" role="status">Your email is verified. You can now sign in with your email and password.</p>
          <Link className="primary-button verification-link-button" to="/login">Continue to sign in</Link>
        </div>
      ) : status === 'code' ? (
        <div className="auth-form">
          {notice && <p className="form-message success" role="status">{notice}</p>}
          <p className="auth-description">Enter the six-digit code sent to <strong>{email}</strong>.</p>
          {error && <p className="form-message error" role="alert">{error}</p>}
          <form className="auth-form" onSubmit={verifyCode}>
            <AuthField
              label="Email verification code"
              name="otp"
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="[0-9]{6}"
              maxLength={6}
              minLength={6}
              required
              value={otp}
              onChange={(event) => setOtp(event.target.value.replace(/\D/g, '').slice(0, 6))}
            />
            <button className="primary-button" type="submit" disabled={pendingAction !== '' || otp.length !== 6}>
              {pendingAction === 'verify' ? 'Verifying…' : 'Verify email'}
            </button>
          </form>
          <div className="verification-actions">
            <button
              type="button"
              className="secondary-button"
              disabled={pendingAction !== ''}
              onClick={sendCode}
            >
              {pendingAction === 'send' ? 'Sending…' : 'Resend code'}
            </button>
            <button
              type="button"
              className="secondary-button"
              disabled={pendingAction !== ''}
              onClick={() => {
                setStatus('request')
                setEmail('')
                setOtp('')
                setNotice('')
                setError('')
              }}
            >
              Use another email
            </button>
          </div>
        </div>
      ) : (
        <form className="auth-form" onSubmit={requestCode}>
          {error && <p className="form-message error" role="alert">{error}</p>}
          <AuthField
            label="Business email"
            name="email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
          <button className="primary-button" type="submit" disabled={pendingAction !== ''}>
            {pendingAction === 'send' ? 'Sending…' : 'Send verification code'}
          </button>
        </form>
      )}
    </AuthLayout>
  )
}
