import {
  Activity,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  History,
  Link2,
  MailWarning,
  MessageSquareWarning,
  RefreshCw,
  Search,
} from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import Badge from '../../components/common/Badge'
import Button from '../../components/common/Button'
import EmptyState from '../../components/common/EmptyState'
import ErrorState from '../../components/common/ErrorState'
import { historyService } from '../../services/historyService'
import { RISK_LEVEL_BADGE_VARIANT, ROUTES } from '../../utils/constants'
import { formatAnalysisDate } from '../../utils/dashboardStats'
import {
  DETECTION_TYPE_FILTERS,
  HISTORY_PAGE_SIZE,
  filterHistoryItems,
  formatConfidencePercent,
} from '../../utils/historyHelpers'

const TYPE_ICONS = {
  email: MailWarning,
  message: MessageSquareWarning,
  url: Link2,
}

const PREDICTION_BADGE_VARIANT = {
  legitimate: 'low',
  phishing: 'high',
  scam: 'high',
}

const RISK_BAR_CLASS = {
  Low: 'bg-emerald-400',
  Medium: 'bg-amber-400',
  High: 'bg-rose-400',
}

function HistoryTableSkeleton() {
  return (
    <div className="animate-pulse space-y-2 p-5" aria-busy="true" aria-label="Loading history">
      {[1, 2, 3, 4, 5, 6].map((row) => (
        <div key={row} className="h-10 rounded bg-navy-800/70" />
      ))}
    </div>
  )
}

