import { Link } from 'react-router-dom'
import { AuthLayout } from '../components/AuthLayout.jsx'

export default function RegisterPage() {
  return (
    <AuthLayout
      eyebrow="SUPPLIER ACCESS"
      title="Supplier accounts are invitation-only"
      description="Ask your Main Supplier Admin to invite your work email. You will set a password and verify your email after accepting the invitation."
      footer={<>Already registered? <Link to="/login">Sign in</Link></>}
    >
      <div className="auth-form">
        <p className="form-message" role="status">
          Public supplier registration is disabled. Staff accounts can only be created from a valid invitation.
        </p>
        <Link className="secondary-button" to="/">Browse the public catalog</Link>
      </div>
    </AuthLayout>
  )
}
