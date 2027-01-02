import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { describe, it } from 'node:test'
import {
  CATEGORY_DISPLAY_LABELS,
  extractProbabilityRows,
  formatCategoryConfidence,
  getCategoryDisplayLabel,
  normalizeCategoryAnalysis,
} from './categoryAnalysisHelpers.js'

// TEST FIXTURES ONLY — NOT production model predictions.
describe('categoryAnalysisHelpers (Task 12.8)', () => {
  it('1. handles MODEL_NOT_AVAILABLE without fabricated values', () => {
    const vm = normalizeCategoryAnalysis({
      status: 'MODEL_NOT_AVAILABLE',
      predicted_category: 'OTP_VERIFICATION', // must be ignored in unavailable state
      confidence: 0.99,
      category_probabilities: { OTP_VERIFICATION: 0.99 },
      taxonomy_version: 'scam_category_taxonomy_v2',
      model_version: 'fake_should_be_hidden',
      requires_review: true,
      reason: 'No trained multi-class scam category model artifact is currently available.',
    })
    assert.equal(vm.renderable, true)
    assert.equal(vm.state, 'MODEL_NOT_AVAILABLE')
    assert.equal(vm.badgeLabel, 'Unavailable')
    assert.equal(vm.predictedCategory, null)
    assert.equal(vm.displayLabel, null)
    assert.equal(vm.confidencePct, null)
    assert.deepEqual(vm.probabilityRows, [])
    assert.equal(vm.modelVersion, null)
    assert.equal(vm.taxonomyVersion, 'scam_category_taxonomy_v2')
    assert.equal(vm.reason, 'The category classification model is not yet available.')
  })

  it('2. handles COMPLETED fixture with actual category, confidence, metadata, and probabilities', () => {
    const vm = normalizeCategoryAnalysis({
      status: 'COMPLETED',
      predicted_category: 'OTP_VERIFICATION',
      confidence: 0.874,
      category_probabilities: {
        OTP_VERIFICATION: 0.874,
        BANKING_FINANCIAL: 0.086,
        LEGITIMATE: 0.04,
      },
      taxonomy_version: 'scam_category_taxonomy_v2',
      model_version: 'test_fixture_v1',
      requires_review: false,
      reason: 'Valid multi-class category prediction produced.',
    })
    assert.equal(vm.state, 'COMPLETED')
    assert.equal(vm.badgeLabel, 'Completed')
    assert.equal(vm.predictedCategory, 'OTP_VERIFICATION')
    assert.equal(vm.displayLabel, 'OTP and Verification Fraud')
    assert.equal(vm.confidencePct, 87.4)
    assert.equal(vm.taxonomyVersion, 'scam_category_taxonomy_v2')
    assert.equal(vm.modelVersion, 'test_fixture_v1')
    assert.equal(vm.requiresReview, false)
    assert.equal(vm.probabilityRows.length, 3)
    assert.equal(vm.probabilityRows[0].key, 'OTP_VERIFICATION')
    assert.equal(vm.probabilityRows[0].pct, 87.4)
  })

  it('3. handles REVIEW_REQUIRED fixture without presenting it as confirmed', () => {
    const vm = normalizeCategoryAnalysis({
      status: 'REVIEW_REQUIRED',
      predicted_category: 'PAYMENT_UPI',
      confidence: 0.42,
      category_probabilities: { PAYMENT_UPI: 0.42, BANKING_FINANCIAL: 0.38, LEGITIMATE: 0.2 },
      taxonomy_version: 'scam_category_taxonomy_v2',
      model_version: 'test_fixture_v1',
      requires_review: true,
      reason: 'Predicted category confidence is below the review threshold; manual review required.',
    })
    assert.equal(vm.state, 'REVIEW_REQUIRED')
    assert.equal(vm.badgeLabel, 'Review Required')
    assert.equal(vm.displayLabel, 'Payment and UPI Fraud')
    assert.equal(vm.confidencePct, 42)
    assert.equal(vm.requiresReview, true)
  })

  it('4. handles unknown status safely without inventing a fallback category', () => {
    const vm = normalizeCategoryAnalysis({
      status: 'SOME_FUTURE_UNKNOWN_STATUS',
      predicted_category: 'LOTTERY_PRIZE',
      confidence: 0.91,
    })
    assert.equal(vm.renderable, true)
    assert.equal(vm.state, 'UNKNOWN')
    assert.equal(vm.predictedCategory, null)
    assert.equal(vm.displayLabel, null)
    assert.equal(vm.confidencePct, null)
    assert.deepEqual(vm.probabilityRows, [])
  })

  it('5. handles absent/missing category_analysis for backward compatibility', () => {
    assert.equal(normalizeCategoryAnalysis(undefined).renderable, false)
    assert.equal(normalizeCategoryAnalysis(null).renderable, false)
    assert.equal(normalizeCategoryAnalysis('malformed').renderable, false)
  })

  it('6. handles null and out-of-range confidence/category values safely', () => {
    assert.equal(formatCategoryConfidence(null), null)
    assert.equal(formatCategoryConfidence(Number.NaN), null)
    assert.equal(formatCategoryConfidence(1.5), null)
    assert.equal(formatCategoryConfidence(-0.1), null)
    assert.equal(formatCategoryConfidence(0.0), 0)
    assert.equal(formatCategoryConfidence(1.0), 100)
    assert.equal(getCategoryDisplayLabel(null), null)
    assert.equal(getCategoryDisplayLabel('UNKNOWN_LABEL'), null)
  })

  it('7. maps all ten taxonomy v2 backend identifiers to exact human-readable display labels', () => {
    assert.deepEqual(CATEGORY_DISPLAY_LABELS, {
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
    assert.equal(Object.keys(CATEGORY_DISPLAY_LABELS).length, 10)
    assert.equal(Object.hasOwn(CATEGORY_DISPLAY_LABELS, 'UNCERTAIN'), false)
  })

  it('8. extracts and sorts probability distribution only from valid numeric entries', () => {
    assert.deepEqual(extractProbabilityRows(null), [])
    assert.deepEqual(extractProbabilityRows([]), [])
    const rows = extractProbabilityRows({
      IMPERSONATION: 0.25,
      ACCOUNT_SUSPENSION: 0.65,
      INVALID: 'bad',
    })
    assert.equal(rows.length, 2)
    assert.equal(rows[0].key, 'ACCOUNT_SUSPENSION')
    assert.equal(rows[0].label, 'Account Suspension Scam')
    assert.equal(rows[1].key, 'IMPERSONATION')
  })

  it('9. keeps COMPLETED with requires_review=true routed to REVIEW_REQUIRED', () => {
    const vm = normalizeCategoryAnalysis({
      status: 'COMPLETED',
      predicted_category: 'JOB_RECRUITMENT',
      confidence: 0.51,
      requires_review: true,
    })
    assert.equal(vm.state, 'REVIEW_REQUIRED')
    assert.equal(vm.requiresReview, true)
  })

  it('10. panel component uses responsive layout classes and never writes to browser storage', () => {
    const panelSrc = readFileSync(
      new URL('../components/detection/ScamCategoryAnalysisPanel.jsx', import.meta.url),
      'utf8',
    )
    assert.ok(panelSrc.includes('Scam Category Analysis'))
    assert.ok(panelSrc.includes('sm:grid-cols-2'))
    assert.ok(panelSrc.includes('break-words'))
    assert.equal(panelSrc.includes('localStorage'), false)
    assert.equal(panelSrc.includes('sessionStorage'), false)

    const cardSrc = readFileSync(
      new URL('../components/detection/DetectionResultCard.jsx', import.meta.url),
      'utf8',
    )
    assert.ok(cardSrc.includes("result.detection_type === 'message' && result.category_analysis"))
    assert.ok(cardSrc.includes('ScamCategoryAnalysisPanel'))
  })
})
