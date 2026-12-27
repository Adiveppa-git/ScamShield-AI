import { useCallback, useEffect, useMemo, useState } from 'react'
import { authService } from '../services/authService'
import {
  AUTH_REDIRECT_REASONS,
  getAuthNoticeMessage,
  mapAuthErrorToReason,
  shouldNotifySessionFailureOnPath,
} from '../utils/authSession'
import { clearStoredToken, getStoredToken, setStoredToken } from '../utils/tokenStorage'
import { AuthContext } from './authContextObject'

export function AuthProvider({ children }) {
  const [token, setToken] = useState(() => getStoredToken())
  const [user, setUser] = useState(null)
  const [isInitializing, setIsInitializing] = useState(() => Boolean(getStoredToken()))
  const [sessionReason, setSessionReason] = useState(null)
  const [sessionNotice, setSessionNotice] = useState('')

  const clearSession = useCallback((reason = null, noticeOverride = '') => {
    clearStoredToken()
    setToken(null)
    setUser(null)
    const nextReason = getAuthNoticeMessage(reason) ? reason : null
    setSessionReason(nextReason)
    setSessionNotice(nextReason ? noticeOverride || getAuthNoticeMessage(nextReason) : '')
  }, [])

  const clearSessionNotice = useCallback(() => {
    setSessionReason(null)
    setSessionNotice('')
  }, [])

  // Verify stored JWT on application startup via GET /api/v1/auth/me
  useEffect(() => {
    const storedToken = getStoredToken()
    if (!storedToken) {
      return undefined
    }

    let cancelled = false
    authService
      .getCurrentUser({ skipUnauthorizedEvent: true })
      .then((profile) => {
        if (cancelled) return
        setToken(storedToken)
        setUser(profile)
      })
      .catch((err) => {
        if (cancelled) return
        // Always purge an invalid/expired token, but only surface a session alert
        // when the user attempted to access a protected route rather than opening
        // /login or /register directly.
        if (shouldNotifySessionFailureOnPath(window.location.pathname)) {
          const reason = mapAuthErrorToReason(err)
          clearSession(reason, getAuthNoticeMessage(reason))
        } else {
          clearSession(null)
        }
      })
      .finally(() => {
        if (!cancelled) {
          setIsInitializing(false)
        }
      })

    return () => {
      cancelled = true
    }
  }, [clearSession])

  // Listen for 401 responses on protected API requests mid-session
  useEffect(() => {
    const handleUnauthorized = () => {
      if (shouldNotifySessionFailureOnPath(window.location.pathname)) {
        clearSession(AUTH_REDIRECT_REASONS.SESSION_EXPIRED)
      } else {
        clearSession(null)
      }
    }
    window.addEventListener('scamshield:unauthorized', handleUnauthorized)
    return () => window.removeEventListener('scamshield:unauthorized', handleUnauthorized)
  }, [clearSession])

  const login = useCallback(async ({ email, password }) => {
    const data = await authService.login({ email, password })
    setStoredToken(data.access_token)
    setToken(data.access_token)
    setUser(data.user)
    setSessionReason(null)
    setSessionNotice('')
    return data.user
  }, [])

  const register = useCallback(async ({ name, email, password }) => {
    // Backend POST /api/v1/auth/register returns UserResponse (no JWT)
    return authService.register({ name, email, password })
  }, [])

  const logout = useCallback(() => {
    clearSession(null)
  }, [clearSession])

  const setSession = useCallback((accessToken, nextUser = null) => {
    setStoredToken(accessToken)
    setToken(accessToken || null)
    setUser(nextUser)
    setSessionReason(null)
    setSessionNotice('')
  }, [])

  const value = useMemo(
    () => ({
      token,
      user,
      isInitializing,
      isAuthenticated: Boolean(token && user),
      sessionReason,
      sessionNotice,
      clearSessionNotice,
      login,
      register,
      logout,
      setSession,
      setUser,
      clearSession,
    }),
    [
      token,
      user,
      isInitializing,
      sessionReason,
      sessionNotice,
      clearSessionNotice,
      login,
      register,
      logout,
      setSession,
      clearSession,
    ],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
