export const MAX_DASHBOARD_PAGE_SIZE = 50
export const MAX_DASHBOARD_PAGES = 20 // 20 * 50 = 1,000 records max fetched client-side

function safePercent(count, total) {
  if (!total || total <= 0) return 0
  return Math.round((count / total) * 1000) / 10
}

function parseUtcTimestamp(raw) {
  if (!raw || typeof raw !== 'string') return null
  const trimmed = raw.trim()
  if (!trimmed) return null
  // FastAPI/MongoDB may serialize UTC datetimes without trailing timezone suffix
  const hasTz = /(?:Z|[+-]\d{2}:\d{2})$/i.test(trimmed)
  const normalized = hasTz ? trimmed : `${trimmed}Z`
  const date = new Date(normalized)
  return Number.isNaN(date.getTime()) ? null : date
}

export function formatAnalysisDate(raw) {
  const date = parseUtcTimestamp(raw)
  if (!date) return 'Unknown date'
  return new Intl.DateTimeFormat(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

export function computeDashboardStats(records = [], totalFromApi = null, totalPagesFromApi = 0) {
  const safeRecords = Array.isArray(records) ? records : []
  const sampleCount = safeRecords.length
  const totalAnalyses =
    typeof totalFromApi === 'number' && Number.isFinite(totalFromApi) && totalFromApi >= 0
      ? totalFromApi
      : sampleCount

  let phishingDetected = 0
  let scamsDetected = 0
  let highRiskAnalyses = 0

  const riskCounts = { Low: 0, Medium: 0, High: 0 }
  const typeCounts = { email: 0, message: 0, url: 0 }

  for (const item of safeRecords) {
    if (!item || typeof item !== 'object') continue

    if (item.prediction === 'phishing') phishingDetected += 1
    if (item.prediction === 'scam') scamsDetected += 1

    if (item.risk_level === 'Low') riskCounts.Low += 1
    else if (item.risk_level === 'Medium') riskCounts.Medium += 1
    else if (item.risk_level === 'High') {
      riskCounts.High += 1
      highRiskAnalyses += 1
    }

    if (item.detection_type === 'email') typeCounts.email += 1
    else if (item.detection_type === 'message') typeCounts.message += 1
    else if (item.detection_type === 'url') typeCounts.url += 1
  }

  const recentAnalyses = [...safeRecords]
    .sort((a, b) => {
      const ta = parseUtcTimestamp(a?.created_at)?.getTime() ?? 0
      const tb = parseUtcTimestamp(b?.created_at)?.getTime() ?? 0
      return tb - ta
    })
    .slice(0, 5)

  return {
    totalAnalyses,
    analyzedSampleCount: sampleCount,
    isPartial: totalPagesFromApi > MAX_DASHBOARD_PAGES,
    phishingDetected,
    scamsDetected,
    highRiskAnalyses,
    riskDistribution: [
      {
        key: 'Low',
        label: 'Low Risk (0–29)',
        count: riskCounts.Low,
        percent: safePercent(riskCounts.Low, sampleCount),
        barClass: 'bg-emerald-500',
        textClass: 'text-emerald-300',
      },
      {
        key: 'Medium',
        label: 'Medium Risk (30–69)',
        count: riskCounts.Medium,
        percent: safePercent(riskCounts.Medium, sampleCount),
        barClass: 'bg-amber-400',
        textClass: 'text-amber-300',
      },
      {
        key: 'High',
        label: 'High Risk (70–100)',
        count: riskCounts.High,
        percent: safePercent(riskCounts.High, sampleCount),
        barClass: 'bg-rose-500',
        textClass: 'text-rose-300',
      },
    ],
    typeBreakdown: [
      {
        key: 'email',
        label: 'Email Detection',
        count: typeCounts.email,
        percent: safePercent(typeCounts.email, sampleCount),
        barClass: 'bg-ss-blue',
        textClass: 'text-ss-blue-light',
      },
      {
        key: 'message',
        label: 'Message Detection',
        count: typeCounts.message,
        percent: safePercent(typeCounts.message, sampleCount),
        barClass: 'bg-teal-400',
        textClass: 'text-teal-300',
      },
      {
        key: 'url',
        label: 'URL Detection',
        count: typeCounts.url,
        percent: safePercent(typeCounts.url, sampleCount),
        barClass: 'bg-cyan-400',
        textClass: 'text-cyan-300',
      },
    ],
    recentAnalyses,
  }
}

function safeCount(value) {
  return typeof value === 'number' && Number.isFinite(value) && value >= 0 ? Math.trunc(value) : 0
}

/**
 * Map backend GET /api/v1/dashboard/summary and GET /api/v1/dashboard/recent
 * responses into the view-model consumed by DashboardPage.
 */
export function mapSummaryToDashboardView(summary = null, recentItems = []) {
  const safeSummary = summary && typeof summary === 'object' ? summary : {}
  const byType = safeSummary.by_type && typeof safeSummary.by_type === 'object' ? safeSummary.by_type : {}
  const byRisk =
    safeSummary.by_risk_level && typeof safeSummary.by_risk_level === 'object'
      ? safeSummary.by_risk_level
      : {}

  const totalAnalyses = safeCount(safeSummary.total_analyses)
  const phishingDetected = safeCount(safeSummary.phishing_count)
  const scamsDetected = safeCount(safeSummary.scam_count)
  const legitimateDetected = safeCount(safeSummary.legitimate_count)
  const flaggedDetected =
    typeof safeSummary.flagged_count === 'number' && Number.isFinite(safeSummary.flagged_count)
      ? safeCount(safeSummary.flagged_count)
      : phishingDetected + scamsDetected

  const lowCount = safeCount(byRisk.low)
  const mediumCount = safeCount(byRisk.medium)
  const highCount = safeCount(byRisk.high)

  const emailCount = safeCount(byType.email)
  const messageCount = safeCount(byType.message)
  const urlCount = safeCount(byType.url)

  const recentAnalyses = Array.isArray(recentItems) ? recentItems : []

  return {
    totalAnalyses,
    analyzedSampleCount: totalAnalyses,
    isPartial: false,
    phishingDetected,
    scamsDetected,
    legitimateDetected,
    flaggedDetected,
    highRiskAnalyses: highCount,
    outcomeDistribution: [
      {
        key: 'legitimate',
        label: 'Legitimate',
        count: legitimateDetected,
        percent: safePercent(legitimateDetected, totalAnalyses),
        barClass: 'bg-emerald-500',
        textClass: 'text-emerald-300',
      },
      {
        key: 'flagged',
        label: 'Phishing / Scam',
        count: flaggedDetected,
        percent: safePercent(flaggedDetected, totalAnalyses),
        barClass: 'bg-rose-500',
        textClass: 'text-rose-300',
      },
    ],
    riskDistribution: [
      {
        key: 'Low',
        label: 'Low Risk (0–29)',
        count: lowCount,
        percent: safePercent(lowCount, totalAnalyses),
        barClass: 'bg-emerald-500',
        textClass: 'text-emerald-300',
      },
      {
        key: 'Medium',
        label: 'Medium Risk (30–69)',
        count: mediumCount,
        percent: safePercent(mediumCount, totalAnalyses),
        barClass: 'bg-amber-400',
        textClass: 'text-amber-300',
      },
      {
        key: 'High',
        label: 'High Risk (70–100)',
        count: highCount,
        percent: safePercent(highCount, totalAnalyses),
        barClass: 'bg-rose-500',
        textClass: 'text-rose-300',
      },
    ],
    typeBreakdown: [
      {
        key: 'email',
        label: 'Email Detection',
        count: emailCount,
        percent: safePercent(emailCount, totalAnalyses),
        barClass: 'bg-ss-blue',
        textClass: 'text-ss-blue-light',
      },
      {
        key: 'message',
        label: 'Message Detection',
        count: messageCount,
        percent: safePercent(messageCount, totalAnalyses),
        barClass: 'bg-teal-400',
        textClass: 'text-teal-300',
      },
      {
        key: 'url',
        label: 'URL Detection',
        count: urlCount,
        percent: safePercent(urlCount, totalAnalyses),
        barClass: 'bg-cyan-400',
        textClass: 'text-cyan-300',
      },
    ],
    recentAnalyses,
  }
}
