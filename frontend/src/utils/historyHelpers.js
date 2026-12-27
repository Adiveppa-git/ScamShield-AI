export const HISTORY_PAGE_SIZE = 10

export const DETECTION_TYPE_FILTERS = [
  { value: '', label: 'All Types' },
  { value: 'email', label: 'Email' },
  { value: 'message', label: 'Message' },
  { value: 'url', label: 'URL' },
]

const OBJECT_ID_RE = /^[0-9a-fA-F]{24}$/

export function isValidObjectId(value) {
  return typeof value === 'string' && OBJECT_ID_RE.test(value.trim())
}

export function normalizeResultRecord(record) {
  if (!record || typeof record !== 'object') return null
  return {
    ...record,
    analysis_id: record.analysis_id || record.id || null,
    model_confidence:
      typeof record.model_confidence === 'number'
        ? record.model_confidence
        : typeof record.confidence === 'number'
          ? record.confidence
          : null,
  }
}

export function formatConfidencePercent(record) {
  const raw =
    typeof record?.model_confidence === 'number'
      ? record.model_confidence
      : typeof record?.confidence === 'number'
        ? record.confidence
        : null
  if (raw === null || !Number.isFinite(raw)) return 'N/A'
  return `${(raw * 100).toFixed(1)}%`
}

export function filterHistoryItems(items = [], query = '') {
  const safeItems = Array.isArray(items) ? items : []
  const cleaned = String(query || '').trim().toLowerCase()
  if (!cleaned) return safeItems

  return safeItems.filter((item) => {
    const haystack = [
      item?.id,
      item?.detection_type,
      item?.prediction,
      item?.risk_level,
      item?.input_summary,
      item?.channel,
    ]
      .filter(Boolean)
      .join(' ')
      .toLowerCase()
    return haystack.includes(cleaned)
  })
}
