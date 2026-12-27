import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { buildLoginRedirectState } from '../../utils/authSession'
import { ROUTES } from '../../utils/constants'
import LoadingState from './LoadingState'

function FullscreenAuthCheck({ message }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-navy-950 p-6">
      <LoadingState message={message} className="w-full max-w-sm" />
    </div>
  )
}

export function ProtectedRoute() {
  const { isAuthenticated, isInitializing, sessionReason } = useAuth()
  const location = useLocation()

  if (isInitializing) {
    return <FullscreenAuthCheck message="Verifying your session…" />
  }

  if (!isAuthenticated) {
    return (
      <Navigate
        to={ROUTES.LOGIN}
        replace
        state={buildLoginRedirectState(location.pathname, sessionReason)}
      />
    )
  }

  return <Outlet />
}

export function GuestOnlyRoute() {
  const { isAuthenticated, isInitializing } = useAuth()

  if (isInitializing) {
    return <FullscreenAuthCheck message="Checking authentication…" />
  }

  if (isAuthenticated) {
    return <Navigate to={ROUTES.DASHBOARD} replace />
  }

  return <Outlet />
}
