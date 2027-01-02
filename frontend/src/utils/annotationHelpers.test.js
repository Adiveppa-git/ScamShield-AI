import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { describe, it } from 'node:test'
import {
  CONFIDENCE_SCALE,
  TAXONOMY_V2_TRAINING_CATEGORIES,
  UNCERTAIN_CATEGORY,
  formatKappaDisplay,
  formatRoleLabel,
  getAnnotationCategoryLabel,
  validateAnnotationForm,
} from './annotationHelpers.js'

describe('annotationHelpers (Task 13.1 Web System)', () => {
  it('exposes exact 10 taxonomy v2 training categories and separate UNCERTAIN', () => {
    assert.equal(TAXONOMY_V2_TRAINING_CATEGORIES.length, 10)
    assert.equal(TAXONOMY_V2_TRAINING_CATEGORIES.includes(UNCERTAIN_CATEGORY), false)
    assert.equal(getAnnotationCategoryLabel('OTP_VERIFICATION'), 'OTP and Verification Fraud')
    assert.equal(getAnnotationCategoryLabel(UNCERTAIN_CATEGORY), 'Uncertain (Review Only)')
  })

  it('validates confidence 1-5 and required evidence', () => {
    assert.deepEqual(CONFIDENCE_SCALE, [1, 2, 3, 4, 5])
    const bad = validateAnnotationForm({
      primaryCategory: '',
      confidence: 6,
      evidenceReason: '   ',
      isUncertain: false,
    })
    assert.ok(bad.primaryCategory)
    assert.ok(bad.confidence)
    assert.ok(bad.evidenceReason)

    const ok = validateAnnotationForm({
      primaryCategory: 'PAYMENT_UPI',
      confidence: 4,
      evidenceReason: 'Asks to scan QR code to receive money.',
      isUncertain: false,
    })
    assert.deepEqual(ok, {})

    const okUncertain = validateAnnotationForm({
      primaryCategory: '',
      confidence: 2,
      evidenceReason: 'Masked link lacks context.',
      isUncertain: true,
    })
    assert.deepEqual(okUncertain, {})
  })

  it('suppresses Cohen kappa when insufficient overlap exists or restricted to adjudicator', () => {
    const res = formatKappaDisplay({
      cohens_kappa: null,
      cohens_kappa_status: 'INSUFFICIENT_OVERLAP',
      pilot_target: 50,
    })
    assert.equal(res.text, 'Insufficient overlap')
    assert.ok(res.note.includes('50'))

    const restricted = formatKappaDisplay({
      agreement_metrics_hidden: true,
      cohens_kappa: null,
      cohens_kappa_status: 'RESTRICTED_TO_ADJUDICATOR',
    })
    assert.equal(restricted.text, 'Hidden during review')
    assert.ok(restricted.note.includes('Adjudicator'))

    const met = formatKappaDisplay({
      cohens_kappa: 0.912,
      cohens_kappa_status: 'COMPUTED',
      meets_release_agreement: true,
      target_kappa: 0.85,
    })
    assert.equal(met.text, '0.912')
    assert.ok(met.note.includes('Meets'))
  })

  it('maps role labels safely and dashboard covers pilot_50, search, full guidelines, privacy, and XSS safety', () => {
    assert.equal(formatRoleLabel('reviewer_a'), 'Reviewer A')
    assert.equal(formatRoleLabel('reviewer_b'), 'Reviewer B')
    assert.equal(formatRoleLabel('adjudicator'), 'Adjudicator')
    assert.equal(formatRoleLabel('other'), 'Unauthorized')

    const pageSrc = readFileSync(
      new URL('../pages/Annotations/AnnotationDashboardPage.jsx', import.meta.url),
      'utf8',
    )
    assert.equal(pageSrc.includes('dangerouslySetInnerHTML'), false)
    assert.equal(pageSrc.includes('innerHTML'), false)
    assert.equal(pageSrc.includes('localStorage'), false)
    assert.equal(pageSrc.includes('sessionStorage'), false)
    assert.equal(pageSrc.includes('pilot_50'), true)
    assert.equal(pageSrc.includes('Search by record ID'), true)
    assert.equal(pageSrc.includes('Inclusion Criteria'), true)
    assert.equal(pageSrc.includes('Exclusion Criteria'), true)
    assert.equal(pageSrc.includes('Category Boundary Rules'), true)
    assert.equal(pageSrc.includes('Multi-Intent Policy'), true)
    assert.equal(pageSrc.includes('Distinction from Similar Categories'), true)
    assert.equal(pageSrc.includes('agreement_metrics_hidden'), true)
  })
})
