import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  FileSearch,
  Info,
  MailCheck,
  Route,
  ShieldAlert,
} from 'lucide-react'
import { useState } from 'react'
import {
  extractSafeDomains,
  formatAuthStatus,
  getAssessmentMeta,
  getSeverityVariant,
  getTrustMeta,
  isHeaderAnalysisAvailable,
} from '../../utils/headerAnalysisHelpers'
import Badge from '../common/Badge'

function AuthMetricCard({ title, analysis, extraRows = [] }) {
  const status = formatAuthStatus(analysis?.status)
  const trustMeta = getTrustMeta(analysis?.evidence_trust)
  const isUnverifiedPass = status === 'pass' && analysis?.evidence_trust !== 'trusted'

  return (
    <div className="rounded-md border border-ss-border bg-ss-chrome/50 p-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-mono text-xs font-semibold uppercase tracking-wide text-slate-200">
          {title}
        </span>
        <Badge variant={trustMeta.variant}>{trustMeta.label}</Badge>
      </div>
      <div className="mt-2.5 flex items-baseline gap-2">
        <span className="font-mono text-lg font-bold uppercase text-ss-text">{status}</span>
        {analysis?.conflicting_results && (
          <Badge variant="high">Conflict</Badge>
        )}
      </div>
      {isUnverifiedPass && (
        <p className="mt-1 text-[11px] text-amber-300">
          Reported claim only — not verified by a trusted receiver policy or DNS.
        </p>
      )}
      {extraRows.length > 0 && (
        <dl className="mt-2.5 space-y-1 border-t border-ss-border/70 pt-2 text-[11px]">
          {extraRows.map(([k, v]) => (
            <div key={k} className="flex items-center justify-between gap-2">
              <dt className="text-ss-muted">{k}</dt>
              <dd className="break-all font-mono text-slate-200">{v}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  )
}

export default function EmailHeaderAnalysisPanel({ headerAnalysis }) {
  const [isOpen, setIsOpen] = useState(true)

  if (!headerAnalysis) return null

  if (!isHeaderAnalysisAvailable(headerAnalysis)) {
    return (
      <section className="ss-card border-amber-500/35 bg-amber-500/5 p-4">
        <div className="flex items-start gap-2.5 text-xs text-amber-200">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" aria-hidden="true" />
          <div>
            <p className="font-semibold text-amber-100">Header analysis unavailable</p>
            <p className="mt-0.5 leading-relaxed text-amber-200/90">
              {headerAnalysis.error ||
                'Email header analysis could not be completed for the supplied headers. Content-based Email V1 results above remain valid.'}
            </p>
          </div>
        </div>
      </section>
    )
  }

  const summary = headerAnalysis.header_security_summary || {}
  const assessmentMeta = getAssessmentMeta(summary.assessment)
  const indicators = Array.isArray(headerAnalysis.header_indicators)
    ? headerAnalysis.header_indicators
    : []
  const mismatch = headerAnalysis.sender_mismatch_analysis || {}
  const frMismatch = mismatch.from_reply_to || {}
  const rpMismatch = mismatch.from_return_path || {}
  const spf = headerAnalysis.spf_analysis || {}
  const dkim = headerAnalysis.dkim_analysis || {}
  const dmarc = headerAnalysis.dmarc_analysis || {}
  const receivedEntries = Array.isArray(headerAnalysis.received_entries)
    ? headerAnalysis.received_entries
    : []

  const fromDomains = extractSafeDomains(headerAnalysis.from_addresses)
  const replyDomains = extractSafeDomains(headerAnalysis.reply_to_addresses)
  const returnDomains = extractSafeDomains(headerAnalysis.return_path_addresses)
  const limitations = Array.isArray(summary.limitations) ? summary.limitations : []

  return (
    <section className="ss-card overflow-hidden">
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        aria-expanded={isOpen}
        aria-controls="header-analysis-details"
        className="flex w-full flex-wrap items-center justify-between gap-3 border-b border-ss-border bg-ss-chrome/70 px-5 py-3.5 text-left transition-colors hover:bg-navy-800/40 focus:outline-none focus:ring-2 focus:ring-inset focus:ring-ss-blue/40"
      >
        <div className="flex flex-wrap items-center gap-2.5">
          <FileSearch className="h-4 w-4 shrink-0 text-ss-blue-light" aria-hidden="true" />
          <span className="ss-label-mono text-slate-100">
            Advanced Email Header Analysis (Offline)
          </span>
          <Badge variant={assessmentMeta.variant}>{assessmentMeta.label}</Badge>
          <Badge variant="neutral">{summary.indicator_count ?? indicators.length} indicators</Badge>
        </div>
        {isOpen ? (
          <ChevronUp className="h-4 w-4 shrink-0 text-ss-muted" aria-hidden="true" />
        ) : (
          <ChevronDown className="h-4 w-4 shrink-0 text-ss-muted" aria-hidden="true" />
        )}
      </button>

      {isOpen && (
        <div id="header-analysis-details" className="space-y-5 p-5">
          {/* E. Header Security Summary */}
          <div className="grid gap-3 sm:grid-cols-5">
            <div className="rounded-md border border-ss-border bg-ss-chrome/40 px-3 py-2.5 text-center">
              <p className="font-mono text-lg font-bold tabular-nums text-ss-text">
                {summary.indicator_count ?? 0}
              </p>
              <p className="text-[11px] text-ss-muted">Total</p>
            </div>
            <div className="rounded-md border border-rose-500/25 bg-rose-500/8 px-3 py-2.5 text-center">
              <p className="font-mono text-lg font-bold tabular-nums text-rose-300">
                {summary.high_count ?? 0}
              </p>
              <p className="text-[11px] text-rose-200/80">High</p>
            </div>
            <div className="rounded-md border border-amber-500/25 bg-amber-500/8 px-3 py-2.5 text-center">
              <p className="font-mono text-lg font-bold tabular-nums text-amber-300">
                {summary.medium_count ?? 0}
              </p>
              <p className="text-[11px] text-amber-200/80">Medium</p>
            </div>
            <div className="rounded-md border border-cyan-500/25 bg-cyan-500/8 px-3 py-2.5 text-center">
              <p className="font-mono text-lg font-bold tabular-nums text-cyan-300">
                {summary.low_count ?? 0}
              </p>
              <p className="text-[11px] text-cyan-200/80">Low</p>
            </div>
            <div className="rounded-md border border-ss-border bg-navy-800/40 px-3 py-2.5 text-center">
              <p className="font-mono text-lg font-bold tabular-nums text-slate-200">
                {summary.info_count ?? 0}
              </p>
              <p className="text-[11px] text-ss-muted">Info</p>
            </div>
          </div>

          {/* C. Authentication Results */}
          <div className="space-y-2.5">
            <div className="flex items-center gap-2 text-ss-blue-light">
              <MailCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
              <h3 className="ss-label-mono text-slate-200">Authentication Results (Header Claims)</h3>
            </div>
            <div className="grid gap-3 md:grid-cols-3">
              <AuthMetricCard
                title="SPF"
                analysis={spf}
                extraRows={[
                  ['Auth domain', spf.authenticated_domain || 'none'],
                  ['HELO', spf.helo_identity || 'none'],
                  ['Source', (spf.evidence_sources || []).join(', ') || 'none'],
                ]}
              />
              <AuthMetricCard
                title="DKIM"
                analysis={dkim}
                extraRows={[
                  ['Signature header', dkim.signature_present ? `Present (${dkim.signature_count})` : 'Absent'],
                  ['Crypto verified', 'No (offline)'],
                  ['Signing domains', (dkim.signing_domains || []).join(', ') || 'none'],
                ]}
              />
              <AuthMetricCard
                title="DMARC"
                analysis={dmarc}
                extraRows={[
                  ['Published policy', dmarc.published_policy || 'none'],
                  ['Disposition', dmarc.disposition || 'none'],
                  ['From domain', dmarc.header_from_domain || 'none'],
                  ['Alignment claim', dmarc.alignment_source === 'reported_header_claim' ? `SPF:${dmarc.spf_alignment || '-'} / DKIM:${dmarc.dkim_alignment || '-'}` : 'not reported'],
                ]}
              />
            </div>
          </div>

          {/* A. Sender Identity & B. Routing */}
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="space-y-2.5 rounded-md border border-ss-border bg-ss-chrome/40 p-4">
              <h3 className="ss-label-mono text-slate-200">Sender Identity &amp; Alignment</h3>
              <dl className="space-y-2 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <dt className="text-ss-muted">From domain(s)</dt>
                  <dd className="break-all font-mono text-slate-200">
                    {fromDomains.join(', ') || (headerAnalysis.field_presence?.from ? 'present (unparsed)' : 'missing')}
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <dt className="text-ss-muted">Reply-To domain(s)</dt>
                  <dd className="break-all font-mono text-slate-200">
                    {replyDomains.join(', ') || (headerAnalysis.field_presence?.reply_to ? 'present (unparsed)' : 'missing')}
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <dt className="text-ss-muted">Return-Path domain(s)</dt>
                  <dd className="break-all font-mono text-slate-200">
                    {returnDomains.join(', ') || (headerAnalysis.field_presence?.return_path ? 'present (null/unparsed)' : 'missing')}
                  </dd>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-ss-border/70 pt-2">
                  <dt className="text-ss-muted">From vs. Reply-To</dt>
                  <dd className="flex items-center gap-1.5">
                    <Badge variant={getSeverityVariant(frMismatch.severity)}>
                      {frMismatch.status || 'unavailable'}
                    </Badge>
                  </dd>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <dt className="text-ss-muted">From vs. Return-Path</dt>
                  <dd className="flex items-center gap-1.5">
                    <Badge variant={getSeverityVariant(rpMismatch.severity)}>
                      {rpMismatch.status || 'unavailable'}
                    </Badge>
                  </dd>
                </div>
              </dl>
              {mismatch.overall_note && (
                <p className="text-[11px] leading-relaxed text-ss-muted">{mismatch.overall_note}</p>
              )}
            </div>

            <div className="space-y-2.5 rounded-md border border-ss-border bg-ss-chrome/40 p-4">
              <div className="flex items-center gap-2 text-ss-blue-light">
                <Route className="h-4 w-4 shrink-0" aria-hidden="true" />
                <h3 className="ss-label-mono text-slate-200">Routing &amp; Message-ID</h3>
              </div>
              <dl className="space-y-2 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <dt className="text-ss-muted">Received hops</dt>
                  <dd className="font-mono text-slate-200">{headerAnalysis.received_count ?? 0}</dd>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <dt className="text-ss-muted">Message-ID</dt>
                  <dd className="flex items-center gap-1.5">
                    <Badge variant={headerAnalysis.message_id_valid ? 'low' : 'neutral'}>
                      {!headerAnalysis.message_id_present
                        ? 'missing'
                        : headerAnalysis.message_id_valid
                          ? 'valid syntax'
                          : 'malformed'}
                    </Badge>
                  </dd>
                </div>
                {headerAnalysis.message_id_domain && (
                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-ss-muted">Message-ID domain</dt>
                    <dd className="break-all font-mono text-slate-200">
                      {headerAnalysis.message_id_domain}
                    </dd>
                  </div>
                )}
              </dl>
              {receivedEntries.length > 0 && (
                <div className="max-h-36 space-y-1.5 overflow-y-auto border-t border-ss-border/70 pt-2">
                  {receivedEntries.slice(0, 5).map((hop) => (
                    <div
                      key={hop.index}
                      className="rounded border border-ss-border/60 bg-navy-950/60 px-2.5 py-1.5 font-mono text-[11px] text-slate-300"
                    >
                      <span>#{hop.index + 1}</span>{' '}
                      <span className="text-ss-muted">from</span> {hop.from_host || '?'}{' '}
                      <span className="text-ss-muted">by</span> {hop.by_host || '?'}{' '}
                      <span className="text-amber-300">({hop.trust_status})</span>
                    </div>
                  ))}
                  {receivedEntries.length > 5 && (
                    <p className="text-[11px] text-ss-muted">
                      Showing first 5 of {receivedEntries.length} parsed hops.
                    </p>
                  )}
                </div>
              )}
              {headerAnalysis.received_trust_note && (
                <p className="text-[11px] leading-relaxed text-ss-muted">
                  {headerAnalysis.received_trust_note}
                </p>
              )}
            </div>
          </div>

          {/* D. Security Indicators */}
          <div className="space-y-2.5">
            <div className="flex items-center gap-2 text-amber-300">
              <ShieldAlert className="h-4 w-4 shrink-0" aria-hidden="true" />
              <h3 className="ss-label-mono text-slate-200">Header Security Indicators</h3>
            </div>
            {indicators.length > 0 ? (
              <ul className="space-y-2">
                {indicators.map((ind) => (
                  <li
                    key={ind.code}
                    className="rounded-md border border-ss-border bg-ss-chrome/45 p-3.5 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-slate-100">{ind.title}</span>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge variant={getSeverityVariant(ind.severity)}>{ind.severity}</Badge>
                        <Badge variant={getTrustMeta(ind.evidence_trust).variant}>
                          {getTrustMeta(ind.evidence_trust).label}
                        </Badge>
                      </div>
                    </div>
                    <p className="mt-1.5 leading-relaxed text-slate-300">{ind.description}</p>
                    <p className="mt-1.5 text-[11px] text-ss-blue-light">
                      Next step: <span className="text-slate-300">{ind.recommendation}</span>
                    </p>
                    <p className="mt-1 font-mono text-[10px] text-ss-muted">
                      Source: {ind.evidence_source} · Code: {ind.code}
                    </p>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-ss-muted">No header security indicators generated.</p>
            )}
          </div>

          {/* Limitations Footer */}
          {limitations.length > 0 && (
            <div className="ss-callout-blue flex items-start gap-2.5 text-[11px] text-slate-300">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ss-blue-light" aria-hidden="true" />
              <ul className="list-disc space-y-1 pl-4">
                {limitations.map((lim, i) => (
                  <li key={i}>{lim}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
