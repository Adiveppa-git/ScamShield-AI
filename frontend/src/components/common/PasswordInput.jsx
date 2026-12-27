import { Eye, EyeOff, Lock } from 'lucide-react'
import { useState } from 'react'

export default function PasswordInput({
  id,
  label = 'Password',
  error,
  hint,
  className = '',
  ...props
}) {
  const [visible, setVisible] = useState(false)

  return (
    <div className="w-full space-y-1.5">
      {label && (
        <label htmlFor={id} className="block text-sm font-medium text-slate-200">
          {label}
        </label>
      )}
      <div className="relative">
        <Lock
          className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
          aria-hidden="true"
        />
        <input
          id={id}
          type={visible ? 'text' : 'password'}
          className={`ss-input pl-10 pr-10 ${
            error ? 'border-rose-500/70 focus:border-rose-400 focus:ring-rose-500/25' : ''
          } ${className}`.trim()}
          {...props}
        />
        <button
          type="button"
          onClick={() => setVisible((prev) => !prev)}
          aria-label={visible ? 'Hide password' : 'Show password'}
          aria-pressed={visible}
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1 text-slate-400 transition-colors hover:bg-ss-blue-soft hover:text-ss-blue-light focus:outline-none focus:ring-2 focus:ring-ss-blue/35"
        >
          {visible ? (
            <EyeOff className="h-4 w-4" aria-hidden="true" />
          ) : (
            <Eye className="h-4 w-4" aria-hidden="true" />
          )}
        </button>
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
