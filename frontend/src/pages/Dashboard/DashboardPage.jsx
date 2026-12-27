import {
  Activity,
  ArrowRight,
  FileCheck2,
  Link2,
  MailWarning,
  MessageSquareWarning,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import Badge from '../../components/common/Badge'
import Button from '../../components/common/Button'
import Card from '../../components/common/Card'
import EmptyState from '../../components/common/EmptyState'
import ErrorState from '../../components/common/ErrorState'
import DashboardSkeleton from '../../components/dashboard/DashboardSkeleton'
import { useAuth } from '../../hooks/useAuth'
import { dashboardService } from '../../services/dashboardService'
import { RISK_LEVEL_BADGE_VARIANT, ROUTES } from '../../utils/constants'
import { formatAnalysisDate, mapSummaryToDashboardView } from '../../utils/dashboardStats'

const LAUNCH_ACTIONS = [
  { label: 'Scan Email', to: ROUTES.DETECT_EMAIL, icon: MailWarning },
  { label: 'Scan Message', to: ROUTES.DETECT_MESSAGE, icon: MessageSquareWarning },
  { label: 'Scan URL', to: ROUTES.DETECT_URL, icon: Link2 },
]

const TYPE_ICONS = {
  email: MailWarning,
  message: MessageSquareWarning,
  url: Link2,
}

const PREDICTION_BADGE_VARIANT = {
  legitimate: 'low',
  phishing: 'high',
  scam: 'high',
}

function OutcomeDonutChart({ legitimate, flagged, total }) {
  const radius = 56
  const stroke = 14
  const circumference = 2 * Math.PI * radius
  const legitFrac = total > 0 ? Math.min(1, Math.max(0, legitimate / total)) : 0
  const flaggedFrac = total > 0 ? Math.min(1, Math.max(0, flagged / total)) : 0
  const legitLen = legitFrac * circumference
  const flaggedLen = flaggedFrac * circumference

  return (
    <div className="relative flex h-40 w-40 shrink-0 items-center justify-center">
      <svg
        viewBox="0 0 144 144"
        className="h-full w-full -rotate-90"
        role="img"
        aria-label={`Detection outcome: ${legitimate} legitimate, ${flagged} phishing or scam`}
      >
        <circle
          cx="72"
          cy="72"
          r={radius}
          fill="none"
          stroke="var(--color-navy-800)"
          strokeWidth={stroke}
        />
        {total > 0 && legitLen > 0 && (
          <circle
            cx="72"
            cy="72"
            r={radius}
            fill="none"
            stroke="var(--color-brand-500)"
            strokeWidth={stroke}
            strokeDasharray={`${legitLen} ${circumference}`}
            strokeDashoffset="0"
          />
        )}
        {total > 0 && flaggedLen > 0 && (
          <circle
            cx="72"
            cy="72"
            r={radius}
            fill="none"
            stroke="var(--color-rose-400)"
            strokeWidth={stroke}
            strokeDasharray={`${flaggedLen} ${circumference}`}
            strokeDashoffset={`${-legitLen}`}
          />
        )}
      </svg>
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
        <span className="font-mono text-2xl font-bold tabular-nums text-ss-text">{total}</span>
        <span className="font-mono text-[10px] uppercase tracking-widest text-ss-muted">
          Total
        </span>
      </div>
    </div>
  )
}

export default function DashboardPage() {
  const { user } = useAuth()
  const [refreshKey, setRefreshKey] = useState(0)
  const [state, setState] = useState({ status: 'loading', stats: null, error: null })

  useEffect(() => {
    const controller = new AbortController()
    let cancelled = false

    Promise.all([
      dashboardService.getSummary({ signal: controller.signal }),
      dashboardService.getRecent({ limit: 5, signal: controller.signal }),
    ])
      .then(([summary, recent]) => {
        if (cancelled) return
        setState({
          status: 'success',
          stats: mapSummaryToDashboardView(summary, recent?.items),
          error: null,
        })
      })
      .catch((err) => {
        if (cancelled) return
        setState({
          status: 'error',
          stats: null,
          error: err?.message || 'Unable to load your security dashboard data.',
        })
      })

    return () => {
      cancelled = true
      controller.abort()
    }
  }, [refreshKey])

  const handleRefresh = () => {
    setState({ status: 'loading', stats: null, error: null })
    setRefreshKey((prev) => prev + 1)
  }

  if (state.status === 'loading') {
    return <DashboardSkeleton />
  }

  if (state.status === 'error') {
    return (
      <div className="space-y-5">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="ss-label-mono">Operations Overview</p>
            <h1 className="mt-1 text-2xl font-bold tracking-tight text-ss-text">
              Security Dashboard
            </h1>
          </div>
        </header>
        <ErrorState
          title="Dashboard telemetry unavailable"
          message={state.error}
          onRetry={handleRefresh}
          retryLabel="Retry"
        />
      </div>
    )
  }

  const stats = state.stats
  const hasHistory = stats.totalAnalyses > 0

  const kpis = [
    {
      label: 'Total Analyses',
      value: stats.totalAnalyses,
      dot: 'bg-ss-blue',
      sub: 'Account lifetime',
    },
    {
      label: 'Phishing Detected',
      value: stats.phishingDetected,
      dot: 'bg-amber-400',
      sub: 'Email & URL',
    },
    {
      label: 'Scams Detected',
      value: stats.scamsDetected,
      dot: 'bg-teal-400',
      sub: 'Message channel',
    },
    {
      label: 'Legitimate',
      value: stats.legitimateDetected,
      dot: 'bg-emerald-400',
      sub: 'Across channels',
    },
    {
      label: 'High-Risk Alerts',
      value: stats.highRiskAnalyses,
      dot: 'bg-rose-400',
      sub: 'Score 70–100',
    },
  ]

  return (
    <div className="space-y-5">
      {/* Command Header + Inline Quick Launch */}
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-ss-border pb-4">
        <div>
          <p className="ss-label-mono text-ss-blue-light">Operations Overview</p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-ss-text">
            Security Dashboard
          </h1>
          <p className="mt-1 text-xs text-ss-muted">
            Live detection telemetry for{' '}
            <span className="font-medium text-slate-200">{user?.name || 'your account'}</span>
            {user?.email ? ` (${user.email})` : ''}.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {LAUNCH_ACTIONS.map(({ label, to, icon: Icon }) => (
            <Link key={to} to={to} className="ss-btn-secondary px-3 py-1.5 text-xs">
              <Icon className="h-3.5 w-3.5 text-ss-accent" aria-hidden="true" />
              <span>{label}</span>
            </Link>
          ))}
          <Button variant="ghost" size="sm" onClick={handleRefresh} aria-label="Refresh dashboard">
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Refresh</span>
          </Button>
        </div>
      </header>

      {/* Unified Divided Telemetry KPI Strip */}
      <section
        aria-label="Key statistics"
        className="ss-card grid grid-cols-2 divide-y divide-ss-border sm:grid-cols-3 lg:grid-cols-5 lg:divide-x lg:divide-y-0"
      >
        {kpis.map(({ label, value, dot, sub }) => (
          <div key={label} className="flex flex-col justify-between px-5 py-4">
            <div className="flex items-center gap-2">
              <span className={`h-2 w-2 rounded-full ${dot}`} aria-hidden="true" />
              <span className="font-mono text-[10px] font-medium uppercase tracking-wider text-ss-muted">
                {label}
              </span>
            </div>
            <div className="mt-2.5 flex items-baseline justify-between gap-2">
              <span className="font-mono text-3xl font-bold tabular-nums tracking-tight text-ss-text">
                {value}
              </span>
              <span className="truncate text-[11px] text-slate-500">{sub}</span>
            </div>
          </div>
        ))}
      </section>

      {/* Asymmetric Analytics Grid */}
      <section className="grid gap-5 lg:grid-cols-12" aria-label="Dashboard charts">
        {/* Left: SVG Donut Chart — Detection Outcome */}
        <Card
          title="Detection Outcome"
          subtitle="Legitimate versus phishing & scam verdicts."
          className="lg:col-span-5"
        >
          {hasHistory ? (
            <div className="flex flex-col items-center gap-6 sm:flex-row">
              <OutcomeDonutChart
                legitimate={stats.legitimateDetected}
                flagged={stats.flaggedDetected}
                total={stats.totalAnalyses}
              />
              <div className="w-full min-w-0 flex-1 space-y-3">
                {stats.outcomeDistribution.map((item) => (
                  <div
                    key={item.key}
                    className="rounded-md border border-ss-border bg-ss-chrome/70 px-3.5 py-2.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className={`text-xs font-semibold ${item.textClass}`}>
                        {item.label}
                      </span>
                      <span className="font-mono text-xs tabular-nums text-ss-text">
                        {item.count} ({item.percent}%)
                      </span>
                    </div>
                    <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-navy-800">
                      <div
                        className={`h-full rounded-full ${item.barClass}`}
                        style={{ width: `${item.percent}%` }}
                      />
                    </div>
                  </div>
                ))}
                <div className="flex items-center justify-between border-t border-ss-border pt-2 font-mono text-[11px] text-ss-muted tabular-nums">
                  <span className="text-ss-blue-light/90">Phishing: {stats.phishingDetected}</span>
                  <span>Scam: {stats.scamsDetected}</span>
                </div>
              </div>
            </div>
          ) : (
            <EmptyState
              icon={ShieldCheck}
              title="No outcome data yet"
              description="Run an email, message, or URL scan to populate your outcome distribution."
            />
          )}
        </Card>

        {/* Right: Dual Precision Meters — Risk Distribution + Channel Breakdown */}
        <Card
          title="Risk & Channel Telemetry"
          subtitle="Exact server-side aggregates from GET /api/v1/dashboard/summary."
          className="lg:col-span-7 border-ss-blue-border/70"
        >
          {hasHistory ? (
            <div className="grid gap-6 md:grid-cols-2">
              {/* Risk Distribution */}
              <div className="space-y-3.5">
                <p className="ss-label-mono">Risk Distribution</p>
                <div
                  className="flex h-2.5 w-full overflow-hidden rounded-sm bg-navy-800"
                  role="img"
                  aria-label="Risk distribution segmented bar"
                >
                  {stats.riskDistribution.map((item) =>
                    item.percent > 0 ? (
                      <div
                        key={item.key}
                        className={`${item.barClass} transition-all duration-300`}
                        style={{ width: `${item.percent}%` }}
                        title={`${item.label}: ${item.count} (${item.percent}%)`}
                      />
                    ) : null,
                  )}
                </div>
                <div className="space-y-3 pt-1">
                  {stats.riskDistribution.map((item) => (
                    <div key={item.key} className="space-y-1">
                      <div className="flex items-center justify-between text-xs">
                        <span className={`font-medium ${item.textClass}`}>{item.label}</span>
                        <span className="font-mono tabular-nums text-slate-300">
                          {item.count} · {item.percent}%
                        </span>
                      </div>
                      <div
                        className="h-1.5 w-full overflow-hidden rounded-sm bg-navy-800"
                        role="progressbar"
                        aria-label={item.label}
                        aria-valuenow={item.percent}
                        aria-valuemin={0}
                        aria-valuemax={100}
                      >
                        <div
                          className={`h-full rounded-sm ${item.barClass}`}
                          style={{ width: `${item.percent}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Channel Breakdown */}
              <div className="space-y-3.5 md:border-l md:border-ss-border md:pl-6">
                <p className="ss-label-mono">Detection Channels</p>
                <div className="space-y-3.5 pt-1">
                  {stats.typeBreakdown.map((item) => {
                    const Icon = TYPE_ICONS[item.key] || Activity
                    return (
                      <div key={item.key} className="space-y-1">
                        <div className="flex items-center justify-between text-xs">
                          <span className="flex items-center gap-2 font-medium text-slate-200">
                            <Icon className={`h-3.5 w-3.5 ${item.textClass}`} aria-hidden="true" />
                            <span>{item.label}</span>
                          </span>
                          <span className="font-mono tabular-nums text-slate-300">
                            {item.count} · {item.percent}%
                          </span>
                        </div>
                        <div
                          className="h-2 w-full overflow-hidden rounded-sm bg-navy-800"
                          role="progressbar"
                          aria-label={item.label}
                          aria-valuenow={item.percent}
                          aria-valuemin={0}
                          aria-valuemax={100}
                        >
                          <div
                            className={`h-full rounded-sm ${item.barClass}`}
                            style={{ width: `${item.percent}%` }}
                          />
                        </div>
                      </div>
                    )
                  })}
                </div>
              </div>
            </div>
          ) : (
            <EmptyState
              icon={ShieldAlert}
              title="No telemetry recorded"
              description="Risk bands and channel splits will render automatically after your first analysis."
            />
          )}
        </Card>
      </section>

      {/* Full-Width Recent Analyses Ledger */}
      <Card
        title="Recent Analyses"
        subtitle="Latest 5 investigations saved to your account."
        action={
          hasHistory && (
            <Link
              to={ROUTES.HISTORY}
              className="ss-link-blue inline-flex items-center gap-1"
            >
              <span>Open Ledger</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          )
        }
      >
        {stats.recentAnalyses.length > 0 ? (
          <div className="-mx-5 overflow-x-auto px-5">
            <table className="w-full min-w-[660px] text-left text-xs">
              <thead>
                <tr className="border-b border-ss-border font-mono text-[10px] uppercase tracking-wider text-slate-500">
                  <th className="pb-2.5 pr-4 font-semibold">Channel</th>
                  <th className="pb-2.5 pr-4 font-semibold">Verdict</th>
                  <th className="pb-2.5 pr-4 font-semibold">Risk Score</th>
                  <th className="pb-2.5 pr-4 font-semibold">Severity</th>
                  <th className="pb-2.5 pr-4 font-semibold">Timestamp</th>
                  <th className="pb-2.5 text-right font-semibold">Report</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ss-border/70">
                {stats.recentAnalyses.map((item) => {
                  const Icon = TYPE_ICONS[item.detection_type] || Activity
                  const predVariant = PREDICTION_BADGE_VARIANT[item.prediction] || 'neutral'
                  const riskVariant = RISK_LEVEL_BADGE_VARIANT[item.risk_level] || 'neutral'
                  return (
                    <tr
                      key={item.id}
                      className="ss-row-hover"
                    >
                      <td className="py-3 pr-4">
                        <span className="flex items-center gap-2 font-medium capitalize text-slate-200">
                          <Icon className="h-3.5 w-3.5 text-ss-blue-light" aria-hidden="true" />
                          <span>{item.detection_type}</span>
                        </span>
                      </td>
                      <td className="py-3 pr-4">
                        <Badge variant={predVariant} className="capitalize">
                          {item.prediction}
                        </Badge>
                      </td>
                      <td className="py-3 pr-4 font-mono font-semibold tabular-nums text-ss-text">
                        {item.risk_score}/100
                      </td>
                      <td className="py-3 pr-4">
                        <Badge variant={riskVariant}>{item.risk_level}</Badge>
                      </td>
                      <td className="py-3 pr-4 font-mono text-[11px] text-ss-muted">
                        {formatAnalysisDate(item.created_at)}
                      </td>
                      <td className="py-3 text-right">
                        <Link
                          to={`/results/${encodeURIComponent(item.id)}`}
                          className="ss-link-blue inline-flex items-center gap-1 text-[11px]"
                        >
                          <span>Inspect</span>
                          <ArrowRight className="h-3 w-3" aria-hidden="true" />
                        </Link>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState
            icon={FileCheck2}
            title="No analyses yet"
            description="Submit an email, message, or URL to inspect your recent detection reports here."
            action={
              <Link to={ROUTES.DETECT_EMAIL} className="ss-btn-primary text-xs">
                Launch Email Analysis
              </Link>
            }
          />
        )}
      </Card>
    </div>
  )
}
