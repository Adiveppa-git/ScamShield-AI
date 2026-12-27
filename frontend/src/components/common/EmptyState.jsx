export default function EmptyState({
  icon: Icon,
  title = 'No records found',
  description = 'Items will appear here once available.',
  action,
  className = '',
}) {
  return (
    <div
      className={`flex flex-col items-center justify-center rounded-md border border-dashed border-ss-border bg-ss-chrome/40 px-5 py-9 text-center ${className}`.trim()}
    >
      {Icon && (
        <div className="mb-3 flex h-9 w-9 items-center justify-center rounded-md border border-ss-blue-border/50 bg-ss-elevated text-ss-blue-light/85">
          <Icon className="h-4 w-4" aria-hidden="true" />
        </div>
      )}
      <h3 className="text-sm font-semibold text-ss-text">{title}</h3>
      <p className="mt-1 max-w-sm text-xs leading-relaxed text-ss-muted">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}
