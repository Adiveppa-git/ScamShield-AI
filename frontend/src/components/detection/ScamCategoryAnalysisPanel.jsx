import { AlertTriangle, Info, Layers, ShieldCheck } from 'lucide-react'
import { normalizeCategoryAnalysis } from '../../utils/categoryAnalysisHelpers'
import Badge from '../common/Badge'

function ProbabilityDistribution({ rows }) {
  if (!Array.isArray(rows) || rows.length === 0) return null

  return (
    <div className="space-y-2 border-t border-ss-border pt-4">
      <p className="ss-label-mono">Category Probability Distribution</p>
      <ul className="space-y-2" aria-label="Category probability distribution">
        {rows.map((row) => (
          <li key={row.key} className="space-y-1">
            <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs">
              <span className="break-words text-slate-200">{row.label}</span>
              <span className="font-mono text-[11px] tabular-nums text-ss-muted">
                {row.pct.toFixed(1)}%
              </span>
            </div>
            <div
              className="h-1.5 w-full overflow-hidden rounded-full bg-navy-800"
              role="progressbar"
              aria-label={`${row.label} probability`}
              aria-valuenow={row.pct}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <div
                className="h-full rounded-full bg-ss-blue"
                style={{ width: `${row.pct}%` }}
              />
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}

export default function ScamCategoryAnalysisPanel({ categoryAnalysis }) {
  const vm = normalizeCategoryAnalysis(categoryAnalysis)
  if (!vm.renderable) return null

  return (
    <section
      className="ss-card overflow-hidden border-ss-blue-border/50"
      aria-labelledby="scam-category-analysis-heading"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-ss-border bg-ss-chrome/70 px-5 py-3.5">
        <div className="flex flex-wrap items-center gap-2.5">
          <Layers className="h-4 w-4 shrink-0 text-ss-blue-light" aria-hidden="true" />
          <h2
            id="scam-category-analysis-heading"
            className="ss-label-mono text-slate-100"
          >
            Scam Category Analysis
          </h2>
        </div>
        <Badge variant={vm.badgeVariant}>{vm.badgeLabel}</Badge>
      </div>

      <div className="space-y-4 p-5">
        {vm.state === 'MODEL_NOT_AVAILABLE' && (
          <div className="space-y-3">
            <div className="flex items-start gap-2.5 rounded-md border border-ss-blue-border/50 bg-ss-blue-soft/30 px-4 py-3 text-xs text-slate-200">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-ss-blue-light" aria-hidden="true" />
              <div className="space-y-1">
                <p className="font-semibold text-ss-text">
                  Category classification unavailable
                </p>
                <p className="leading-relaxed text-slate-300">{vm.reason}</p>
              </div>
            </div>
            <p className="text-xs leading-relaxed text-ss-muted">
              The existing binary Scam/Legitimate detection result above remains active and valid.
              No category, confidence score, or probability distribution is shown until a trained
              multi-class model is available.
            </p>
          </div>
        )}

        {vm.state === 'COMPLETED' && (
          <div className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <p className="ss-label-mono">Predicted Category</p>
                <div className="flex items-start gap-2">
                  <ShieldCheck
                    className="mt-0.5 h-5 w-5 shrink-0 text-emerald-400"
                    aria-hidden="true"
                  />
                  <div className="min-w-0">
                    <p className="break-words text-lg font-semibold leading-snug text-ss-text">
                      {vm.displayLabel}
                    </p>
                    <p className="font-mono text-[11px] text-ss-muted">{vm.predictedCategory}</p>
                  </div>
                </div>
              </div>

              {vm.confidencePct !== null && (
                <div className="space-y-1.5">
                  <p className="ss-label-mono">Category Confidence</p>
                  <p className="font-mono text-2xl font-bold tabular-nums text-ss-text">
                    {vm.confidencePct.toFixed(1)}%
                  </p>
                  <div
                    className="h-1.5 w-full max-w-[220px] overflow-hidden rounded-full bg-navy-800"
                    role="progressbar"
                    aria-label="Category confidence"
                    aria-valuenow={vm.confidencePct}
                    aria-valuemin={0}
                    aria-valuemax={100}
                  >
                    <div
                      className="h-full rounded-full bg-ss-blue"
                      style={{ width: `${vm.confidencePct}%` }}
                    />
                  </div>
                </div>
              )}
            </div>

            {(vm.taxonomyVersion || vm.modelVersion) && (
              <div className="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-ss-border pt-3 font-mono text-[11px] text-ss-muted">
                {vm.taxonomyVersion && (
                  <span>
                    <span className="text-ss-blue-light/85">Taxonomy:</span>{' '}
                    <span className="text-slate-200">{vm.taxonomyVersion}</span>
                  </span>
                )}
                {vm.modelVersion && (
                  <span>
                    <span className="text-ss-blue-light/85">Model:</span>{' '}
                    <span className="text-slate-200">{vm.modelVersion}</span>
                  </span>
                )}
              </div>
            )}

            <ProbabilityDistribution rows={vm.probabilityRows} />
          </div>
        )}

        {vm.state === 'REVIEW_REQUIRED' && (
          <div className="space-y-4">
            <div className="flex items-start gap-2.5 rounded-md border border-amber-400/35 bg-amber-400/8 px-4 py-3 text-xs text-amber-200">
              <AlertTriangle
                className="mt-0.5 h-4 w-4 shrink-0 text-amber-400"
                aria-hidden="true"
              />
              <div className="space-y-1">
                <p className="font-semibold text-amber-100">
                  Human review required — not a confirmed category
                </p>
                <p className="leading-relaxed text-amber-200/90">{vm.reason}</p>
              </div>
            </div>

            {(vm.displayLabel || vm.confidencePct !== null) && (
              <div className="grid gap-4 sm:grid-cols-2">
                {vm.displayLabel && (
                  <div className="space-y-1">
                    <p className="ss-label-mono">Tentative Category (Unconfirmed)</p>
                    <p className="break-words text-base font-semibold text-ss-text">
                      {vm.displayLabel}
                    </p>
                    {vm.predictedCategory && (
                      <p className="font-mono text-[11px] text-ss-muted">{vm.predictedCategory}</p>
                    )}
                  </div>
                )}

                {vm.confidencePct !== null && (
                  <div className="space-y-1.5">
                    <p className="ss-label-mono">Category Confidence</p>
                    <p className="font-mono text-xl font-bold tabular-nums text-amber-200">
                      {vm.confidencePct.toFixed(1)}%
                    </p>
                    <div
                      className="h-1.5 w-full max-w-[220px] overflow-hidden rounded-full bg-navy-800"
                      role="progressbar"
                      aria-label="Tentative category confidence"
                      aria-valuenow={vm.confidencePct}
                      aria-valuemin={0}
                      aria-valuemax={100}
                    >
                      <div
                        className="h-full rounded-full bg-amber-400"
                        style={{ width: `${vm.confidencePct}%` }}
                      />
                    </div>
                  </div>
                )}
              </div>
            )}

            {(vm.taxonomyVersion || vm.modelVersion) && (
              <div className="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-ss-border pt-3 font-mono text-[11px] text-ss-muted">
                {vm.taxonomyVersion && (
                  <span>
                    <span className="text-ss-blue-light/85">Taxonomy:</span>{' '}
                    <span className="text-slate-200">{vm.taxonomyVersion}</span>
                  </span>
                )}
                {vm.modelVersion && (
                  <span>
                    <span className="text-ss-blue-light/85">Model:</span>{' '}
                    <span className="text-slate-200">{vm.modelVersion}</span>
                  </span>
                )}
              </div>
            )}

            <ProbabilityDistribution rows={vm.probabilityRows} />
          </div>
        )}

        {vm.state === 'UNKNOWN' && (
          <div className="flex items-start gap-2.5 rounded-md border border-ss-border bg-ss-chrome/60 px-4 py-3 text-xs text-slate-300">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-ss-muted" aria-hidden="true" />
            <div className="space-y-1">
              <p className="font-semibold text-slate-100">Category classification unavailable</p>
              <p className="leading-relaxed">{vm.reason}</p>
            </div>
          </div>
        )}
      </div>
    </section>
  )
}
