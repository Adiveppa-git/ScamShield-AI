import { Loader2 } from 'lucide-react'

export default function LoadingState({ message = 'Loading...', className = '' }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={`ss-card flex flex-col items-center justify-center px-6 py-10 text-center ${className}`.trim()}
    >
      <Loader2 className="h-6 w-6 animate-spin text-ss-accent" aria-hidden="true" />
      <p className="mt-3 font-mono text-xs uppercase tracking-wider text-ss-muted">{message}</p>
    </div>
  )
}
