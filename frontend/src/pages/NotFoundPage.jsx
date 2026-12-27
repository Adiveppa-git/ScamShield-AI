import { Compass } from 'lucide-react'
import { Link } from 'react-router-dom'
import EmptyState from '../components/common/EmptyState'
import { ROUTES } from '../utils/constants'

export default function NotFoundPage() {
  return (
    <div className="ss-soc-grid ss-ambient-canvas flex min-h-screen items-center justify-center bg-ss-bg p-6">
      <EmptyState
        icon={Compass}
        title="404 — Route not found"
        description="The requested console view does not exist in ScamShield AI."
        action={
          <Link to={ROUTES.DASHBOARD} className="ss-btn-primary">
            Return to Console
          </Link>
        }
        className="w-full max-w-md bg-ss-surface"
      />
    </div>
  )
}
