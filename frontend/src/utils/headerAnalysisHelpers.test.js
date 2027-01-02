import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { validateEmailForm } from './detectionValidation.js'
import {
  extractSafeDomains,
  formatAuthStatus,
  getAssessmentMeta,
  getSeverityVariant,
  getTrustMeta,
  isHeaderAnalysisAvailable,
} from './headerAnalysisHelpers.js'

describe('headerAnalysisHelpers (Task 11.9)', () => {
  it('maps indicator severities and trust states to consistent badge metadata', () => {
    assert.equal(getSeverityVariant('high'), 'high')
    assert.equal(getSeverityVariant('medium'), 'medium')
    assert.equal(getSeverityVariant('low'), 'low')
    assert.equal(getSeverityVariant('info'), 'info')
    assert.equal(getSeverityVariant('informational'), 'info')
    assert.equal(getSeverityVariant('unknown'), 'neutral')

    assert.equal(getTrustMeta('trusted').label, 'Trusted (Policy)')
    assert.equal(getTrustMeta('unverified').label, 'Unverified')
    assert.equal(getTrustMeta('conflicting').label, 'Conflicting')
    assert.equal(getTrustMeta('unavailable').label, 'Unavailable')
  })

  it('maps header security summary assessment values safely', () => {
    assert.equal(getAssessmentMeta('no_significant_indicators').label, 'No Significant Indicators')
    assert.equal(getAssessmentMeta('indicators_detected').label, 'Indicators Detected')
    assert.equal(getAssessmentMeta('insufficient_evidence').label, 'Insufficient Evidence')
    assert.equal(getAssessmentMeta('other').label, 'Unavailable')
  })

  it('strips local parts so raw personal email addresses are not displayed unnecessarily', () => {
    const domains = extractSafeDomains([
      'private.alice@Bank.EXAMPLE',
      'other.bob@bank.example',
      'reply@OTHER.org',
      '',
    ])
    assert.deepEqual(domains, ['bank.example', 'other.org'])
    assert.equal(domains.join(',').includes('private.alice'), false)
  })

  it('handles missing or failed header_analysis gracefully', () => {
    assert.equal(isHeaderAnalysisAvailable(null), false)
    assert.equal(isHeaderAnalysisAvailable(undefined), false)
    assert.equal(isHeaderAnalysisAvailable({ analysis_available: false, error: 'Failed' }), false)
    assert.equal(
      isHeaderAnalysisAvailable({
        analysis_available: true,
        header_security_summary: { indicator_count: 2 },
      }),
      true,
    )
    assert.equal(formatAuthStatus(''), 'none')
    assert.equal(formatAuthStatus('PASS'), 'pass')
  })

  it('keeps optional email header submission backward-compatible', () => {
    assert.deepEqual(validateEmailForm({ subject: 'Hello', body: 'World' }), {})
    assert.deepEqual(
      validateEmailForm({ subject: 'Hello', body: 'World', rawHeaders: 'From: a@example.com' }),
      {},
    )
    assert.ok(validateEmailForm({ subject: 'Hello', body: 'World', rawHeaders: 'a\0b' }).rawHeaders)
  })
})
