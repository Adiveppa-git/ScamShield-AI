import {
  AlertTriangle,
  CheckCircle2,
  Info,
  ShieldAlert,
  ShieldCheck,
  ShieldQuestion,
} from 'lucide-react'
import { RISK_LEVEL_BADGE_VARIANT } from '../../utils/constants'
import { formatAnalysisDate } from '../../utils/dashboardStats'
import Badge from '../common/Badge'
import Card from '../common/Card'
import EmailHeaderAnalysisPanel from './EmailHeaderAnalysisPanel'
import ScamCategoryAnalysisPanel from './ScamCategoryAnalysisPanel'

const PREDICTION_META = {
  legitimate: {
    label: 'Legitimate',
    badge: 'low',
    icon: ShieldCheck,
    accentBorder: 'border-l-emerald-400',
    iconClass: 'text-emerald-400',
  },
  phishing: {
    label: 'Phishing',
    badge: 'high',
    icon: ShieldAlert,
    accentBorder: 'border-l-rose-400',
    iconClass: 'text-rose-400',
  },
  scam: {
    label: 'Scam',
    badge: 'high',
    icon: ShieldQuestion,
    accentBorder: 'border-l-rose-400',
    iconClass: 'text-rose-400',
  },
}

const RISK_STROKE = {
  Low: 'var(--color-emerald-400)',
  Medium: 'var(--color-amber-400)',
  High: 'var(--color-rose-400)',
}

function RiskGauge({ score, level }) {
  const safeScore = Math.min(100, Math.max(0, Number(score) || 0))
  const r = 42
  const c = 2 * Math.PI * r
  const filled = (safeScore / 100) * c
  const stroke = RISK_STROKE[level] || 'var(--color-brand-500)'

  return (
    <div className="relative flex h-28 w-28 shrink-0 items-center justify-center">
      <svg
        viewBox="0 0 104 104"
        className="h-full w-full -rotate-90"
        role="progressbar"
        aria-label="Risk score"
        aria-valuenow={safeScore}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <circle cx="52" cy="52" r={r} fill="none" stroke="var(--color-navy-800)" strokeWidth="9" />
        <circle
          cx="52"
          cy="52"
          r={r}
          fill="none"
          stroke={stroke}
          strokeWidth="9"
          strokeLinecap="round"
          strokeDasharray={`${filled} ${c}`}
        />
      </svg>
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
        <span className="font-mono text-2xl font-bold tabular-nums leading-none text-ss-text">
          {safeScore}
        </span>
        <span className="mt-1 font-mono text-[10px] text-ss-muted">/ 100</span>
      </div>
    </div>
  )
}

