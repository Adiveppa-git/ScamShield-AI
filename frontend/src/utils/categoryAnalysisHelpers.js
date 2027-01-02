/**
 * Pure helpers for rendering optional `category_analysis` payloads (Milestone 12 Task 12.8).
 *
 * Preserves exact backend taxonomy v2 identifiers, never invents fallback categories,
 * never fabricates confidence or probability values, and never persists data in storage.
 */

export const CATEGORY_DISPLAY_LABELS = Object.freeze({
  OTP_VERIFICATION: 'OTP and Verification Fraud',
  PAYMENT_UPI: 'Payment and UPI Fraud',
  LOTTERY_PRIZE: 'Lottery and Prize Scam',
  JOB_RECRUITMENT: 'Job and Recruitment Scam',
  BANKING_FINANCIAL: 'Banking and Financial Scam',
  IMPERSONATION: 'Impersonation Scam',
  ACCOUNT_SUSPENSION: 'Account Suspension Scam',
  OTHER_SCAM: 'Other Scam',
  PROMOTIONAL_SPAM: 'Promotional Spam',
  LEGITIMATE: 'Legitimate Message',
})

export function getCategoryDisplayLabel(categoryId) {
  if (typeof categoryId !== 'string') return null
  const key = categoryId.trim()
  if (!key) return null
  return Object.hasOwn(CATEGORY_DISPLAY_LABELS, key) ? CATEGORY_DISPLAY_LABELS[key] : null
}

export function formatCategoryConfidence(confidence) {
  if (typeof confidence !== 'number' || !Number.isFinite(confidence)) return null
  if (confidence < 0 || confidence > 1) return null
  return Math.round(confidence * 1000) / 10
}

export function extractProbabilityRows(probabilities) {
  if (!probabilities || typeof probabilities !== 'object' || Array.isArray(probabilities)) {
    return []
  }
  const rows = []
  for (const [key, rawVal] of Object.entries(probabilities)) {
    const pct = formatCategoryConfidence(rawVal)
    if (pct === null) continue
    const label = getCategoryDisplayLabel(key)
    rows.push({
      key,
      label: label || key,
      value: rawVal,
      pct,
    })
  }
  rows.sort((a, b) => b.value - a.value)
  return rows
}

export function normalizeCategoryAnalysis(categoryAnalysis) {
  if (!categoryAnalysis || typeof categoryAnalysis !== 'object' || Array.isArray(categoryAnalysis)) {
    return {
      renderable: false,
      state: 'MISSING',
      status: null,
      badgeLabel: 'Unavailable',
      badgeVariant: 'neutral',
      predictedCategory: null,
      displayLabel: null,
      confidencePct: null,
      probabilityRows: [],
      taxonomyVersion: null,
      modelVersion: null,
      requiresReview: true,
      reason: null,
    }
  }

  const rawStatus =
    typeof categoryAnalysis.status === 'string' ? categoryAnalysis.status.trim().toUpperCase() : ''
  const predictedCategory =
    typeof categoryAnalysis.predicted_category === 'string' &&
    categoryAnalysis.predicted_category.trim()
      ? categoryAnalysis.predicted_category.trim()
      : null
  const displayLabel = predictedCategory ? getCategoryDisplayLabel(predictedCategory) : null
  const confidencePct = formatCategoryConfidence(categoryAnalysis.confidence)
  const probabilityRows = extractProbabilityRows(categoryAnalysis.category_probabilities)
  const taxonomyVersion =
    typeof categoryAnalysis.taxonomy_version === 'string' &&
    categoryAnalysis.taxonomy_version.trim()
      ? categoryAnalysis.taxonomy_version.trim()
      : null
  const modelVersion =
    typeof categoryAnalysis.model_version === 'string' && categoryAnalysis.model_version.trim()
      ? categoryAnalysis.model_version.trim()
      : null
  const reason =
    typeof categoryAnalysis.reason === 'string' && categoryAnalysis.reason.trim()
      ? categoryAnalysis.reason.trim()
      : null
  const requiresReview = Boolean(categoryAnalysis.requires_review)

  if (rawStatus === 'MODEL_NOT_AVAILABLE') {
    return {
      renderable: true,
      state: 'MODEL_NOT_AVAILABLE',
      status: rawStatus,
      badgeLabel: 'Unavailable',
      badgeVariant: 'info',
      predictedCategory: null,
      displayLabel: null,
      confidencePct: null,
      probabilityRows: [],
      taxonomyVersion,
      modelVersion: null,
      requiresReview: true,
      reason:
        'The category classification model is not yet available.',
    }
  }

  if (rawStatus === 'COMPLETED' && predictedCategory && displayLabel && !requiresReview) {
    return {
      renderable: true,
      state: 'COMPLETED',
      status: rawStatus,
      badgeLabel: 'Completed',
      badgeVariant: 'low',
      predictedCategory,
      displayLabel,
      confidencePct,
      probabilityRows,
      taxonomyVersion,
      modelVersion,
      requiresReview: false,
      reason,
    }
  }

  if (rawStatus === 'REVIEW_REQUIRED' || (rawStatus === 'COMPLETED' && requiresReview)) {
    return {
      renderable: true,
      state: 'REVIEW_REQUIRED',
      status: 'REVIEW_REQUIRED',
      badgeLabel: 'Review Required',
      badgeVariant: 'medium',
      predictedCategory,
      displayLabel: displayLabel || predictedCategory,
      confidencePct,
      probabilityRows,
      taxonomyVersion,
      modelVersion,
      requiresReview: true,
      reason:
        reason ||
        'This category prediction has insufficient confidence and requires human review.',
    }
  }

  return {
    renderable: true,
    state: 'UNKNOWN',
    status: rawStatus || 'UNKNOWN',
    badgeLabel: 'Unavailable',
    badgeVariant: 'neutral',
    predictedCategory: null,
    displayLabel: null,
    confidencePct: null,
    probabilityRows: [],
    taxonomyVersion,
    modelVersion: null,
    requiresReview: true,
    reason:
      reason ||
      'Category classification status is unavailable or unrecognized. Existing binary detection results above remain valid.',
  }
}
