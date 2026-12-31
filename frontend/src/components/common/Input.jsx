export default function Input({
  id,
  label,
  error,
  hint,
  icon: Icon,
  className = '',
  ...props
}) {
  return (
    <div className="w-full space-y-1.5">
      {label && (
        <label htmlFor={id} className="block text-sm font-medium text-slate-200">
          {label}
        </label>
      )}
      <div className="relative">
        {Icon && (
          <Icon
            className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
            aria-hidden="true"
          />
        )}
        <input
          id={id}
          aria-invalid={error ? 'true' : undefined}
          className={`ss-input ${Icon ? 'pl-10' : ''} ${
            error ? 'border-rose-500/70 focus:border-rose-400 focus:ring-rose-500/25' : ''
          } ${className}`.trim()}
          {...props}
        />
      </div>
      {error && (
        <p role="alert" className="text-xs text-rose-300">
          {error}
        </p>
      )}
      {!error && hint && <p className="text-xs text-slate-400">{hint}</p>}
    </div>
  )
}
