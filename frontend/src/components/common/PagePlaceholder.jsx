import Badge from './Badge'
import Card from './Card'

export default function PagePlaceholder({
  icon: Icon,
  title,
  description,
  route,
  plannedTask,
  children,
}) {
  return (
    <div className="mx-auto w-full max-w-5xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex items-start gap-4">
          {Icon && (
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl border border-teal-500/30 bg-teal-500/10 text-teal-400">
              <Icon className="h-6 w-6" aria-hidden="true" />
            </div>
          )}
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-ss-text">{title}</h1>
            <p className="mt-1 text-sm text-slate-300">{description}</p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {route && <Badge variant="info">{route}</Badge>}
          {plannedTask && <Badge variant="teal">{plannedTask}</Badge>}
        </div>
      </div>

      <Card
        title="Module Shell Ready"
        subtitle="Routing, layout, and design-system foundation are configured for this screen."
      >
        {children || (
          <p className="text-sm leading-relaxed text-slate-300">
            Full interactive workflow and backend API integration for this view are intentionally
            deferred to the upcoming Milestone 7 task.
          </p>
        )}
      </Card>
    </div>
  )
}
