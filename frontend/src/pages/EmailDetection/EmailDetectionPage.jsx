import {
  AlertCircle,
  Cpu,
  Info,
  Loader2,
  Lock,
  MailWarning,
  RotateCcw,
  Send,
  ShieldCheck,
} from 'lucide-react'
import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Badge from '../../components/common/Badge'
import Button from '../../components/common/Button'
import Input from '../../components/common/Input'
import EmailHeaderInput from '../../components/detection/EmailHeaderInput'
import { detectionService } from '../../services/detectionService'
import { EMAIL_LIMITS, validateEmailForm } from '../../utils/detectionValidation'
import { isValidObjectId } from '../../utils/historyHelpers'
import { formatApiErrorMessage } from '../../utils/validation'

export default function EmailDetectionPage() {
  const navigate = useNavigate()
  const submittingRef = useRef(false)

  const [form, setForm] = useState({ subject: '', body: '' })
  const [rawHeaders, setRawHeaders] = useState('')
  const [headerError, setHeaderError] = useState('')
  const [headerResetToken, setHeaderResetToken] = useState(0)
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  const handleChange = (field) => (event) => {
    const value = event.target.value
    setForm((prev) => ({ ...prev, [field]: value }))
    setErrors((prev) => ({ ...prev, [field]: '', form: '' }))
    setServerError('')
  }

  const handleClear = () => {
    if (submittingRef.current) return
    setForm({ subject: '', body: '' })
    setRawHeaders('')
    setHeaderError('')
    setHeaderResetToken((prev) => prev + 1)
    setErrors({})
    setServerError('')
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    if (submittingRef.current) return

    const nextErrors = validateEmailForm({ ...form, rawHeaders })
    if (headerError) {
      nextErrors.rawHeaders = headerError
    }
    if (Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors)
      if (nextErrors.rawHeaders) {
        setHeaderError(nextErrors.rawHeaders)
      }
      return
    }

    submittingRef.current = true
    setIsSubmitting(true)
    setServerError('')

    try {
      const result = await detectionService.detectEmail({
        subject: form.subject,
        body: form.body,
        rawHeaders: rawHeaders.trim() || null,
      })
      const analysisId = typeof result?.analysis_id === 'string' ? result.analysis_id.trim() : ''
      if (!isValidObjectId(analysisId)) {
        setServerError(
          'Email analysis completed, but the server did not return a valid saved analysis ID.',
        )
        return
      }
      navigate(`/results/${encodeURIComponent(analysisId)}`, {
        state: { detectionResult: result },
      })
    } catch (err) {
      if (err?.status === 0) {
        setServerError(
          'Unable to reach the ScamShield AI backend. Confirm the API server is running.',
        )
      } else if (err?.status === 401) {
        setServerError('Your session has expired. Please sign in again.')
      } else {
        setServerError(formatApiErrorMessage(err, 'Email analysis failed. Please try again.'))
      }
    } finally {
      submittingRef.current = false
      setIsSubmitting(false)
    }
  }

  return (
    <div className="space-y-5">
      {/* Compact SOC Module Header */}
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-navy-700 pb-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-ss-blue-light">
            <MailWarning className="h-4 w-4" aria-hidden="true" />
            <span className="ss-label-mono text-ss-blue-light">Workspace / Email Phishing</span>
          </div>
          <h1 className="text-xl font-semibold tracking-tight text-ss-text sm:text-2xl">
            Email Phishing Detection
          </h1>
          <p className="max-w-2xl text-sm text-slate-400">
            Analyze an email&apos;s subject and body for phishing cues using our trained
            machine-learning email classifier.
          </p>
        </div>
        <Badge variant="info">TF-IDF + Logistic Regression</Badge>
      </header>

      {/* Two-Pane Investigation Workbench */}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px] lg:items-start">
        {/* Left: Submission Pane */}
        <section className="ss-card overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-navy-700 bg-navy-900/70 px-5 py-3">
            <span className="ss-label-mono text-slate-200">Email Payload Inspector</span>
            <span className="font-mono text-[11px] text-slate-400">
              Subject or body required
            </span>
          </div>

          <form onSubmit={handleSubmit} noValidate>
            <div className="space-y-5 p-5">
              {(serverError || errors.form) && (
                <div
                  role="alert"
                  className="flex items-start gap-2.5 rounded-md border border-rose-500/40 bg-rose-500/10 p-3.5 text-sm text-rose-200"
                >
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" aria-hidden="true" />
                  <span>{serverError || errors.form}</span>
                </div>
              )}

              <Input
                id="email-subject"
                name="subject"
                type="text"
                label="Email Subject (optional if body is provided)"
                placeholder="e.g., Action required: Account verification"
                maxLength={EMAIL_LIMITS.SUBJECT_MAX}
                value={form.subject}
                onChange={handleChange('subject')}
                error={errors.subject}
                hint={`${form.subject.length}/${EMAIL_LIMITS.SUBJECT_MAX} characters`}
                disabled={isSubmitting}
              />

              <div className="space-y-1.5">
                <div className="flex items-baseline justify-between gap-2">
                  <label htmlFor="email-body" className="block text-sm font-medium text-slate-200">
                    Email Body
                  </label>
                  <span className="font-mono text-[11px] tabular-nums text-slate-400">
                    {form.body.length.toLocaleString()}/{EMAIL_LIMITS.BODY_MAX.toLocaleString()}{' '}
                    chars
                  </span>
                </div>
                <textarea
                  id="email-body"
                  name="body"
                  rows={11}
                  maxLength={EMAIL_LIMITS.BODY_MAX}
                  placeholder="Paste the full email text you want to investigate…"
                  value={form.body}
                  onChange={handleChange('body')}
                  disabled={isSubmitting}
                  className={`ss-input resize-y leading-relaxed ${
                    errors.body
                      ? 'border-rose-500/70 focus:border-rose-400 focus:ring-rose-500/25'
                      : ''
                  }`}
                />
                {errors.body && (
                  <p role="alert" className="text-xs text-rose-300">
                    {errors.body}
                  </p>
                )}
                <p className="text-xs text-slate-400">
                  Privacy tip: Remove personal, financial or confidential information before
                  submitting an email for analysis.
                </p>
              </div>

              <EmailHeaderInput
                value={rawHeaders}
                onChange={(next) => {
                  setRawHeaders(next)
                  setErrors((prev) => ({ ...prev, rawHeaders: '' }))
                  setServerError('')
                }}
                error={headerError || errors.rawHeaders || ''}
                onErrorChange={(err) => {
                  setHeaderError(err)
                  setErrors((prev) => ({ ...prev, rawHeaders: err }))
                }}
                disabled={isSubmitting}
                resetToken={headerResetToken}
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-navy-700 bg-navy-900/50 px-5 py-3.5">
              <span className="font-mono text-[11px] text-slate-400">
                Headers optional · ML model uses subject &amp; body
              </span>
              <div className="flex flex-wrap items-center gap-2.5">
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={handleClear}
                  disabled={
                    isSubmitting ||
                    (!form.subject &&
                      !form.body &&
                      !rawHeaders &&
                      !headerError &&
                      !errors.form &&
                      !errors.subject &&
                      !errors.body &&
                      !errors.rawHeaders &&
                      !serverError)
                  }
                >
                  <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Clear Form</span>
                </Button>
                <Button type="submit" disabled={isSubmitting}>
                  {isSubmitting ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>Analyzing Email...</span>
                    </>
                  ) : (
                    <>
                      <Send className="h-4 w-4" aria-hidden="true" />
                      <span>Analyze Email</span>
                    </>
                  )}
                </Button>
              </div>
            </div>
          </form>
        </section>

        {/* Right: Intelligence Rail */}
        <aside className="space-y-4">
          <div className="ss-card-blue p-4">
            <div className="flex items-center gap-2 text-ss-blue-light">
              <Cpu className="h-4 w-4 shrink-0" aria-hidden="true" />
              <h2 className="ss-label-mono text-slate-200">Classifier Spec</h2>
            </div>
            <dl className="mt-3 divide-y divide-navy-700/70 text-xs">
              <div className="flex items-center justify-between gap-2 py-2">
                <dt className="text-slate-400">Algorithm</dt>
                <dd className="font-medium text-slate-100">Logistic Regression</dd>
              </div>
              <div className="flex items-center justify-between gap-2 py-2">
                <dt className="text-slate-400">Vectorization</dt>
                <dd className="font-mono text-slate-100">TF-IDF</dd>
              </div>
              <div className="flex items-center justify-between gap-2 py-2">
                <dt className="text-slate-400">Inputs</dt>
                <dd className="text-slate-100">Subject &amp; Body</dd>
              </div>
              <div className="flex items-center justify-between gap-2 py-2">
                <dt className="text-slate-400">Risk Layer</dt>
                <dd className="text-slate-100">0–100 + Cues</dd>
              </div>
            </dl>
          </div>

          <div className="ss-panel space-y-2.5 p-4">
            <div className="flex items-center gap-2 text-emerald-400">
              <ShieldCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
              <h2 className="ss-label-mono text-slate-200">Privacy Protocol</h2>
            </div>
            <p className="text-xs leading-relaxed text-slate-300">
              Privacy notice: Your submitted email is sent to our backend API for classification.
              Only privacy-minimal metadata (subject/body lengths and risk assessment) is saved to
              your history — raw email bodies are not retained.
            </p>
          </div>

          <div className="ss-panel space-y-2 p-4">
            <div className="flex items-center gap-2 text-ss-blue-light">
              <Info className="h-4 w-4 shrink-0" aria-hidden="true" />
              <h2 className="ss-label-mono text-slate-200">Triage Guidance</h2>
            </div>
            <p className="flex items-start gap-2 text-xs leading-relaxed text-slate-400">
              <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ss-blue-light/80" aria-hidden="true" />
              <span>
                Provide at least an email subject or body. Sender address is intentionally excluded
                from this model. If the email contains suspicious links, inspect them separately in
                the URL workbench.
              </span>
            </p>
          </div>
        </aside>
      </div>
    </div>
  )
}
