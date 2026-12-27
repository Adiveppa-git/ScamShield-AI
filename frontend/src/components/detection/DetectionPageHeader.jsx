import Badge from '../common/Badge'

export default function DetectionPageHeader({
  icon: Icon,
  title,
  description,
  modelLabel,
  securityNote,
}) {
  return (
    <header className="ss-card p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-4">
          {Icon && (
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl border border-teal-500/30 bg-teal-500/10 text-teal-400">
              <Icon className="h-6 w-6" aria-hidden="true" />
            </div>
          )}
          <div className="space-y-1">
            <h1 className="text-2xl font-bold tracking-tight text-ss-text">{title}</h1>
            <p className="max-w-2xl text-sm text-slate-300">{description}</p>
          </div>
        </div>
        {modelLabel && <Badge variant="info">{modelLabel}</Badge>}
      </div>
      {securityNote && (
        <div className="mt-4 rounded-xl border border-teal-500/30 bg-teal-500/10 px-4 py-2.5 text-xs text-teal-200">
          {securityNote}
        </div>
      )}
    </header>
  )
}
