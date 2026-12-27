import { AlertCircle, CheckCircle2, Loader2, Mail, User, UserPlus } from 'lucide-react'
import { useMemo, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import Button from '../../components/common/Button'
import Input from '../../components/common/Input'
import PasswordInput from '../../components/common/PasswordInput'
import { useAuth } from '../../hooks/useAuth'
import { ROUTES } from '../../utils/constants'
import {
  formatApiErrorMessage,
  getPasswordStrength,
  normalizeEmail,
  validateRegisterForm,
} from '../../utils/validation'

export default function RegisterPage() {
  const { register } = useAuth()
  const navigate = useNavigate()
  const submittingRef = useRef(false)

  const [form, setForm] = useState({
    name: '',
    email: '',
    password: '',
    confirmPassword: '',
  })
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [successMessage, setSuccessMessage] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  const strength = useMemo(() => getPasswordStrength(form.password), [form.password])

  const handleChange = (field) => (event) => {
    const value = event.target.value
    setForm((prev) => ({ ...prev, [field]: value }))
    setErrors((prev) => ({ ...prev, [field]: '' }))
    setServerError('')
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    if (submittingRef.current) return

    const nextErrors = validateRegisterForm(form)
    if (Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors)
      return
    }

    submittingRef.current = true
    setIsSubmitting(true)
    setServerError('')
    setSuccessMessage('')

    try {
      const created = await register({
        name: form.name.trim(),
        email: normalizeEmail(form.email),
        password: form.password,
      })
      setSuccessMessage('Account created successfully. Redirecting to sign in…')
      navigate(ROUTES.LOGIN, {
        replace: true,
        state: { registered: true, email: created?.email || normalizeEmail(form.email) },
      })
    } catch (err) {
      if (err?.status === 409) {
        setServerError(err.message || 'An account with this email already exists.')
        setErrors((prev) => ({ ...prev, email: 'This email is already registered.' }))
      } else if (err?.status === 0) {
        setServerError(
          'Unable to reach the ScamShield AI backend. Confirm the API server is running.',
        )
      } else {
        setServerError(
          formatApiErrorMessage(err, 'Unable to create your account. Please check your details.'),
        )
      }
    } finally {
      submittingRef.current = false
      setIsSubmitting(false)
    }
  }

  return (
    <div className="ss-card-blue overflow-hidden border-t-2 border-t-ss-blue/75">
      <div className="border-b border-navy-700 bg-gradient-to-r from-ss-blue-soft/60 via-navy-900/60 to-transparent px-6 py-5">
        <span className="ss-label-mono text-ss-blue-light">Operator Enrollment</span>
        <h2 className="mt-1.5 text-xl font-semibold tracking-tight text-ss-text">
          Create your account
        </h2>
        <p className="mt-1 text-xs text-slate-400">
          Register to analyze emails, messages, and URLs securely.
        </p>
      </div>

      <form onSubmit={handleSubmit} noValidate className="space-y-4 p-6">
        {successMessage && (
          <div
            role="status"
            className="flex items-start gap-2.5 rounded-md border border-emerald-500/35 bg-emerald-500/10 p-3 text-sm text-emerald-200"
          >
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" aria-hidden="true" />
            <span>{successMessage}</span>
          </div>
        )}

        {serverError && (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-md border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" aria-hidden="true" />
            <span>{serverError}</span>
          </div>
        )}

        <Input
          id="register-name"
          name="name"
          type="text"
          label="Full name"
          placeholder="Your full name"
          autoComplete="name"
          icon={User}
          value={form.name}
          onChange={handleChange('name')}
          error={errors.name}
          disabled={isSubmitting}
          required
        />

        <Input
          id="register-email"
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

        <div className="space-y-2">
          <PasswordInput
            id="register-password"
            name="password"
            label="Password"
            placeholder="Minimum 8 characters"
            autoComplete="new-password"
            value={form.password}
            onChange={handleChange('password')}
            error={errors.password}
            hint="Use 8–128 characters. Mix uppercase, lowercase, numbers, and symbols for stronger security."
            disabled={isSubmitting}
            required
          />
          {form.password && (
            <div className="space-y-1">
              <div className="flex gap-1" aria-hidden="true">
                {[1, 2, 3, 4, 5].map((step) => (
                  <span
                    key={step}
                    className={`h-1 flex-1 rounded-full transition-colors ${
                      step <= strength.score ? strength.colorClass : 'bg-navy-700'
                    }`}
                  />
                ))}
              </div>
              <p className="text-[11px] text-slate-400">
                Password strength:{' '}
                <span className="font-semibold text-slate-200">{strength.label}</span>
              </p>
            </div>
          )}
        </div>

        <PasswordInput
          id="register-confirm-password"
          name="confirmPassword"
          label="Confirm password"
          placeholder="Re-enter your password"
          autoComplete="new-password"
          value={form.confirmPassword}
          onChange={handleChange('confirmPassword')}
          error={errors.confirmPassword}
          disabled={isSubmitting}
          required
        />

        <Button type="submit" disabled={isSubmitting} className="mt-2 w-full">
          {isSubmitting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              <span>Creating account…</span>
            </>
          ) : (
            <>
              <UserPlus className="h-4 w-4" aria-hidden="true" />
              <span>Create Account</span>
            </>
          )}
        </Button>

        <p className="border-t border-navy-700/70 pt-4 text-center text-xs text-slate-400">
          Already have an account?{' '}
          <Link
            to={ROUTES.LOGIN}
            className="font-semibold text-ss-blue-light transition-colors hover:text-ss-cyan"
          >
            Sign in
          </Link>
        </p>
      </form>
    </div>
  )
}
