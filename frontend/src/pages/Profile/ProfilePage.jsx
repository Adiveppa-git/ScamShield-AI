import {
  Activity,
  AlertCircle,
  CalendarClock,
  Check,
  CheckCircle2,
  Copy,
  Hash,
  Info,
  Link2,
  Loader2,
  Mail,
  MailWarning,
  MessageSquareWarning,
  Pencil,
  RefreshCw,
  ShieldCheck,
  User,
  X,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import Badge from '../../components/common/Badge'
import Button from '../../components/common/Button'
import Input from '../../components/common/Input'
import { useAuth } from '../../hooks/useAuth'
import { authService } from '../../services/authService'
import { dashboardService } from '../../services/dashboardService'
import { formatAnalysisDate } from '../../utils/dashboardStats'
import { AUTH_RULES, formatApiErrorMessage, validateProfileName } from '../../utils/validation'

function getInitials(name) {
  const parts = String(name || '')
    .trim()
    .split(/\s+/)
    .filter(Boolean)
  if (parts.length === 0) return 'U'
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase()
}

export default function ProfilePage() {
  const { user, isAuthenticated, setUser } = useAuth()
  const [copyState, setCopyState] = useState('idle') // 'idle' | 'copied' | 'error'
  const copyTimerRef = useRef(null)
  const savingRef = useRef(false)

  const [isEditing, setIsEditing] = useState(false)
  const [draftName, setDraftName] = useState('')
  const [editError, setEditError] = useState('')
  const [isSaving, setIsSaving] = useState(false)
  const [feedback, setFeedback] = useState(null) // { type: 'success' | 'error', message: string }

  const [activityRefresh, setActivityRefresh] = useState(0)
  const [activityState, setActivityState] = useState({
    status: 'loading',
    summary: null,
  })

  useEffect(() => {
    return () => {
      if (copyTimerRef.current) {
        window.clearTimeout(copyTimerRef.current)
      }
    }
  }, [])

  useEffect(() => {
    if (!isAuthenticated) return undefined
    const controller = new AbortController()
    let cancelled = false

    dashboardService
      .getSummary({ signal: controller.signal })
      .then((data) => {
        if (cancelled) return
        setActivityState({ status: 'success', summary: data })
      })
      .catch(() => {
        if (cancelled) return
        setActivityState({ status: 'error', summary: null })
      })

    return () => {
      cancelled = true
      controller.abort()
    }
  }, [isAuthenticated, activityRefresh])

  const referenceId = user?.account_reference_id || null

  const handleCopyReferenceId = async () => {
    if (!referenceId) return
    if (copyTimerRef.current) {
      window.clearTimeout(copyTimerRef.current)
    }
    try {
      if (!navigator?.clipboard?.writeText) {
        throw new Error('Clipboard API unavailable')
      }
      await navigator.clipboard.writeText(referenceId)
      setCopyState('copied')
    } catch {
      setCopyState('error')
    }
    copyTimerRef.current = window.setTimeout(() => {
      setCopyState('idle')
      copyTimerRef.current = null
    }, 2000)
  }

  const handleRetryActivity = () => {
    setActivityState({ status: 'loading', summary: null })
    setActivityRefresh((prev) => prev + 1)
  }

  const handleStartEdit = () => {
    setDraftName(user?.name || '')
    setEditError('')
    setFeedback(null)
    setIsEditing(true)
  }

  const handleCancelEdit = () => {
    if (savingRef.current) return
    setDraftName(user?.name || '')
    setEditError('')
    setIsEditing(false)
  }

  const handleSaveName = async (event) => {
    event.preventDefault()
    if (savingRef.current) return

    const validationError = validateProfileName(draftName)
    if (validationError) {
      setEditError(validationError)
      return
    }

    const trimmed = draftName.trim()
    savingRef.current = true
    setIsSaving(true)
    setEditError('')
    setFeedback(null)

    try {
      const updatedUser = await authService.updateProfile({ name: trimmed })
      setUser(updatedUser)
      setIsEditing(false)
      setFeedback({ type: 'success', message: 'Full name updated successfully.' })
    } catch (err) {
      if (err?.status === 401) {
        setFeedback({
          type: 'error',
          message: 'Your session has expired. Please sign in again.',
        })
      } else if (err?.status === 0) {
        setEditError('Unable to reach the ScamShield AI backend. Please try again.')
      } else {
        setEditError(formatApiErrorMessage(err, 'Unable to update your name. Please try again.'))
      }
    } finally {
      savingRef.current = false
      setIsSaving(false)
    }
  }

  const accountStatusLabel = user?.is_active === false ? 'Inactive' : 'Active'
  const summary = activityState.summary
  const activityMetrics =
    activityState.status === 'success' && summary
      ? [
          {
            label: 'Total Analyses',
            value: summary.total_analyses,
            icon: Activity,
            accent: 'text-ss-blue-light',
          },
          {
            label: 'Email Analyses',
            value: summary.by_type?.email,
            icon: MailWarning,
            accent: 'text-amber-300',
          },
          {
            label: 'Message Analyses',
            value: summary.by_type?.message,
            icon: MessageSquareWarning,
            accent: 'text-teal-400',
          },
          {
            label: 'URL Analyses',
            value: summary.by_type?.url,
            icon: Link2,
            accent: 'text-cyan-300',
          },
        ]
      : []

  return (
    <div className="space-y-5">
      {/* Compact SOC Operator Banner */}
      <header className="ss-card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-navy-700 bg-navy-900/60 px-5 py-4">
          <div className="flex min-w-0 flex-1 items-center gap-4">
            <div className="ss-brand-badge flex h-12 w-12 shrink-0 items-center justify-center rounded-md text-base font-bold">
              {getInitials(user?.name)}
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="ss-label-mono text-emerald-400">Operator Profile</span>
                <Badge variant={user?.is_active === false ? 'high' : 'low'}>
                  <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                  <span>{accountStatusLabel}</span>
                </Badge>
              </div>
              <h1 className="mt-1 break-words text-xl font-semibold tracking-tight text-ss-text sm:text-2xl">
                {user?.name || 'Account Profile'}
              </h1>
              <p className="break-all text-xs text-slate-400 sm:break-words">
                {user?.email || 'Authenticated User'}
              </p>
            </div>
          </div>

          {!isEditing && (
            <Button variant="secondary" size="sm" onClick={handleStartEdit}>
              <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Edit Profile</span>
            </Button>
          )}
        </div>

        {(feedback || isEditing) && (
          <div className="space-y-4 px-5 py-4">
            {feedback && (
              <div
                role={feedback.type === 'error' ? 'alert' : 'status'}
                className={`flex items-center gap-2.5 rounded-md border px-3.5 py-2.5 text-sm ${
                  feedback.type === 'error'
                    ? 'border-rose-500/40 bg-rose-500/10 text-rose-200'
                    : 'border-emerald-500/35 bg-emerald-500/10 text-emerald-200'
                }`}
              >
                {feedback.type === 'error' ? (
                  <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" aria-hidden="true" />
                ) : (
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" aria-hidden="true" />
                )}
                <span>{feedback.message}</span>
              </div>
            )}

            {isEditing && (
              <form onSubmit={handleSaveName} noValidate className="space-y-4">
                <div className="max-w-md">
                  <Input
                    id="profile-edit-name"
                    name="name"
                    type="text"
                    label="Full Name"
                    placeholder="Enter your full name"
                    maxLength={AUTH_RULES.NAME_MAX}
                    value={draftName}
                    onChange={(event) => {
                      setDraftName(event.target.value)
                      setEditError('')
                    }}
                    error={editError}
                    hint={`Only your full name can be edited (${draftName.trim().length}/${AUTH_RULES.NAME_MAX} characters).`}
                    disabled={isSaving}
                    required
                  />
                </div>

                <div className="flex flex-wrap items-center gap-2.5">
                  <Button type="submit" size="sm" disabled={isSaving}>
                    {isSaving ? (
                      <>
                        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                        <span>Saving...</span>
                      </>
                    ) : (
                      <>
                        <Check className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Save Changes</span>
                      </>
                    )}
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={handleCancelEdit}
                    disabled={isSaving}
                  >
                    <X className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Cancel</span>
                  </Button>
                </div>
              </form>
            )}
          </div>
        )}
      </header>

      {/* Divided 4-Cell Account Activity Telemetry Strip */}
      <section className="ss-card overflow-hidden">
        <div className="flex items-center justify-between gap-2 border-b border-navy-700 bg-navy-900/60 px-5 py-2.5">
          <span className="ss-label-mono text-slate-200">Account Activity</span>
          <span className="text-[11px] text-slate-400">Scoped strictly to your account</span>
        </div>

        {activityState.status === 'loading' && (
          <div
            className="grid animate-pulse grid-cols-2 divide-y divide-navy-700 lg:grid-cols-4 lg:divide-x lg:divide-y-0"
            aria-busy="true"
            aria-label="Loading account activity"
          >
            {[1, 2, 3, 4].map((slot) => (
              <div key={slot} className="space-y-2 p-5">
                <div className="h-3 w-24 rounded bg-navy-800" />
                <div className="h-7 w-12 rounded bg-navy-800" />
              </div>
            ))}
          </div>
        )}

        {activityState.status === 'error' && (
          <div
            role="status"
            className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 text-sm text-slate-300"
          >
            <div className="flex items-center gap-2.5">
              <AlertCircle className="h-4 w-4 shrink-0 text-amber-400" aria-hidden="true" />
              <span>Account activity is currently unavailable. Please try again.</span>
            </div>
            <Button variant="secondary" size="sm" onClick={handleRetryActivity}>
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Retry</span>
            </Button>
          </div>
        )}

        {activityState.status === 'success' && (
          <div className="grid grid-cols-2 divide-y divide-navy-700 lg:grid-cols-4 lg:divide-x lg:divide-y-0">
            {activityMetrics.map(({ label, value, icon: Icon, accent }) => (
              <div key={label} className="flex items-center justify-between gap-3 px-5 py-4">
                <div className="min-w-0">
                  <p className="ss-label-mono truncate">{label}</p>
                  <p className="mt-1 text-2xl font-semibold tabular-nums text-ss-text">
                    {typeof value === 'number' ? value : '—'}
                  </p>
                </div>
                <Icon className={`h-5 w-5 shrink-0 ${accent}`} aria-hidden="true" />
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Architectural 2-Column Specification Sheet */}
      <div className="grid gap-5 md:grid-cols-2">
        <section className="ss-card-blue overflow-hidden">
          <div className="border-b border-navy-700 bg-navy-900/60 px-5 py-3">
            <h2 className="ss-label-mono text-slate-200">Account Details</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Registered identity information for your account.
            </p>
          </div>
          <dl className="divide-y divide-navy-700/70 px-5 text-sm">
            <div className="flex items-start gap-3 py-3.5">
              <User className="mt-0.5 h-4 w-4 shrink-0 text-teal-400" aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <dt className="ss-label-mono">Full Name</dt>
                <dd className="mt-0.5 break-words font-medium text-slate-100">
                  {user?.name || 'Unavailable'}
                </dd>
              </div>
            </div>

            <div className="flex items-start gap-3 py-3.5">
              <Mail className="mt-0.5 h-4 w-4 shrink-0 text-ss-blue-light" aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <dt className="ss-label-mono">Registered Email</dt>
                <dd className="mt-0.5 break-all font-medium text-slate-100 sm:break-words">
                  {user?.email || 'Unavailable'}
                </dd>
              </div>
            </div>

            <div className="flex items-start gap-3 py-3.5">
              <Hash className="mt-0.5 h-4 w-4 shrink-0 text-ss-blue-light" aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <dt className="ss-label-mono text-ss-blue-light">Account Reference ID</dt>
                <dd className="mt-1 flex flex-wrap items-center gap-2">
                  <span className="rounded border border-ss-blue-border bg-ss-blue-soft/60 px-2 py-0.5 font-mono text-sm font-semibold tracking-wider text-slate-100">
                    {referenceId || 'Unavailable'}
                  </span>
                  {referenceId && (
                    <button
                      type="button"
                      onClick={handleCopyReferenceId}
                      aria-label="Copy Account Reference ID"
                      className="inline-flex shrink-0 items-center gap-1 rounded-md border border-ss-blue-border bg-ss-elevated px-2 py-1 text-[11px] font-medium text-ss-blue-light transition-colors hover:bg-ss-blue-soft hover:text-ss-cyan focus:outline-none focus:ring-2 focus:ring-ss-blue/35"
                    >
                      {copyState === 'copied' ? (
                        <>
                          <Check className="h-3 w-3" aria-hidden="true" />
                          <span>Copied!</span>
                        </>
                      ) : copyState === 'error' ? (
                        <span className="text-rose-300">Copy failed</span>
                      ) : (
                        <>
                          <Copy className="h-3 w-3" aria-hidden="true" />
                          <span>Copy</span>
                        </>
                      )}
                    </button>
                  )}
                </dd>
              </div>
            </div>

            <div className="flex items-start gap-3 py-3.5">
              <CheckCircle2
                className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400"
                aria-hidden="true"
              />
              <div className="min-w-0 flex-1">
                <dt className="ss-label-mono">Account Status</dt>
                <dd className="mt-0.5 font-medium text-slate-100">{accountStatusLabel}</dd>
              </div>
            </div>

            {user?.created_at && (
              <div className="flex items-start gap-3 py-3.5">
                <CalendarClock
                  className="mt-0.5 h-4 w-4 shrink-0 text-teal-400"
                  aria-hidden="true"
                />
                <div className="min-w-0 flex-1">
                  <dt className="ss-label-mono">Member Since</dt>
                  <dd className="mt-0.5 font-medium text-slate-100">
                    {formatAnalysisDate(user.created_at)}
                  </dd>
                </div>
              </div>
            )}
          </dl>
        </section>

        <section className="ss-card flex flex-col overflow-hidden">
          <div className="border-b border-navy-700 bg-navy-900/60 px-5 py-3">
            <h2 className="ss-label-mono text-slate-200">Security &amp; Session</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Current account status and authentication overview.
            </p>
          </div>
          <div className="flex flex-1 flex-col justify-between p-5 pt-0">
            <dl className="divide-y divide-navy-700/70 text-sm">
              <div className="flex items-start gap-3 py-3.5">
                <CheckCircle2
                  className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400"
                  aria-hidden="true"
                />
                <div className="min-w-0 flex-1">
                  <dt className="ss-label-mono">Account Status</dt>
                  <dd className="mt-0.5 font-medium text-slate-100">{accountStatusLabel}</dd>
                </div>
              </div>

              <div className="flex items-start gap-3 py-3.5">
                <ShieldCheck
                  className="mt-0.5 h-4 w-4 shrink-0 text-teal-400"
                  aria-hidden="true"
                />
                <div className="min-w-0 flex-1">
                  <dt className="ss-label-mono">Session Status</dt>
                  <dd className="mt-0.5 font-medium text-slate-100">
                    {isAuthenticated ? 'Authenticated via Bearer JWT' : 'Signed Out'}
                  </dd>
                </div>
              </div>

              {user?.updated_at && (
                <div className="flex items-start gap-3 py-3.5">
                  <CalendarClock
                    className="mt-0.5 h-4 w-4 shrink-0 text-slate-400"
                    aria-hidden="true"
                  />
                  <div className="min-w-0 flex-1">
                    <dt className="ss-label-mono">Last Updated</dt>
                    <dd className="mt-0.5 font-medium text-slate-100">
                      {formatAnalysisDate(user.updated_at)}
                    </dd>
                  </div>
                </div>
              )}
            </dl>

            <div className="ss-callout-blue mt-4 flex items-start gap-2.5 text-xs text-slate-300">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-ss-blue-light" aria-hidden="true" />
              <p>
                Only your full name can be edited. For your security, passwords, authentication
                tokens, secrets, and internal database identifiers are never displayed on this page.
              </p>
            </div>
          </div>
        </section>
      </div>
    </div>
  )
}