export default function HistoryPage() {
  const [page, setPage] = useState(1)
  const [detectionType, setDetectionType] = useState('')
  const [searchQuery, setSearchQuery] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)
  const [state, setState] = useState({
    status: 'loading',
    data: { items: [], page: 1, limit: HISTORY_PAGE_SIZE, total: 0, total_pages: 0 },
    error: null,
  })

  useEffect(() => {
    const controller = new AbortController()
    let cancelled = false

    historyService
      .listHistory({
        page,
        limit: HISTORY_PAGE_SIZE,
        detectionType: detectionType || null,
        signal: controller.signal,
      })
      .then((response) => {
        if (cancelled) return
        setState({ status: 'success', data: response, error: null })
      })
      .catch((err) => {
        if (cancelled) return
        setState({
          status: 'error',
          data: { items: [], page, limit: HISTORY_PAGE_SIZE, total: 0, total_pages: 0 },
          error: err?.message || 'Unable to retrieve your analysis history.',
        })
      })

    return () => {
      cancelled = true
      controller.abort()
    }
  }, [page, detectionType, refreshKey])

  const handleFilterChange = (nextType) => {
    if (nextType === detectionType) return
    setDetectionType(nextType)
    setPage(1)
    setSearchQuery('')
    setState((prev) => ({ ...prev, status: 'loading', error: null }))
  }

  const handlePageChange = (nextPage) => {
    if (nextPage < 1 || nextPage > state.data.total_pages || nextPage === page) return
    setPage(nextPage)
    setSearchQuery('')
    setState((prev) => ({ ...prev, status: 'loading', error: null }))
  }

  const handleRefresh = () => {
    setState((prev) => ({ ...prev, status: 'loading', error: null }))
    setRefreshKey((prev) => prev + 1)
  }

  const visibleItems = useMemo(
    () => filterHistoryItems(state.data.items, searchQuery),
    [state.data.items, searchQuery],
  )

  const totalPages = state.data.total_pages || 0
  const totalRecords = state.data.total || 0

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-ss-border pb-4">
        <div>
          <p className="ss-label-mono text-ss-blue-light">Investigation Records</p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-ss-text">History Ledger</h1>
          <p className="mt-1 text-xs text-ss-muted">
            Account-scoped email, message, and URL detection records.
          </p>
        </div>
        <div className="flex items-center gap-3">
          {state.status === 'success' && (
            <span className="font-mono text-xs text-ss-muted tabular-nums">
              {totalRecords} record(s)
              {detectionType ? ` · ${detectionType}` : ''}
            </span>
          )}
          <Button variant="secondary" size="sm" onClick={handleRefresh}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Refresh</span>
          </Button>
        </div>
      </header>

      {/* Unified Command Ledger Panel */}
      <section className="ss-card overflow-hidden">
        {/* Toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-ss-blue-border/45 bg-ss-chrome/70 px-4 py-3">
          <div
            className="flex flex-wrap items-center gap-1.5"
            role="group"
            aria-label="Detection type filters"
          >
            {DETECTION_TYPE_FILTERS.map((filter) => {
              const active = detectionType === filter.value
              return (
                <button
                  key={filter.value || 'all'}
                  type="button"
                  onClick={() => handleFilterChange(filter.value)}
                  aria-pressed={active}
                  className={`rounded border px-3 py-1 font-mono text-[11px] font-medium transition-colors ${
                    active ? 'ss-filter-active' : 'ss-filter-idle'
                  }`}
                >
                  {filter.label}
                </button>
              )
            })}
          </div>

          <div className="relative w-full sm:w-64">
            <Search
              className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500"
              aria-hidden="true"
            />
            <input
              type="search"
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              placeholder="Filter current page..."
              aria-label="Filter loaded history page"
              className="ss-input py-1.5 pl-8 text-xs"
            />
          </div>
        </div>

        {/* Body */}
        {state.status === 'loading' && <HistoryTableSkeleton />}

        {state.status === 'error' && (
          <div className="p-5">
            <ErrorState
              title="Could not load history ledger"
              message={state.error}
              onRetry={handleRefresh}
              retryLabel="Retry"
            />
          </div>
        )}

        {state.status === 'success' && visibleItems.length === 0 && (
          <div className="p-5">
            <EmptyState
              icon={History}
              title={
                searchQuery.trim()
                  ? 'No matches on this page'
                  : detectionType
                    ? `No ${detectionType} analyses yet`
                    : 'No analysis history yet'
              }
              description={
                searchQuery.trim()
                  ? 'Clear the filter box or navigate to another page to search more records.'
                  : detectionType
                    ? 'Try switching to All Types or run a new detection on this channel.'
                    : 'Submit an email, message, or URL scan to build your investigation ledger.'
              }
              action={
                !searchQuery.trim() && !detectionType ? (
                  <Link to={ROUTES.DETECT_EMAIL} className="ss-btn-primary text-xs">
                    Launch Email Analysis
                  </Link>
                ) : (
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      setSearchQuery('')
                      handleFilterChange('')
                    }}
                  >
                    Clear Filters
                  </Button>
                )
              }
            />
          </div>
        )}

        {state.status === 'success' && visibleItems.length > 0 && (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[780px] text-left text-xs">
                <thead>
                  <tr className="border-b border-ss-border bg-ss-chrome/40 font-mono text-[10px] uppercase tracking-wider text-slate-500">
                    <th className="px-4 py-2.5 font-semibold">Timestamp</th>
                    <th className="px-4 py-2.5 font-semibold">Channel</th>
                    <th className="px-4 py-2.5 font-semibold">Verdict</th>
                    <th className="px-4 py-2.5 font-semibold">Confidence</th>
                    <th className="px-4 py-2.5 font-semibold">Risk Meter</th>
                    <th className="px-4 py-2.5 font-semibold">Severity</th>
                    <th className="px-4 py-2.5 text-right font-semibold">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ss-border/70">
                  {visibleItems.map((item) => {
                    const Icon = TYPE_ICONS[item.detection_type] || Activity
                    const predVariant = PREDICTION_BADGE_VARIANT[item.prediction] || 'neutral'
                    const riskVariant = RISK_LEVEL_BADGE_VARIANT[item.risk_level] || 'neutral'
                    const barClass = RISK_BAR_CLASS[item.risk_level] || 'bg-cyan-400'
                    return (
                      <tr
                        key={item.id}
                        className="ss-row-hover"
                      >
                        <td className="whitespace-nowrap px-4 py-3 font-mono text-[11px] text-ss-muted">
                          {formatAnalysisDate(item.created_at)}
                        </td>
                        <td className="px-4 py-3">
                          <span className="flex items-center gap-2 font-medium capitalize text-slate-200">
                            <Icon className="h-3.5 w-3.5 text-ss-blue-light" aria-hidden="true" />
                            <span>{item.detection_type}</span>
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <Badge variant={predVariant} className="capitalize">
                            {item.prediction}
                          </Badge>
                        </td>
                        <td className="px-4 py-3 font-mono tabular-nums text-slate-200">
                          {formatConfidencePercent(item)}
                        </td>
                        <td className="px-4 py-3">
                          <div className="flex items-center gap-2.5">
                            <div className="h-1.5 w-16 overflow-hidden rounded-full bg-navy-800">
                              <div
                                className={`h-full rounded-full ${barClass}`}
                                style={{ width: `${Math.min(100, Math.max(0, item.risk_score))}%` }}
                              />
                            </div>
                            <span className="font-mono font-semibold tabular-nums text-ss-text">
                              {item.risk_score}/100
                            </span>
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          <Badge variant={riskVariant}>{item.risk_level}</Badge>
                        </td>
                        <td className="px-4 py-3 text-right">
                          <Link
                            to={`/results/${encodeURIComponent(item.id)}`}
                            className="ss-link-blue inline-flex items-center gap-1 text-[11px]"
                          >
                            <span>View Details</span>
                            <ArrowRight className="h-3 w-3" aria-hidden="true" />
                          </Link>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>

            {totalPages > 1 && (
              <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-ss-border bg-ss-chrome/50 px-4 py-3 text-xs text-ss-muted">
                <span className="font-mono text-[11px]">
                  Page <span className="font-semibold text-ss-text">{page}</span> /{' '}
                  <span className="font-semibold text-ss-text">{totalPages}</span> ({totalRecords}{' '}
                  total)
                  {searchQuery.trim()
                    ? ` · ${visibleItems.length} match(es) on this page`
                    : ''}
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => handlePageChange(page - 1)}
                    disabled={page <= 1}
                  >
                    <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Previous</span>
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => handlePageChange(page + 1)}
                    disabled={page >= totalPages}
                  >
                    <span>Next</span>
                    <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Button>
                </div>
              </footer>
            )}
          </>
        )}
      </section>
    </div>
  )
}
