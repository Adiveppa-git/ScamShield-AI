import { AlertCircle, CheckCircle2, Loader2, LogIn, Mail, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import Button from '../../components/common/Button'
import Input from '../../components/common/Input'
import PasswordInput from '../../components/common/PasswordInput'
import { useAuth } from '../../hooks/useAuth'
import {
  resolveLoginSessionNotice,
  sanitizeRedirectTarget,
  stripAuthReasonFromState,
} from '../../utils/authSession'
import { ROUTES } from '../../utils/constants'
import {
  formatApiErrorMessage,
  normalizeEmail,
  validateLoginForm,
} from '../../utils/validation'

export default function LoginPage() {
  const { login, sessionNotice, clearSessionNotice } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const submittingRef = useRef(false)

  const prefilledEmail = location.state?.email || ''
  const justRegistered = Boolean(location.state?.registered)
  const redirectTarget = sanitizeRedirectTarget(location.state?.from, {
    loginPath: ROUTES.LOGIN,
    registerPath: ROUTES.REGISTER,
    fallback: ROUTES.DASHBOARD,
  })

  const [form, setForm] = useState({ email: prefilledEmail, password: '' })
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [sessionAlert, setSessionAlert] = useState(() =>
    resolveLoginSessionNotice({
      locationState: location.state,
      sessionNotice,
    }),
  )
  const [successMessage, setSuccessMessage] = useState(
    justRegistered ? 'Account created successfully. Please sign in to continue.' : '',
  )
  const [isSubmitting, setIsSubmitting] = useState(false)
  const displayedError = serverError || sessionAlert

  // Consume one-time redirect reason and context notice so refreshing /login
  // or visiting /register -> /login does not keep showing an old alert.
  useEffect(() => {
    if (sessionNotice) {
      clearSessionNotice()
    }
    if (location.state && 'authReason' in location.state) {
      navigate(location.pathname, {
        replace: true,
        state: stripAuthReasonFromState(location.state),
      })
    }
  }, [clearSessionNotice, location.pathname, location.state, navigate, sessionNotice])

  const dismissAlert = () => {
    setServerError('')
    setSessionAlert('')
    clearSessionNotice()
  }

  const handleChange = (field) => (event) => {
    const value = event.target.value
    setForm((prev) => ({ ...prev, [field]: value }))
    setErrors((prev) => ({ ...prev, [field]: '' }))
    setServerError('')
    if (sessionAlert) setSessionAlert('')
    if (sessionNotice) clearSessionNotice()
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    if (submittingRef.current) return

    setServerError('')
    setSessionAlert('')
    clearSessionNotice()

    const nextErrors = validateLoginForm(form)
    if (Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors)
      return
    }

    submittingRef.current = true
    setIsSubmitting(true)
    setSuccessMessage('')

    try {
      await login({
        email: normalizeEmail(form.email),
        password: form.password,
      })
      setSuccessMessage('Sign-in successful. Redirecting to your dashboard…')
      navigate(redirectTarget, { replace: true })
    } catch (err) {
      if (err?.status === 401) {
        setServerError(err.message || 'Invalid email or password.')
      } else if (err?.status === 403) {
        setServerError(err.message || 'This account is inactive.')
      } else if (err?.status === 0) {
        setServerError(
          'Unable to reach the ScamShield AI backend. Confirm the API server is running.',
        )
      } else {
        setServerError(formatApiErrorMessage(err, 'Unable to sign in right now. Please try again.'))
      }
    } finally {
      submittingRef.current = false
      setIsSubmitting(false)
    }
  }

  return (
    <div className="ss-card-blue w-full overflow-hidden border-t-2 border-t-ss-blue/75">
      <div className="border-b border-navy-700 bg-gradient-to-r from-ss-blue-soft/60 via-navy-900/60 to-transparent px-5 py-4 sm:px-6 sm:py-5">
        <span className="ss-label-mono text-ss-blue-light">Access Portal</span>
        <h2 className="mt-1.5 text-xl font-semibold tracking-tight text-ss-text">
          Sign in to ScamShield AI
        </h2>
        <p className="mt-1 text-xs leading-relaxed text-slate-400">
          Access your fraud detection workspace and protected analysis history.
        </p>
      </div>

      <form onSubmit={handleSubmit} noValidate className="space-y-4 p-5 sm:p-6">
        {successMessage && (
          <div
            role="status"
            className="flex items-start gap-2.5 rounded-md border border-emerald-500/35 bg-emerald-500/10 p-3 text-sm text-emerald-200"
          >
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" aria-hidden="true" />
            <span className="min-w-0 flex-1">{successMessage}</span>
          </div>
        )}

        {displayedError && (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-md border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" aria-hidden="true" />
            <span className="min-w-0 flex-1 leading-snug">{displayedError}</span>
            <button
              type="button"
              onClick={dismissAlert}
              aria-label="Dismiss alert"
              className="shrink-0 rounded p-0.5 text-rose-300 transition-colors hover:bg-rose-500/20 hover:text-rose-100 focus:outline-none focus:ring-2 focus:ring-rose-400/50"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        )}

        <Input
          id="login-email"
          name="email"
          type="email"
          label="Email address"
          placeholder="you@example.com"
          autoComplete="email"
          icon={Mail}
          value={form.email}
          onChange={handleChange('email')}
          error={errors.email}
          disabled={isSubmitting}
          required
        />

        <PasswordInput
          id="login-password"
          name="password"
          label="Password"
          placeholder="Enter your password"
          autoComplete="current-password"
          value={form.password}
          onChange={handleChange('password')}
          error={errors.password}
          disabled={isSubmitting}
          required
        />

        <Button type="submit" disabled={isSubmitting} className="mt-2 w-full">
          {isSubmitting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              <span>Signing in…</span>
            </>
          ) : (
            <>
              <LogIn className="h-4 w-4" aria-hidden="true" />
              <span>Sign In</span>
            </>
          )}
        </Button>

        <p className="border-t border-navy-700/70 pt-4 text-center text-xs text-slate-400">
          Don&apos;t have an account?{' '}
          <Link
            to={ROUTES.REGISTER}
            className="font-semibold text-ss-blue-light transition-colors hover:text-ss-cyan"
          >
            Create an account
          </Link>
        </p>
      </form>
    </div>
  )
}
