const TONE_CLASSES = {
  blue: 'bg-brand-500/15 text-brand-400 border-brand-500/30',
  teal: 'bg-teal-500/15 text-teal-400 border-teal-500/30',
  emerald: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  amber: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  rose: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
}

export default function StatCard({ label, value, subtitle, icon: Icon, tone = 'blue' }) {
  const toneClass = TONE_CLASSES[tone] || TONE_CLASSES.blue

  return (
    <div className="ss-card flex flex-col justify-between p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-400">{label}</p>
          <p className="mt-2 text-3xl font-bold tracking-tight text-ss-text tabular-nums">
            {value}
          </p>
        </div>
        {Icon && (
          <div
            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border ${toneClass}`}
          >
            <Icon className="h-5 w-5" aria-hidden="true" />
          </div>
        )}
      </div>
      {subtitle && <p className="mt-3 text-xs text-slate-400">{subtitle}</p>}
    </div>
  )
}
