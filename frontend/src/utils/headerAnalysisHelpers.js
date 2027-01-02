export const HEADER_SEVERITY_VARIANT = {
  high: 'high',
  medium: 'medium',
  low: 'low',
  info: 'info',
  informational: 'info',
}

export const EVIDENCE_TRUST_META = {
  trusted: { label: 'Trusted (Policy)', variant: 'low' },
  unverified: { label: 'Unverified', variant: 'medium' },
  conflicting: { label: 'Conflicting', variant: 'high' },
  unavailable: { label: 'Unavailable', variant: 'neutral' },
}

export const ASSESSMENT_META = {
  no_significant_indicators: { label: 'No Significant Indicators', variant: 'low' },
  indicators_detected: { label: 'Indicators Detected', variant: 'medium' },
  insufficient_evidence: { label: 'Insufficient Evidence', variant: 'neutral' },
}

export function getSeverityVariant(severity) {
  return HEADER_SEVERITY_VARIANT[String(severity || '').toLowerCase()] || 'neutral'
}

export function getTrustMeta(trust) {
  return (
    EVIDENCE_TRUST_META[String(trust || '').toLowerCase()] || {
      label: 'Unverified',
      variant: 'neutral',
    }
  )
}

export function getAssessmentMeta(assessment) {
  return (
    ASSESSMENT_META[String(assessment || '').toLowerCase()] || {
      label: 'Unavailable',
      variant: 'neutral',
    }
  )
}

/**
 * Extract only normalized domain portion from an email address so full personal
 * email addresses are not displayed unnecessarily in the results UI.
 */
export function extractSafeDomains(addresses = []) {
  if (!Array.isArray(addresses)) return []
  const seen = []
  for (const raw of addresses) {
    const str = String(raw || '').trim()
    const atIdx = str.lastIndexOf('@')
    const domain = (atIdx !== -1 ? str.slice(atIdx + 1) : str).trim().toLowerCase()
    if (domain && !seen.includes(domain)) {
      seen.push(domain)
    }
  }
  return seen
}

export function formatAuthStatus(status) {
  const clean = String(status || 'none').trim().toLowerCase()
  if (!clean) return 'none'
  return clean
}

export function isHeaderAnalysisAvailable(headerAnalysis) {
  return Boolean(
    headerAnalysis &&
      typeof headerAnalysis === 'object' &&
      headerAnalysis.analysis_available !== false &&
      headerAnalysis.header_security_summary,
  )
}
