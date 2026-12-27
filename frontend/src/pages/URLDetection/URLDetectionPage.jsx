import {
  AlertCircle,
  AlertTriangle,
  Cpu,
  Globe,
  Link2,
  Loader2,
  RotateCcw,
  Search,
  ShieldCheck,
  WifiOff,
} from 'lucide-react'
import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Badge from '../../components/common/Badge'
import Button from '../../components/common/Button'
import Input from '../../components/common/Input'
import { detectionService } from '../../services/detectionService'
import { URL_LIMITS, validateUrlForm } from '../../utils/detectionValidation'
import { isValidObjectId } from '../../utils/historyHelpers'
import { formatApiErrorMessage } from '../../utils/validation'

const STATIC_CHECKS = [
  { label: 'Lexical & Host Parsing', icon: Globe, tone: 'text-ss-blue-light' },
  { label: 'No DNS Resolution', icon: WifiOff, tone: 'text-ss-cyan' },
  { label: 'Zero HTTP Fetching', icon: ShieldCheck, tone: 'text-emerald-400' },
]

export default function URLDetectionPage() {
  const navigate = useNavigate()
  const submittingRef = useRef(false)

  const [url, setUrl] = useState('')
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  const handleChange = (event) => {
    setUrl(event.target.value)
    setErrors({})
    setServerError('')
  }

  const handleClear = () => {
    if (submittingRef.current) return
    setUrl('')
    setErrors({})
    setServerError('')
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    if (submittingRef.current) return

    const nextErrors = validateUrlForm({ url })
    if (Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors)
      return
    }

    submittingRef.current = true
    setIsSubmitting(true)
    setServerError('')

    try {
      const result = await detectionService.detectURL({ url: url.trim() })
      const analysisId = typeof result?.analysis_id === 'string' ? result.analysis_id.trim() : ''
      if (!isValidObjectId(analysisId)) {
        setServerError(
          'URL analysis completed, but the server did not return a valid saved analysis ID.',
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
        setServerError(formatApiErrorMessage(err, 'URL analysis failed. Please try again.'))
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
            <Link2 className="h-4 w-4" aria-hidden="true" />
            <span className="ss-label-mono text-ss-blue-light">Workspace / Static URL</span>
          </div>
          <h1 className="text-xl font-semibold tracking-tight text-ss-text sm:text-2xl">
            Malicious URL Detection
          </h1>
          <p className="max-w-2xl text-sm text-slate-400">
            Analyze suspicious website addresses using 16 static URL features and our trained
            Random Forest classifier.
          </p>
        </div>
        <Badge variant="info">Random Forest (16 Static Features)</Badge>
      </header>

      {/* Two-Pane Investigation Workbench */}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px] lg:items-start">
        {/* Left: Zero-Visit Static Inspection Pane */}
        <section className="ss-card overflow-hidden">
          <div className="flex items-start gap-2.5 border-b border-emerald-500/25 bg-emerald-500/8 px-5 py-3 text-xs leading-relaxed text-emerald-200">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" aria-hidden="true" />
            <p>
              Zero-visit guarantee: Submitted URLs are analyzed as text only. ScamShield AI never
              opens, fetches, resolves via DNS or loads previews from submitted URLs.
            </p>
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

              <div className="space-y-1.5">
                <Input
                  id="url-input"
                  name="url"
                  type="url"
                  label="Website URL"
                  placeholder="https://example.com"
                  icon={Link2}
                  maxLength={URL_LIMITS.URL_MAX}
                  value={url}
                  onChange={handleChange}
                  error={errors.url}
                  hint={`${url.length}/${URL_LIMITS.URL_MAX} characters`}
                  disabled={isSubmitting}
                  className="font-mono text-[13px]"
                  required
                />
                <p className="text-xs text-slate-400">
                  Privacy tip: Avoid submitting URLs containing personal access tokens, session IDs
                  or private credentials.
                </p>
              </div>

              {/* Static Analysis Pipeline Indicators */}
              <div className="grid gap-2.5 sm:grid-cols-3">
                {STATIC_CHECKS.map(({ label, icon: Icon, tone }) => (
                  <div
                    key={label}
                    className="flex items-center gap-2 rounded-md border border-navy-700 bg-navy-900/70 px-3 py-2.5 text-xs text-slate-300 transition-colors hover:border-ss-blue-border/70"
                  >
                    <Icon className={`h-3.5 w-3.5 shrink-0 ${tone}`} aria-hidden="true" />
                    <span className="truncate font-medium">{label}</span>
                  </div>
                ))}
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-navy-700 bg-navy-900/50 px-5 py-3.5">
              <span className="font-mono text-[11px] text-slate-400">
                Requires http:// or https:// scheme
              </span>
              <div className="flex flex-wrap items-center gap-2.5">
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={handleClear}
                  disabled={isSubmitting || (!url && !errors.url && !serverError)}
                >
                  <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Clear Input</span>
                </Button>
                <Button type="submit" disabled={isSubmitting}>
                  {isSubmitting ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>Analyzing URL...</span>
                    </>
                  ) : (
                    <>
                      <Search className="h-4 w-4" aria-hidden="true" />
                      <span>Analyze URL</span>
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
              <h2 className="ss-label-mono text-slate-200">Extraction Spec</h2>
            </div>
            <dl className="mt-3 divide-y divide-navy-700/70 text-xs">
              <div className="flex items-center justify-between gap-2 py-2">
                <dt className="text-slate-400">Algorithm</dt>
                <dd className="font-medium text-slate-100">Random Forest</dd>
              </div>
              <div className="flex items-center justify-between gap-2 py-2">
                <dt className="text-slate-400">Feature Count</dt>
                <dd className="font-mono text-slate-100">16 Static</dd>
              </div>
              <div className="flex items-center justify-between gap-2 py-2">
                <dt className="text-slate-400">Network Access</dt>
                <dd className="font-medium text-emerald-400">None</dd>
              </div>
              <div className="flex items-center justify-between gap-2 py-2">
                <dt className="text-slate-400">Mode</dt>
                <dd className="text-slate-100">Lexical Text Only</dd>
              </div>
            </dl>
          </div>

          <div className="ss-panel space-y-2.5 p-4">
            <div className="flex items-center gap-2 text-emerald-400">
              <ShieldCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
              <h2 className="ss-label-mono text-slate-200">History Privacy</h2>
            </div>
            <p className="text-xs leading-relaxed text-slate-300">
              Enter a full URL starting with http:// or https://. Submitted URLs are sent to our
              backend API for static parsing; only the scheme and hostname are saved in history —
              paths, query parameters, and tokens are excluded.
            </p>
          </div>

          <div className="ss-panel space-y-2 border-amber-500/30 bg-amber-500/5 p-4">
            <div className="flex items-center gap-2 text-amber-300">
              <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
              <h2 className="ss-label-mono text-amber-200">Dataset Limitation</h2>
            </div>
            <p className="text-xs leading-relaxed text-slate-300">
              Known dataset limitation: Legitimate training URLs in PhiUSIIL were predominantly
              root-level HTTPS homepages without paths or query strings, so legitimate deep URLs
              may occasionally be flagged conservatively.
            </p>
          </div>
        </aside>
      </div>
    </div>
  )
}
