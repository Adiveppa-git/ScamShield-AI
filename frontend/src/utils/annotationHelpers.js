import { CATEGORY_DISPLAY_LABELS, getCategoryDisplayLabel } from './categoryAnalysisHelpers.js'

export const TAXONOMY_V2_TRAINING_CATEGORIES = Object.freeze(Object.keys(CATEGORY_DISPLAY_LABELS))
export const UNCERTAIN_CATEGORY = 'UNCERTAIN'
export const CONFIDENCE_SCALE = Object.freeze([1, 2, 3, 4, 5])

export function getAnnotationCategoryLabel(categoryId) {
  if (categoryId === UNCERTAIN_CATEGORY) return 'Uncertain (Review Only)'
  return getCategoryDisplayLabel(categoryId) || String(categoryId || '')
}

export function formatRoleLabel(role) {
  if (role === 'reviewer_a') return 'Reviewer A'
  if (role === 'reviewer_b') return 'Reviewer B'
  if (role === 'adjudicator') return 'Adjudicator'
  return 'Unauthorized'
}

export function validateAnnotationForm({ primaryCategory, confidence, evidenceReason, isUncertain }) {
  const errors = {}
  const effectiveCat = isUncertain ? UNCERTAIN_CATEGORY : String(primaryCategory || '').trim()
  if (!effectiveCat) {
    errors.primaryCategory = 'Select a taxonomy v2 category or mark Uncertain.'
  } else if (
    effectiveCat !== UNCERTAIN_CATEGORY &&
    !TAXONOMY_V2_TRAINING_CATEGORIES.includes(effectiveCat)
  ) {
    errors.primaryCategory = 'Selected category is not part of taxonomy v2.'
  }
  const confNum = Number(confidence)
  if (!Number.isInteger(confNum) || confNum < 1 || confNum > 5) {
    errors.confidence = 'Choose a confidence score from 1 to 5.'
  }
  if (!String(evidenceReason || '').trim()) {
    errors.evidenceReason = 'Provide observable evidence or reason for your decision.'
  }
  return errors
}

export function formatKappaDisplay(quality) {
  if (!quality) return { text: 'Not available', note: 'Quality metrics unavailable.' }
  if (quality.agreement_metrics_hidden || quality.cohens_kappa_status === 'RESTRICTED_TO_ADJUDICATOR') {
    return {
      text: 'Hidden during review',
      note: 'Agreement and kappa metrics are restricted to the Adjudicator to protect independent judgment.',
    }
  }
  if (quality.cohens_kappa_status === 'INSUFFICIENT_OVERLAP' || quality.cohens_kappa === null) {
    return {
      text: 'Insufficient overlap',
      note: `Requires at least ${quality.pilot_target ?? 50} independently overlapping records.`,
    }
  }
  return {
    text: Number(quality.cohens_kappa).toFixed(3),
    note: quality.meets_release_agreement
      ? `Meets release target (>= ${quality.target_kappa ?? 0.85})`
      : `Below release target (>= ${quality.target_kappa ?? 0.85})`,
  }
}
