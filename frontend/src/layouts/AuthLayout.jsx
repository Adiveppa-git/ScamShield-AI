import { Link2, MailWarning, MessageSquareWarning, ShieldCheck } from 'lucide-react'
import { Link, Outlet } from 'react-router-dom'
import { ROUTES } from '../utils/constants'

const CAPABILITIES = [
  {
    icon: MailWarning,
    title: 'Email Phishing Analysis',
    desc: 'TF-IDF + Logistic Regression classification with rule-based indicator correlation.',
  },
  {
    icon: MessageSquareWarning,
    title: 'Multi-Channel Message Defense',
    desc: 'Inspect SMS, WhatsApp, Instagram, and Facebook texts for scam signals.',
  },
  {
    icon: Link2,
    title: 'Zero-Visit URL Inspection',
    desc: '16 static URL features extracted locally — submitted links are never fetched.',
  },
]

const TECH_FOOTER_TEXT =
  'Argon2id Password Hashing · JWT Bearer Auth · Zero-Visit Static URL Analysis'

export default function AuthLayout() {
  return (
    <div className="grid min-h-screen w-full overflow-x-hidden bg-ss-bg text-ss-text lg:grid-cols-[minmax(0,1.1fr)_minmax(0,0.9fr)]">
      {/* Left enterprise security showcase */}
      <aside className="ss-soc-grid relative hidden min-w-0 flex-col justify-between gap-8 overflow-hidden border-r border-ss-border bg-ss-chrome p-8 lg:flex xl:p-12 2xl:p-16">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -left-24 -top-24 h-80 w-80 rounded-full bg-emerald-500/10 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 right-0 h-96 w-96 rounded-full bg-ss-blue/12 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute right-10 top-16 h-64 w-64 rounded-full bg-ss-cyan/7 blur-3xl"
        />

        <Link to={ROUTES.DASHBOARD} className="relative flex w-fit items-center gap-3">
          <div className="ss-brand-badge flex h-10 w-10 items-center justify-center rounded-md">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <p className="text-lg font-bold leading-none tracking-tight text-ss-text">
              ScamShield AI
            </p>
            <p className="mt-1 font-mono text-[10px] uppercase tracking-[0.16em] text-ss-accent">
              Security Operations Console
            </p>
          </div>
        </Link>

        <div className="relative w-full max-w-xl space-y-5">
          <div className="space-y-3">
            <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-ss-blue-light">
              Multi-Channel Cyber Fraud Defense
            </p>
            <h1 className="text-3xl font-bold leading-tight tracking-tight text-ss-text xl:text-4xl">
              Investigate suspicious emails, messages, and URLs with explainable risk signals.
            </h1>
            <p className="text-sm leading-relaxed text-ss-muted">
              A focused investigation console separating machine-learning predictions from
              transparent rule-based risk assessments — backed by strict per-account isolation.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-2.5">
            {CAPABILITIES.map(({ icon: Icon, title, desc }, idx) => (
              <div
                key={title}
                className="flex min-h-[76px] items-start gap-3.5 rounded-md border border-ss-border bg-ss-surface/85 px-4 py-3 backdrop-blur-xs transition-colors duration-150 hover:border-ss-blue-border hover:bg-ss-elevated/90"
              >
                <div
                  className={`mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-md border transition-colors duration-150 ${
                    idx === 1
                      ? 'border-ss-accent-border bg-ss-accent-soft text-ss-accent'
                      : 'border-ss-blue-border bg-ss-blue-soft text-ss-blue-light'
                  }`}
                >
                  <Icon className="h-4 w-4" aria-hidden="true" />
                </div>
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold leading-snug text-ss-text">{title}</p>
                  <p className="mt-0.5 text-xs leading-relaxed text-ss-muted">{desc}</p>
                </div>
              </div>
            ))}
          </div>
        </div>

        <p className="relative font-mono text-[11px] leading-relaxed tracking-[0.02em] text-slate-400">
          {TECH_FOOTER_TEXT}
        </p>
      </aside>

      {/* Right authentication panel */}
      <main className="ss-ambient-canvas flex min-w-0 flex-col items-center justify-center px-4 py-6 sm:px-8 sm:py-8 lg:py-10">
        {/* Compact branding & headline for tablet and mobile single-column layout */}
        <div className="mb-5 flex w-full max-w-[420px] flex-col items-center text-center sm:mb-6 lg:hidden">
          <Link to={ROUTES.DASHBOARD} className="flex items-center gap-2.5 text-ss-text">
            <div className="ss-brand-badge flex h-9 w-9 shrink-0 items-center justify-center rounded-md">
              <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            </div>
            <div className="text-left">
              <p className="text-base font-bold leading-none">ScamShield AI</p>
              <p className="mt-0.5 font-mono text-[10px] uppercase tracking-wider text-ss-accent">
                Security Operations Console
              </p>
            </div>
          </Link>
          <p className="mt-3 text-sm font-medium leading-snug text-slate-300">
            Investigate suspicious emails, messages, and URLs with explainable risk signals.
          </p>
        </div>

        <div className="w-full min-w-0 max-w-[420px]">
          <Outlet />
        </div>

        <p className="mt-5 w-full max-w-[420px] text-center font-mono text-[11px] leading-relaxed tracking-[0.02em] text-slate-400 sm:mt-6 lg:hidden">
          {TECH_FOOTER_TEXT}
        </p>
      </main>
    </div>
  )
}
