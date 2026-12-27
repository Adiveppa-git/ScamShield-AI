import { AlertCircle } from 'lucide-react'
import Button from './Button'

export default function ErrorState({
  title = 'Something went wrong',
  message = 'Unable to complete the request. Please try again.',
  onRetry,
  retryLabel = 'Try Again',
  className = '',
}) {
  return (
    <div
      role="alert"
      className={`ss-card flex flex-col items-center justify-center px-6 py-10 text-center ${className}`.trim()}
    >
      <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-md border border-rose-400/40 bg-rose-400/10 text-rose-300">
        <AlertCircle className="h-5 w-5" aria-hidden="true" />
      </div>
      <h3 className="text-sm font-semibold text-ss-text">{title}</h3>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-ss-muted">{message}</p>
      {onRetry && (
        <Button variant="secondary" size="sm" onClick={onRetry} className="mt-4">
          {retryLabel}
        </Button>
      )}
    </div>
  )
}
