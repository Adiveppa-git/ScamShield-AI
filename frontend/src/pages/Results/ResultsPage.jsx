import { ArrowLeft, History } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import ErrorState from '../../components/common/ErrorState'
import LoadingState from '../../components/common/LoadingState'
import DetectionResultCard from '../../components/detection/DetectionResultCard'
import { historyService } from '../../services/historyService'
import { ROUTES } from '../../utils/constants'
import { isValidObjectId, normalizeResultRecord } from '../../utils/historyHelpers'

function ResultView({ analysisId, handedOffResult }) {
  const [retryCount, setRetryCount] = useState(0)
  const shouldUseHandedOff = Boolean(
    handedOffResult &&
      isValidObjectId(analysisId) &&
      handedOffResult.analysis_id === analysisId,
  )

  const [state, setState] = useState(() => {
    if (shouldUseHandedOff) {
      return { status: 'success', result: normalizeResultRecord(handedOffResult), error: null }
    }
    if (!isValidObjectId(analysisId)) {
      return {
        status: 'error',
        result: null,
        error: {
          title: 'Invalid analysis ID',
          message: 'The requested analysis ID is not a valid record identifier.',
          retryable: false,
        },
      }
    }
    return { status: 'loading', result: null, error: null }
  })

  useEffect(() => {
    if (shouldUseHandedOff || !isValidObjectId(analysisId)) {
      return undefined
    }

    const controller = new AbortController()
    let cancelled = false

    historyService
      .getHistoryById(analysisId, { signal: controller.signal })
      .then((record) => {
        if (cancelled) return
        setState({
          status: 'success',
          result: normalizeResultRecord(record),
          error: null,
        })
      })
      .catch((err) => {
        if (cancelled) return
        if (err?.status === 400) {
          setState({
            status: 'error',
            result: null,
            error: {
              title: 'Invalid analysis ID',
              message: err.message || 'The requested analysis ID is invalid.',
              retryable: false,
            },
          })
        } else if (err?.status === 404) {
          setState({
            status: 'error',
            result: null,
            error: {
              title: 'Analysis record not found',
              message: 'This analysis record does not exist or belongs to another account.',
              retryable: false,
            },
          })
        } else if (err?.status === 401) {
          setState({
            status: 'error',
            result: null,
            error: {
              title: 'Authentication required',
              message: 'Your session has expired. Please sign in again to view this record.',
              retryable: false,
            },
          })
        } else {
          setState({
            status: 'error',
            result: null,
            error: {
              title: 'Unable to load result',
              message: err?.message || 'Could not retrieve the saved analysis record.',
              retryable: true,
            },
          })
        }
      })

    return () => {
      cancelled = true
      controller.abort()
    }
  }, [analysisId, shouldUseHandedOff, retryCount])

  const handleRetry = () => {
    setState({ status: 'loading', result: null, error: null })
    setRetryCount((prev) => prev + 1)
  }

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-ss-border pb-4">
        <div>
          <p className="ss-label-mono text-ss-blue-light">Investigation Report</p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-ss-text">Analysis Result</h1>
          <p className="mt-1 text-xs text-ss-muted">
            {shouldUseHandedOff
              ? 'Live detection report persisted to your account ledger.'
              : 'Persisted investigation report retrieved from your account ledger.'}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link to={ROUTES.DASHBOARD} className="ss-btn-secondary px-3 py-1.5 text-xs">
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Dashboard</span>
          </Link>
          <Link to={ROUTES.HISTORY} className="ss-btn-ghost border border-ss-border px-3 py-1.5 text-xs">
            <History className="h-3.5 w-3.5" aria-hidden="true" />
            <span>History Ledger</span>
          </Link>
        </div>
      </header>

      {state.status === 'loading' && (
        <LoadingState message="Retrieving investigation report..." />
      )}

      {state.status === 'error' && state.error && (
        <ErrorState
          title={state.error.title}
          message={state.error.message}
          onRetry={state.error.retryable ? handleRetry : undefined}
          retryLabel="Retry"
        />
      )}

      {state.status === 'success' && state.result && (
        <DetectionResultCard result={state.result} />
      )}
    </div>
  )
}

export default function ResultsPage() {
  const { analysisId } = useParams()
  const location = useLocation()
  const handedOffResult = location.state?.detectionResult || null

  return (
    <ResultView
      key={analysisId}
      analysisId={analysisId}
      handedOffResult={handedOffResult}
    />
  )
}
