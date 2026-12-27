import {
  AlertCircle,
  Cpu,
  Info,
  Loader2,
  MessageSquareWarning,
  RotateCcw,
  Send,
  ShieldCheck,
} from 'lucide-react'
import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Badge from '../../components/common/Badge'
import Button from '../../components/common/Button'
import { detectionService } from '../../services/detectionService'
import {
  MESSAGE_CHANNELS,
  MESSAGE_LIMITS,
  validateMessageForm,
} from '../../utils/detectionValidation'
import { isValidObjectId } from '../../utils/historyHelpers'
import { formatApiErrorMessage } from '../../utils/validation'

export default function MessageDetectionPage() {
  const navigate = useNavigate()
  const submittingRef = useRef(false)

  const [form, setForm] = useState({ text: '', channel: 'SMS' })
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  const handleChange = (field) => (event) => {
    const value = event.target.value
    setForm((prev) => ({ ...prev, [field]: value }))
    setErrors((prev) => ({ ...prev, [field]: '' }))
    setServerError('')
  }

  const handleClear = () => {
    if (submittingRef.current) return
    setForm({ text: '', channel: 'SMS' })
    setErrors({})
    setServerError('')
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    if (submittingRef.current) return

    const nextErrors = validateMessageForm(form)
    if (Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors)
      return
    }

    submittingRef.current = true
    setIsSubmitting(true)
    setServerError('')

    try {
      const result = await detectionService.detectMessage({
        text: form.text,
        channel: form.channel || null,
      })
      const analysisId = typeof result?.analysis_id === 'string' ? result.analysis_id.trim() : ''
      if (!isValidObjectId(analysisId)) {
        setServerError(
          'Message analysis completed, but the server did not return a valid saved analysis ID.',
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
        setServerError(formatApiErrorMessage(err, 'Message analysis failed. Please try again.'))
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
            <MessageSquareWarning className="h-4 w-4" aria-hidden="true" />
            <span className="ss-label-mono text-ss-blue-light">Workspace / Message Scam</span>
          </div>
          <h1 className="text-xl font-semibold tracking-tight text-ss-text sm:text-2xl">
            Scam Message Detection
          </h1>
          <p className="max-w-2xl text-sm text-slate-400">
            Inspect SMS, WhatsApp, Instagram, or Facebook messages for scam patterns and explainable
            risk cues.
          </p>
        </div>
        <Badge variant="info">TF-IDF + Multinomial Naive Bayes</Badge>
      </header>

      {/* Two-Pane Investigation Workbench */}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px] lg:items-start">
        {/* Left: Submission Pane */}
        <section className="ss-card overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-navy-700 bg-navy-900/70 px-5 py-3">
            <span className="ss-label-mono text-slate-200">Message Triage Input</span>
            <span className="font-mono text-[11px] text-slate-400">
              Channel tag: {form.channel || 'Unspecified'}
            </span>
          </div>

          <form onSubmit={handleSubmit} noValidate>
            <div className="space-y-5 p-5">
              {serverError && (
                <div
                  role="alert"
                  className="flex items-start gap-2.5 rounded-md border border-rose-500/40 bg-rose-500/10 p-3.5 text-sm text-rose-200"
                >
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" aria-hidden="true" />
                  <span>{serverError}</span>
                </div>
              )}

              <div className="w-full space-y-1.5 md:max-w-[400px]">
                <label htmlFor="message-channel" className="block text-sm font-medium text-slate-200">
                  Source Channel (optional)
                </label>
                <select
                  id="message-channel"
                  name="channel"
                  value={form.channel}
                  onChange={handleChange('channel')}
                  disabled={isSubmitting}
                  className="ss-input"
                >
                  <option value="">Unspecified</option>
                  {MESSAGE_CHANNELS.map((ch) => (
                    <option key={ch} value={ch}>
                      {ch}
                    </option>
                  ))}
                </select>
                {errors.channel ? (
                  <p role="alert" className="text-xs text-rose-300">
                    {errors.channel}
                  </p>
                ) : (
                  <p className="text-xs text-slate-400">
                    Optional metadata — does not affect the ML prediction.
                  </p>
                )}
              </div>

              <div className="space-y-1.5">
                <div className="flex items-baseline justify-between gap-2">
                  <label htmlFor="message-text" className="block text-sm font-medium text-slate-200">
                    Message Text
                  </label>
                  <span className="font-mono text-[11px] tabular-nums text-slate-400">
                    {form.text.length.toLocaleString()}/{MESSAGE_LIMITS.TEXT_MAX.toLocaleString()}{' '}
                    chars
                  </span>
                </div>
                <textarea
                  id="message-text"
                  name="text"
                  rows={8}
                  maxLength={MESSAGE_LIMITS.TEXT_MAX}
                  placeholder="Paste the SMS, WhatsApp, Instagram, or Facebook message text…"
                  value={form.text}
                  onChange={handleChange('text')}
                  disabled={isSubmitting}
                  className={`ss-input resize-y leading-relaxed ${
                    errors.text
                      ? 'border-rose-500/70 focus:border-rose-400 focus:ring-rose-500/25'
                      : ''
                  }`}
                  required
                />
                {errors.text && (
                  <p role="alert" className="text-xs text-rose-300">
                    {errors.text}
                  </p>
                )}
                <p className="text-xs text-slate-400">
                  Privacy tip: Remove OTPs, passwords, phone numbers, financial details and other
                  personal information before submitting a message.
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-navy-700 bg-navy-900/50 px-5 py-3.5">
              <span className="font-mono text-[11px] text-slate-400">
                ML prediction + rule-based risk cues
              </span>
              <div className="flex flex-wrap items-center gap-2.5">
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={handleClear}
                  disabled={
                    isSubmitting ||
                    (!form.text &&
                      form.channel === 'SMS' &&
                      !errors.text &&
                      !errors.channel &&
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
                      <span>Analyzing Message...</span>
                    </>
                  ) : (
                    <>
                      <Send className="h-4 w-4" aria-hidden="true" />
                      <span>Analyze Message</span>
                    </>
                  )}
                </Button>
              </div>
            </div>
          </form>
        </section>

        {/* Right: Intelligence Rail */}
        <aside className="space-y-4">
          <div className="ss-panel space-y-2.5 border-amber-500/30 bg-amber-500/5 p-4">
            <div className="flex items-center gap-2 text-amber-300">
              <Cpu className="h-4 w-4 shrink-0" aria-hidden="true" />
              <h2 className="ss-label-mono text-amber-200">Model Benchmark</h2>
            </div>
            <p className="text-xs leading-relaxed text-slate-300">
              Model information: This classifier was evaluated on English SMS data with 85.86% spam
              recall. Predictions are statistical estimates and cannot guarantee that a message is
              safe or fraudulent.
            </p>
          </div>

          <div className="ss-panel space-y-2.5 p-4">
            <div className="flex items-center gap-2 text-emerald-400">
              <ShieldCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
              <h2 className="ss-label-mono text-slate-200">Privacy Protocol</h2>
            </div>
            <p className="text-xs leading-relaxed text-slate-300">
              Submitted messages are sent to our backend API for classification. Only metadata
              (channel and character length) and risk results are saved — raw message text is not
              retained.
            </p>
          </div>

          <div className="ss-card-blue space-y-2 p-4">
            <div className="flex items-center gap-2 text-ss-blue-light">
              <Info className="h-4 w-4 shrink-0" aria-hidden="true" />
              <h2 className="ss-label-mono text-slate-200">Layered Assessment</h2>
            </div>
            <p className="text-xs leading-relaxed text-slate-400">
              Independent risk indicators inspect urgency, payment language, credential/bank
              requests, unusually high daily income claims, and task-scam patterns alongside the
              statistical ML score.
            </p>
          </div>
        </aside>
      </div>
    </div>
  )
}
