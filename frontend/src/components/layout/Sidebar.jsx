import {
  History,
  LayoutDashboard,
  Link2,
  LogIn,
  MailWarning,
  MessageSquareWarning,
  PanelLeftClose,
  PanelLeftOpen,
  ShieldCheck,
  User,
  UserPlus,
  X,
} from 'lucide-react'
import { NavLink } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { ROUTES } from '../../utils/constants'

const OVERVIEW_NAV = [{ to: ROUTES.DASHBOARD, label: 'Dashboard', icon: LayoutDashboard }]

const INVESTIGATE_NAV = [
  { to: ROUTES.DETECT_EMAIL, label: 'Email Analysis', icon: MailWarning },
  { to: ROUTES.DETECT_MESSAGE, label: 'Message Analysis', icon: MessageSquareWarning },
  { to: ROUTES.DETECT_URL, label: 'URL Analysis', icon: Link2 },
]

const RECORDS_NAV = [
  { to: ROUTES.HISTORY, label: 'History Ledger', icon: History },
  { to: ROUTES.PROFILE, label: 'Account Profile', icon: User },
]

const AUTH_NAV = [
  { to: ROUTES.LOGIN, label: 'Sign In', icon: LogIn },
  { to: ROUTES.REGISTER, label: 'Register', icon: UserPlus },
]

function RailGroup({ title, items, collapsed, secondary = false, onNavigate }) {
  return (
    <div className="space-y-1">
      {!collapsed && (
        <p className="px-3 pb-1 font-mono text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500">
          {title}
        </p>
      )}
      <nav aria-label={title} className="space-y-0.5">
        {items.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            onClick={onNavigate}
            title={collapsed ? label : undefined}
            className={({ isActive }) =>
              `group flex items-center gap-3 rounded-r-md py-2 text-[13px] font-medium transition-colors duration-150 ${
                collapsed ? 'justify-center px-0' : 'px-3'
              } ${
                isActive
                  ? secondary
                    ? 'ss-nav-secondary-active'
                    : 'ss-nav-active'
                  : 'ss-nav-idle'
              }`
            }
          >
            <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            {!collapsed && <span className="truncate">{label}</span>}
          </NavLink>
        ))}
      </nav>
    </div>
  )
}

export default function Sidebar({ open, collapsed, onToggleCollapse, onClose }) {
  const { isAuthenticated, user } = useAuth()

  return (
    <>
      {open && (
        <div
          className="fixed inset-0 z-30 bg-black/70 backdrop-blur-xs lg:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex flex-col border-r border-ss-border bg-ss-chrome transition-all duration-200 lg:sticky lg:top-0 lg:h-screen lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        } ${collapsed ? 'w-16' : 'w-56'}`}
      >
        {/* Brand header with inline desktop collapse/expand toggle */}
        <div
          className={`flex shrink-0 items-center border-b border-ss-border ${
            collapsed
              ? 'flex-col justify-center gap-2 px-2 py-2.5'
              : 'h-[52px] justify-between gap-2 px-3'
          }`}
        >
          <div className="flex min-w-0 items-center gap-2.5 overflow-hidden">
            <div className="ss-brand-badge flex h-8 w-8 shrink-0 items-center justify-center rounded-md">
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <p className="truncate text-sm font-bold leading-none tracking-tight text-ss-text">
                  ScamShield
                </p>
                <p className="mt-0.5 truncate font-mono text-[10px] uppercase tracking-wider text-ss-accent">
                  SOC Console
                </p>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-expanded={!collapsed}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="hidden h-7 w-7 shrink-0 items-center justify-center rounded-md border border-ss-border bg-ss-surface text-ss-muted transition-colors duration-150 hover:border-ss-blue-border hover:bg-ss-blue-soft hover:text-ss-blue-light focus:outline-none focus:ring-2 focus:ring-ss-blue/35 lg:inline-flex"
          >
            {collapsed ? (
              <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
            ) : (
              <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
            )}
          </button>

          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1 text-ss-muted transition-colors duration-150 hover:bg-ss-blue-soft hover:text-ss-blue-light focus:outline-none focus:ring-2 focus:ring-ss-blue/35 lg:hidden"
            aria-label="Close navigation menu"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Navigation sections */}
        <div className="flex-1 space-y-5 overflow-y-auto py-4 pr-2">
          <RailGroup title="Overview" items={OVERVIEW_NAV} collapsed={collapsed} onNavigate={onClose} />
          <RailGroup
            title="Workspaces"
            items={INVESTIGATE_NAV}
            collapsed={collapsed}
            onNavigate={onClose}
          />
          <RailGroup
            title="Records"
            items={RECORDS_NAV}
            collapsed={collapsed}
            secondary
            onNavigate={onClose}
          />
          {!isAuthenticated && (
            <RailGroup
              title="Access"
              items={AUTH_NAV}
              collapsed={collapsed}
              secondary
              onNavigate={onClose}
            />
          )}
        </div>

        {/* Compact session indicator */}
        {!collapsed && isAuthenticated && user?.email && (
          <div className="shrink-0 border-t border-ss-border p-2.5">
            <div className="rounded-md border border-ss-blue-border/70 bg-ss-surface px-2.5 py-2">
              <p className="font-mono text-[9px] uppercase tracking-widest text-ss-blue-light">
                Active Operator
              </p>
              <p className="mt-0.5 truncate text-[11px] text-slate-300" title={user.email}>
                {user.email}
              </p>
            </div>
          </div>
        )}
      </aside>
    </>
  )
}