export default function DetectionResultCard({ result }) {
  if (!result) return null

  const predMeta = PREDICTION_META[result.prediction] || {
    label: result.prediction || 'Unknown',
    badge: 'neutral',
    icon: ShieldQuestion,
    accentBorder: 'border-l-cyan-400',
    iconClass: 'text-cyan-300',
  }
  const PredictionIcon = predMeta.icon
  const riskVariant = RISK_LEVEL_BADGE_VARIANT[result.risk_level] || 'neutral'
  const rawConfidence =
    typeof result.model_confidence === 'number'
      ? result.model_confidence
      : typeof result.confidence === 'number'
        ? result.confidence
        : null
  const confidencePct = rawConfidence !== null ? Math.round(rawConfidence * 1000) / 10 : null
  const indicators = Array.isArray(result.suspicious_indicators)
    ? result.suspicious_indicators
    : []
  const reasons = Array.isArray(result.reasons) ? result.reasons : []

  return (
    <div className="space-y-5">
      {/* Executive Verdict Banner */}
      <section className={`ss-card overflow-hidden border-l-4 ${predMeta.accentBorder}`}>
        <div className="grid gap-6 p-5 md:grid-cols-[minmax(0,1fr)_auto] md:items-center md:p-6">
          <div className="grid gap-6 sm:grid-cols-2">
            {/* ML Prediction & Channel */}
            <div className="space-y-2">
              <p className="ss-label-mono">ML Prediction</p>
              <div className="flex items-center gap-2.5">
                <PredictionIcon className={`h-7 w-7 ${predMeta.iconClass}`} aria-hidden="true" />
                <span className="text-2xl font-bold tracking-tight text-ss-text">
                  {predMeta.label}
                </span>
              </div>
              <p className="text-xs capitalize text-ss-muted">
                Channel:{' '}
                <span className="font-medium text-slate-200">
                  {result.detection_type}
                  {result.channel ? ` · ${result.channel}` : ''}
                </span>
              </p>
            </div>

            {/* ML Confidence (strictly separated from risk score) */}
            <div className="space-y-2">
              <p className="ss-label-mono">Model Confidence</p>
              <p className="font-mono text-2xl font-bold tabular-nums text-ss-text">
                {confidencePct !== null ? `${confidencePct.toFixed(1)}%` : 'N/A'}
              </p>
              <div className="h-1.5 w-full max-w-[200px] overflow-hidden rounded-full bg-navy-800">
                <div
                  className="h-full rounded-full bg-ss-blue"
                  style={{ width: `${confidencePct ?? 0}%` }}
                />
              </div>
              <p className="text-[11px] text-ss-muted">
                Statistical output (separate from rule-based risk)
              </p>
            </div>
          </div>

          {/* Radial Risk Score Gauge */}
          <div className="flex items-center gap-4 border-t border-ss-border pt-4 md:border-l md:border-t-0 md:pl-6 md:pt-0">
            <RiskGauge score={result.risk_score} level={result.risk_level} />
            <div className="space-y-1.5">
              <p className="ss-label-mono">Risk Score</p>
              <Badge variant={riskVariant}>{result.risk_level} Risk</Badge>
              <p className="max-w-[140px] text-[11px] text-ss-muted">
                Low 0–29 · Med 30–69 · High 70–100
              </p>
            </div>
          </div>
        </div>

        {/* Forensic Metadata Strip */}
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-ss-blue-border/40 bg-ss-chrome/70 px-5 py-2.5 font-mono text-[11px] text-ss-muted md:px-6">
          {(result.analysis_id || result.id) && (
            <span>
              <span className="text-ss-blue-light/85">ID:</span>{' '}
              <span className="text-slate-200">{result.analysis_id || result.id}</span>
            </span>
          )}
          {result.model_name && (
            <span>
              <span className="text-ss-blue-light/85">Model:</span>{' '}
              <span className="text-slate-200">{result.model_name}</span>
            </span>
          )}
          {result.created_at && (
            <span>
              <span className="text-ss-blue-light/85">Recorded:</span>{' '}
              <span className="text-slate-200">{formatAnalysisDate(result.created_at)}</span>
            </span>
          )}
          {result.input_summary && (
            <span>
              <span className="text-ss-blue-light/85">Input:</span>{' '}
              <span className="text-slate-200">{result.input_summary}</span>
            </span>
          )}
        </div>
      </section>

      {/* Asymmetric Forensic Body */}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        <Card
          title="Assessment & Ordered Reasons"
          subtitle="Separates ML classification from rule-based signals."
          className="border-ss-blue-border/60"
        >
          <p className="text-sm leading-relaxed text-slate-200">{result.explanation}</p>
          {reasons.length > 0 && (
            <ol className="mt-4 space-y-2 border-t border-ss-border pt-4 text-xs text-slate-300">
              {reasons.map((reason, idx) => (
                <li
                  key={idx}
                  className="flex items-start gap-3 rounded-md border border-ss-border/80 bg-ss-chrome/60 px-3 py-2 transition-colors hover:border-ss-blue-border/60"
                >
                  <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border border-ss-blue-border bg-ss-blue-soft font-mono text-[10px] font-semibold text-ss-blue-light">
                    {idx + 1}
                  </span>
                  <span className="leading-relaxed">{reason}</span>
                </li>
              ))}
            </ol>
          )}
        </Card>

        <div className="space-y-5">
          <Card title="Recommended Action">
            <div className="ss-callout-emerald">{result.recommended_action}</div>
          </Card>

          <Card
            title="Suspicious Indicators"
            subtitle={
              indicators.length > 0
                ? `${indicators.length} rule-based signal(s) matched.`
                : 'No rule-based signals triggered.'
            }
          >
            {indicators.length > 0 ? (
              <ul className="space-y-2 text-xs text-amber-200">
                {indicators.map((ind, idx) => (
                  <li
                    key={idx}
                    className="flex items-start gap-2.5 rounded-md border border-amber-400/25 bg-amber-400/8 px-3 py-2"
                  >
                    <AlertTriangle
                      className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400"
                      aria-hidden="true"
                    />
                    <span className="leading-relaxed">{ind}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <div className="flex items-center gap-2 rounded-md border border-emerald-400/25 bg-emerald-400/8 px-3 py-2.5 text-xs text-emerald-300">
                <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>No rule-based suspicious indicators were matched in the input.</span>
              </div>
            )}
          </Card>
        </div>
      </div>

      {/* Optional Multi-Class Scam Category Analysis (Task 12.8 — additive, never alters binary verdict) */}
      {result.detection_type === 'message' && result.category_analysis && (
        <ScamCategoryAnalysisPanel categoryAnalysis={result.category_analysis} />
      )}

      {/* Optional Advanced Email Header Analysis (Task 11.9 — additive, never alters ML verdict) */}
      {result.detection_type === 'email' && result.header_analysis && (
        <EmailHeaderAnalysisPanel headerAnalysis={result.header_analysis} />
      )}

      {/* Model Limitation Footer */}
      {result.limitations_note && (
        <div className="ss-callout-blue flex items-start gap-2.5 text-xs text-slate-300">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-ss-blue-light" aria-hidden="true" />
          <p>
            <span className="font-mono text-[11px] font-semibold uppercase tracking-wide text-ss-blue-light">
              Model limitation:
            </span>{' '}
            {result.limitations_note}
          </p>
        </div>
      )}
    </div>
  )
}
