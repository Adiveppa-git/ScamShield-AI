export default function Card({ title, subtitle, action, children, className = '' }) {
  return (
    <section className={`ss-card overflow-hidden ${className}`.trim()}>
      {(title || subtitle || action) && (
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-ss-border bg-ss-chrome/60 px-5 py-3.5">
          <div className="min-w-0">
            {title && (
              <h2 className="text-sm font-semibold tracking-tight text-ss-text">{title}</h2>
            )}
            {subtitle && <p className="mt-0.5 text-xs text-ss-muted">{subtitle}</p>}
          </div>
          {action && <div className="shrink-0">{action}</div>}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  )
}
