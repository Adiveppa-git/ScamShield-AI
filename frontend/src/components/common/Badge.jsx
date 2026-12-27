const BADGE_CLASSES = {
  neutral: 'border-ss-border bg-ss-elevated text-slate-300',
  info: 'border-ss-blue-border bg-ss-blue-soft text-ss-blue-light',
  blue: 'border-ss-blue-border bg-ss-blue-soft text-ss-blue-light',
  teal: 'border-ss-accent-border bg-ss-accent-soft text-ss-accent',
  low: 'border-emerald-400/35 bg-emerald-400/12 text-emerald-300',
  medium: 'border-amber-400/40 bg-amber-400/12 text-amber-300',
  high: 'border-rose-400/40 bg-rose-400/12 text-rose-300',
}

export default function Badge({ children, variant = 'neutral', className = '' }) {
  const variantClass = BADGE_CLASSES[variant] || BADGE_CLASSES.neutral
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 font-mono text-[11px] font-medium tracking-tight ${variantClass} ${className}`.trim()}
    >
      {children}
    </span>
  )
}
