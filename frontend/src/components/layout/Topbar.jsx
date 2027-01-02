import {
  ClipboardCheck,
  History,
  LayoutDashboard,
  Link2,
  Loader2,
  LogIn,
  LogOut,
  MailWarning,
  Menu,
  MessageSquareWarning,
  ShieldCheck,
  User,
  UserCircle2,
  UserPlus,
  Wifi,
  WifiOff,
  X,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { healthService } from '../../services/historyService'
import { ROUTES } from '../../utils/constants'
import Badge from '../common/Badge'

const HEALTH_CHECK_INTERVAL_MS = 60000

const PRIMARY_NAV = [
  { to: ROUTES.DASHBOARD, label: 'Dashboard', icon: LayoutDashboard },
  { to: ROUTES.DETECT_EMAIL, label: 'Email Analysis', icon: MailWarning },
  { to: ROUTES.DETECT_MESSAGE, label: 'Message Analysis', icon: MessageSquareWarning },
  { to: ROUTES.DETECT_URL, label: 'URL Analysis', icon: Link2 },
  { to: ROUTES.HISTORY, label: 'History Ledger', icon: History },
  { to: ROUTES.ANNOTATIONS, label: 'Annotations', icon: ClipboardCheck },
  { to: ROUTES.PROFILE, label: 'Account Profile', icon: User },
]

const AUTH_NAV = [
  { to: ROUTES.LOGIN, label: 'Sign In', icon: LogIn },
  { to: ROUTES.REGISTER, label: 'Register', icon: UserPlus },
]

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

function HorizontalNavLink({ to, label, icon: Icon, compact = false }) {
  return (
    <NavLink
      to={to}
      className="group relative flex h-full shrink-0 items-center whitespace-nowrap px-0.5 outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ss-blue/50"
    >
      {({ isActive }) => (
        <>
          <span
            className={`inline-flex items-center rounded-md font-medium transition-colors duration-150 ${
              compact
                ? 'gap-1 px-2 py-1.5 text-xs'
                : 'gap-1.5 px-2 py-1.5 text-xs 2xl:px-2.5 2xl:text-[13px]'
            } ${isActive ? 'ss-topnav-active' : 'ss-topnav-idle'}`}
          >
            <Icon className="h-3.5 w-3.5 shrink-0 2xl:h-4 2xl:w-4" aria-hidden="true" />
            <span>{label}</span>
          </span>
          {isActive && (
            <span
              className="pointer-events-none absolute inset-x-1.5 bottom-0 h-[2px] rounded-t-full bg-ss-blue"
              aria-hidden="true"
            />
          )}
        </>
      )}
    </NavLink>
  )
}

export default function Topbar() {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const { isAuthenticated, user, logout } = useAuth()
  const [apiStatus, setApiStatus] = useState('checking')
  const [menuOpenedAtPath, setMenuOpenedAtPath] = useState(null)
  const mobileMenuOpen = menuOpenedAtPath === pathname

  const closeMobileMenu = () => setMenuOpenedAtPath(null)
  const toggleMobileMenu = () =>
    setMenuOpenedAtPath((prev) => (prev === pathname ? null : pathname))

  useEffect(() => {
    if (!mobileMenuOpen) return undefined
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        setMenuOpenedAtPath(null)
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [mobileMenuOpen])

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
    closeMobileMenu()
    logout()
    navigate(ROUTES.LOGIN, { replace: true })
  }

  return (
    <header className="sticky top-0 z-30 w-full border-b border-ss-border bg-ss-chrome/95 backdrop-blur-md">
      {/* Main topbar row */}
      <div className="flex h-14 w-full items-center justify-between gap-2 px-4 sm:px-6 xl:px-6">
        {/* Brand */}
        <Link
          to={ROUTES.DASHBOARD}
          className="flex shrink-0 items-center gap-2.5 rounded-md py-1 outline-none focus-visible:ring-2 focus-visible:ring-ss-blue/50"
          aria-label="ScamShield AI Security Platform home"
        >
          <div className="ss-brand-badge flex h-8 w-8 shrink-0 items-center justify-center rounded-md">
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
          </div>
          <div className="min-w-0 leading-none">
            <p className="truncate text-[17px] font-bold leading-none tracking-tight text-ss-text">
              ScamShield
            </p>
            <p className="mt-1 truncate font-mono text-[9.5px] font-medium uppercase tracking-[0.08em] text-ss-accent">
              AI Security Platform
            </p>
          </div>
        </Link>

        {/* Desktop horizontal navigation (xl and above) */}
        <nav
          aria-label="Primary navigation"
          className="hidden h-full min-w-0 items-center gap-0.5 xl:flex 2xl:gap-1"
        >
          {PRIMARY_NAV.map((item) => (
            <HorizontalNavLink key={item.to} {...item} />
          ))}
        </nav>

        {/* Right utility controls */}
        <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
          {/* Full API status badge on tablet/laptop (2-row nav) and 2xl+ desktop */}
          <Badge
            variant={statusMeta.variant}
            className={`hidden md:inline-flex xl:hidden 2xl:inline-flex ${
              apiStatus === 'connected' ? 'border-ss-blue-border/80' : ''
            }`.trim()}
            aria-live="polite"
            title={statusMeta.label}
          >
            <StatusIcon
              className={`h-3 w-3 shrink-0 ${
                apiStatus === 'connected' ? 'text-ss-blue-light' : ''
              } ${statusMeta.spin ? 'animate-spin' : ''}`.trim()}
              aria-hidden="true"
            />
            <span className="whitespace-nowrap">{statusMeta.label}</span>
          </Badge>

          {/* Compact API status icon indicator at xl desktop (1280px–1535px) */}
          <span
            className={`hidden h-8 w-8 items-center justify-center rounded-md border bg-ss-surface xl:inline-flex 2xl:hidden ${
              apiStatus === 'connected'
                ? 'border-ss-blue-border/80 text-ss-blue-light'
                : apiStatus === 'disconnected'
                  ? 'border-rose-500/40 text-rose-400'
                  : 'border-ss-border text-ss-blue-light'
            }`}
            title={statusMeta.label}
            aria-label={statusMeta.label}
            aria-live="polite"
          >
            <StatusIcon
              className={`h-3.5 w-3.5 ${statusMeta.spin ? 'animate-spin' : ''}`.trim()}
              aria-hidden="true"
            />
          </span>

          {/* Profile / Sign In link */}
          <Link
            to={isAuthenticated ? ROUTES.PROFILE : ROUTES.LOGIN}
            title={isAuthenticated && user?.name ? user.name : 'Sign In'}
            className="hidden items-center gap-1.5 rounded-md border border-ss-border bg-ss-surface px-2 py-1.5 text-xs font-medium text-ss-text transition-colors duration-150 hover:border-ss-blue-border hover:bg-ss-blue-soft sm:inline-flex"
          >
            <UserCircle2 className="h-3.5 w-3.5 shrink-0 text-ss-accent" aria-hidden="true" />
            <span className="hidden max-w-[100px] truncate md:inline xl:hidden 2xl:inline 2xl:max-w-[160px]">
              {isAuthenticated && user?.name ? user.name : 'Sign In'}
            </span>
          </Link>

          {/* Sign Out button */}
          {isAuthenticated && (
            <button
              type="button"
              onClick={handleLogout}
              title="Sign out"
              className="hidden items-center gap-1.5 rounded-md border border-ss-border bg-ss-surface px-2 py-1.5 text-xs font-medium text-ss-muted transition-colors hover:border-rose-400/40 hover:bg-rose-400/12 hover:text-rose-300 sm:inline-flex"
              aria-label="Sign out"
            >
              <LogOut className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="hidden whitespace-nowrap md:inline xl:hidden 2xl:inline">
                Sign Out
              </span>
            </button>
          )}

          {/* Mobile menu toggle button */}
          <button
            type="button"
            onClick={toggleMobileMenu}
            className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-ss-border bg-ss-surface text-ss-text transition-colors duration-150 hover:border-ss-blue-border hover:bg-ss-blue-soft hover:text-ss-blue-light focus:outline-none focus:ring-2 focus:ring-ss-blue/35 md:hidden"
            aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={mobileMenuOpen}
            aria-controls="ss-mobile-nav"
          >
            {mobileMenuOpen ? (
              <X className="h-4 w-4" aria-hidden="true" />
            ) : (
              <Menu className="h-4 w-4" aria-hidden="true" />
            )}
          </button>
        </div>
      </div>

      {/* Tablet & narrow-desktop compact horizontal navigation row (md to xl) */}
      <nav
        aria-label="Compact primary navigation"
        className="hidden h-10 w-full items-center justify-center gap-1 overflow-x-auto border-t border-ss-border/80 bg-ss-chrome/90 px-4 md:flex xl:hidden"
      >
        {PRIMARY_NAV.map((item) => (
          <HorizontalNavLink key={item.to} {...item} compact />
        ))}
      </nav>

      {/* Mobile collapsible navigation menu */}
      {mobileMenuOpen && (
        <div
          id="ss-mobile-nav"
          className="border-t border-ss-border bg-ss-chrome px-3 pb-3 pt-2 shadow-xl shadow-black/40 md:hidden"
        >
          <nav aria-label="Mobile navigation" className="space-y-1">
            {PRIMARY_NAV.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                onClick={closeMobileMenu}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-r-md px-3 py-2 text-sm font-medium transition-colors duration-150 ${
                    isActive ? 'ss-mobile-nav-active' : 'ss-mobile-nav-idle'
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span className="truncate">{label}</span>
              </NavLink>
            ))}

            {!isAuthenticated &&
              AUTH_NAV.map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  onClick={closeMobileMenu}
                  className={({ isActive }) =>
                    `flex items-center gap-3 rounded-r-md px-3 py-2 text-sm font-medium transition-colors duration-150 ${
                      isActive ? 'ss-mobile-nav-active' : 'ss-mobile-nav-idle'
                    }`
                  }
                >
                  <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span className="truncate">{label}</span>
                </NavLink>
              ))}
          </nav>

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-ss-border pt-2.5">
            <Badge
              variant={statusMeta.variant}
              className={apiStatus === 'connected' ? 'border-ss-blue-border/80' : ''}
              aria-live="polite"
            >
              <StatusIcon
                className={`h-3 w-3 shrink-0 ${
                  apiStatus === 'connected' ? 'text-ss-blue-light' : ''
                } ${statusMeta.spin ? 'animate-spin' : ''}`.trim()}
                aria-hidden="true"
              />
              <span>{statusMeta.label}</span>
            </Badge>

            {isAuthenticated ? (
              <div className="flex items-center gap-2">
                {user?.name && (
                  <span className="max-w-[140px] truncate text-xs text-ss-muted" title={user.email || user.name}>
                    {user.name}
                  </span>
                )}
                <button
                  type="button"
                  onClick={handleLogout}
                  className="inline-flex items-center gap-1.5 rounded-md border border-ss-border bg-ss-surface px-2.5 py-1.5 text-xs font-medium text-ss-muted transition-colors hover:border-rose-400/40 hover:bg-rose-400/12 hover:text-rose-300"
                >
                  <LogOut className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>Sign Out</span>
                </button>
              </div>
            ) : (
              <Link
                to={ROUTES.LOGIN}
                onClick={closeMobileMenu}
                className="inline-flex items-center gap-1.5 rounded-md border border-ss-blue-border/70 bg-ss-blue-soft px-2.5 py-1.5 text-xs font-medium text-ss-blue-light"
              >
                <LogIn className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>Sign In</span>
              </Link>
            )}
          </div>
        </div>
      )}
    </header>
  )
}
