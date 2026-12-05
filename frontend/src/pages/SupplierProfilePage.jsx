import { useEffect, useState } from 'react'
import { useAuth } from '../context/useAuth.js'
import { getApiErrorMessage, getSupplierProfile, saveSupplierProfile } from '../services/api.js'

const emptyProfile = {
  legal_name: '',
  display_name: '',
  registration_number: '',
  tax_id: '',
  email: '',
  phone: '',
  website: '',
  address: '',
  city: '',
  country: '',
  currency: 'ETB',
  description: '',
}

const profileFields = [
  ['legal_name', 'Legal company name', true],
  ['display_name', 'Trading name'],
  ['registration_number', 'Business registration number'],
  ['tax_id', 'Tax identification number'],
  ['email', 'Business email', false, 'email'],
  ['phone', 'Business phone', false, 'tel'],
  ['website', 'Company website', false, 'url'],
  ['city', 'City'],
  ['country', 'Country'],
  ['currency', 'Default currency'],
]

export default function SupplierProfilePage() {
  const { user } = useAuth()
  const isAdmin = ['main_supplier_admin', 'supplier_admin'].includes(user.role)
  const [profile, setProfile] = useState(emptyProfile)
  const [hasProfile, setHasProfile] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [loadAttempt, setLoadAttempt] = useState(0)

  useEffect(() => {
    let active = true
    getSupplierProfile()
      .then((result) => {
        if (!active) return
        setLoadError('')
        setHasProfile(Boolean(result))
        setProfile({ ...emptyProfile, ...(result || {}) })
      })
      .catch((requestError) => {
        if (active) setLoadError(getApiErrorMessage(requestError))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [loadAttempt])

  async function handleSubmit(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setSuccess('')
    try {
      const saved = await saveSupplierProfile(profile)
      setProfile({ ...emptyProfile, ...saved })
      setHasProfile(true)
      setSuccess('Supplier profile saved.')
    } catch (requestError) {
      setError(getApiErrorMessage(requestError))
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <p className="empty-state" role="status">Loading supplier profile…</p>
  if (loadError) {
    return (
      <section className="business-page">
        <p className="form-message error" role="alert">{loadError}</p>
        <button className="secondary-button" type="button" onClick={() => {
          setLoading(true)
          setLoadAttempt((current) => current + 1)
        }}>
          Retry loading supplier profile
        </button>
      </section>
    )
  }

  return (
    <section className="business-page">
      <div className="section-heading">
        <div>
          <h2>Supplier profile</h2>
          <p>Maintain the company details shared with your independent business buyers.</p>
        </div>
        {hasProfile && <span className="workspace-label">PROFILE ACTIVE</span>}
      </div>

      {error && <p className="form-message error" role="alert">{error}</p>}
      {success && <p className="form-message success" role="status">{success}</p>}
      {!hasProfile && !isAdmin ? (
        <p className="empty-state">The supplier administrator has not completed this profile yet.</p>
      ) : (
        <form className="business-form" onSubmit={handleSubmit}>
          <div className="business-form-grid">
            {profileFields.map(([name, label, required, type]) => (
              <label className="auth-field" key={name}>
                {label}
                <input
                  type={type || 'text'}
                  name={name}
                  required={Boolean(required)}
                  disabled={!isAdmin || saving}
                  value={profile[name] || ''}
                  onChange={(event) => setProfile({ ...profile, [name]: event.target.value })}
                />
              </label>
            ))}
            <label className="auth-field business-form-wide">
              Business address
              <textarea
                name="address"
                rows="3"
                disabled={!isAdmin || saving}
                value={profile.address}
                onChange={(event) => setProfile({ ...profile, address: event.target.value })}
              />
            </label>
            <label className="auth-field business-form-wide">
              Company description
              <textarea
                name="description"
                rows="4"
                disabled={!isAdmin || saving}
                value={profile.description}
                onChange={(event) => setProfile({ ...profile, description: event.target.value })}
              />
            </label>
          </div>
          {isAdmin ? (
            <button className="primary-button business-submit" type="submit" disabled={saving}>
              {saving ? 'Saving…' : 'Save supplier profile'}
            </button>
          ) : (
            <p className="business-readonly">Only supplier administrators can edit company information.</p>
          )}
        </form>
      )}
    </section>
  )
}
