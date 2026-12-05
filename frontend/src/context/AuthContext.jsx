import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  getApiErrorMessage,
  getCurrentUser,
  loginSupplier,
  logoutSupplier,
} from '../services/api.js'

import { AuthContext } from './authContext.js'

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [status, setStatus] = useState('loading')
  const [error, setError] = useState('')

  const refresh = useCallback(async () => {
    setStatus('loading')
    setError('')
    try {
      const currentUser = await getCurrentUser()
      setUser(currentUser)
      setStatus(currentUser ? 'authenticated' : 'anonymous')
      return currentUser
    } catch (requestError) {
      if ([401, 403].includes(requestError.response?.status)) {
        setUser(null)
        setStatus('anonymous')
        return null
      }
      setUser(null)
      setStatus('error')
      setError(getApiErrorMessage(requestError))
      throw requestError
    }
  }, [])

  useEffect(() => {
    let active = true
    getCurrentUser()
      .then((currentUser) => {
        if (!active) return
        setUser(currentUser)
        setStatus(currentUser ? 'authenticated' : 'anonymous')
      })
      .catch((requestError) => {
        if (!active) return
        if ([401, 403].includes(requestError.response?.status)) {
          setUser(null)
          setStatus('anonymous')
          return
        }
        setUser(null)
        setStatus('error')
        setError(getApiErrorMessage(requestError))
      })

    return () => {
      active = false
    }
  }, [])

  const login = useCallback(async (credentials) => {
    setError('')
    const result = await loginSupplier(credentials)
    setUser(result.user)
    setStatus('authenticated')
    return result.user
  }, [])

  const logout = useCallback(async () => {
    setError('')
    await logoutSupplier()
    setUser(null)
    setStatus('anonymous')
  }, [])

  const value = useMemo(
    () => ({ user, status, error, login, logout, refresh }),
    [user, status, error, login, logout, refresh],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
