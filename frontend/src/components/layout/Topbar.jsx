import { Loader2, LogOut, Menu, UserCircle2, Wifi, WifiOff } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { healthService } from '../../services/historyService'
import { getRouteTitle, ROUTES } from '../../utils/constants'
import Badge from '../common/Badge'

const HEALTH_CHECK_INTERVAL_MS = 60000

const API_STATUS_META = {
  checking: {
    label: 'Checking Connection',
    variant: 'info',
    Icon: Loader2,
    spin: true,
  },
  connected: {
    label: 'API Connected',
    variant: 'teal',
    Icon: Wifi,
    spin: false,
  },
  disconnected: {
    label: 'API Disconnected',
    variant: 'high',
    Icon: WifiOff,
    spin: false,
  },
}

export default function Topbar({ onOpenMenu }) {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const { isAuthenticated, user, logout } = useAuth()
  const [apiStatus, setApiStatus] = useState('checking')
  const title = getRouteTitle(pathname)

  useEffect(() => {
    let cancelled = false

    const checkHealth = async () => {
      try {
        const data = await healthService.checkApiHealth()
        if (!cancelled) {
          setApiStatus(data?.status === 'healthy' ? 'connected' : 'disconnected')
        }
      } catch {
        if (!cancelled) {
          setApiStatus('disconnected')
        }
      }
    }

    checkHealth()
    const intervalId = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        checkHealth()
      }
    }, HEALTH_CHECK_INTERVAL_MS)

    return () => {
      cancelled = true
      window.clearInterval(intervalId)
    }
  }, [])

  const statusMeta = API_STATUS_META[apiStatus] || API_STATUS_META.checking
  const StatusIcon = statusMeta.Icon

  const handleLogout = () => {
    logout()
    navigate(ROUTES.LOGIN, { replace: true })
  }

  return (
    <header className="sticky top-0 z-20 flex h-[52px] items-center justify-between gap-3 border-b border-ss-border bg-ss-chrome/95 px-4 backdrop-blur-sm sm:px-6">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMenu}
          className="rounded-md border border-ss-border bg-ss-surface p-1.5 text-ss-text hover:bg-ss-hover lg:hidden"
          aria-label="Open navigation menu"
        >
          <Menu className="h-4 w-4" />
        </button>
        <div className="flex min-w-0 items-center gap-2">
          <span className="hidden font-mono text-[11px] uppercase tracking-wider text-ss-blue-light/85 sm:inline">
            SOC
          </span>
          <span className="hidden text-slate-600 sm:inline">/</span>
          <p className="truncate text-sm font-semibold tracking-tight text-ss-text">{title}</p>
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2">
        <Badge
          variant={statusMeta.variant}
          className={`hidden sm:inline-flex ${
            apiStatus === 'connected' ? 'border-ss-blue-border/80' : ''
          }`.trim()}
          aria-live="polite"
        >
          <StatusIcon
            className={`h-3 w-3 ${
              apiStatus === 'connected' ? 'text-ss-blue-light' : ''
            } ${statusMeta.spin ? 'animate-spin' : ''}`.trim()}
            aria-hidden="true"
          />
          <span>{statusMeta.label}</span>
        </Badge>
        <Link
          to={isAuthenticated ? ROUTES.PROFILE : ROUTES.LOGIN}
          className="inline-flex items-center gap-2 rounded-md border border-ss-border bg-ss-surface px-2.5 py-1.5 text-xs font-medium text-ss-text transition-colors duration-150 hover:border-ss-blue-border hover:bg-ss-blue-soft"
        >
          <UserCircle2 className="h-3.5 w-3.5 shrink-0 text-ss-accent" aria-hidden="true" />
          <span className="max-w-[120px] truncate sm:max-w-[180px]">
            {isAuthenticated && user?.name ? user.name : 'Sign In'}
          </span>
        </Link>
        {isAuthenticated && (
          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 rounded-md border border-ss-border bg-ss-surface px-2.5 py-1.5 text-xs font-medium text-ss-muted transition-colors hover:border-rose-400/40 hover:bg-rose-400/12 hover:text-rose-300"
            aria-label="Sign out"
          >
            <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="hidden sm:inline">Sign Out</span>
          </button>
        )}
      </div>
    </header>
  )
}
