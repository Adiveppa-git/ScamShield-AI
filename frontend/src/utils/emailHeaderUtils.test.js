import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { validateEmailForm } from './detectionValidation.js'
import {
  EMAIL_HEADER_LIMITS,
  extractHeadersFromEml,
  extractHeadersFromTxt,
  parseAndValidateHeaderFileContent,
  validateHeaderFileMeta,
  validateRawHeaders,
} from './emailHeaderUtils.js'

const enc = new TextEncoder()

describe('emailHeaderUtils (Task 11.1)', () => {
  it('accepts valid manually pasted headers', () => {
    const sample = 'From: Alice <alice@example.com>\nSubject: Hello\nDate: Mon, 31 Dec 2026 09:00:00 +0000'
    assert.equal(validateRawHeaders(sample), '')
  })

  it('rejects empty, whitespace, null-byte, and oversized manual headers', () => {
    assert.notEqual(validateRawHeaders(''), '')
    assert.notEqual(validateRawHeaders('   \n\t '), '')
    assert.notEqual(validateRawHeaders('From: a@b\0.com'), '')
    const oversized = `X-Long: ${'a'.repeat(EMAIL_HEADER_LIMITS.MAX_CHARS)}`
    assert.notEqual(validateRawHeaders(oversized), '')
  })

  it('extracts only the header section from valid CRLF and LF .eml files', () => {
    const crlf = 'From: a@example.com\r\nTo: b@example.com\r\nSubject: Test\r\n\r\nBody line 1\r\nBody line 2'
    const res1 = extractHeadersFromEml(crlf)
    assert.equal(res1.ok, true)
    assert.equal(res1.hasBodySeparator, true)
    assert.equal(res1.headers.includes('Body line 1'), false)
    assert.equal(res1.headers.includes('From: a@example.com'), true)

    const lf = 'From: a@example.com\nSubject: Only headers'
    const res2 = extractHeadersFromEml(lf)
    assert.equal(res2.ok, true)
    assert.equal(res2.hasBodySeparator, false)
  })

  it('rejects malformed .eml files without crashing', () => {
    assert.equal(extractHeadersFromEml('').ok, false)
    assert.equal(extractHeadersFromEml('\n\nJust a body with no header').ok, false)
    assert.equal(extractHeadersFromEml('This is plain prose with no RFC header fields.').ok, false)
    assert.equal(extractHeadersFromEml('From: a@b.com\0Subject: x').ok, false)
  })

  it('accepts valid .txt header text and rejects empty or null-byte .txt', () => {
    const okRes = extractHeadersFromTxt('Return-Path: <bounce@example.com>\r\nFrom: test@example.com')
    assert.equal(okRes.ok, true)
    assert.equal(extractHeadersFromTxt('   ').ok, false)
    assert.equal(extractHeadersFromTxt('From: a@b\0.com').ok, false)
  })

  it('validates file extension and pre-read size limits without trusting MIME type', () => {
    assert.equal(validateHeaderFileMeta({ name: 'sample.eml', size: 1200, type: '' }), '')
    assert.equal(validateHeaderFileMeta({ name: 'HEADERS.TXT', size: 500, type: 'application/octet-stream' }), '')
    assert.notEqual(validateHeaderFileMeta({ name: 'malware.exe', size: 500, type: 'text/plain' }), '')
    assert.notEqual(validateHeaderFileMeta({ name: 'doc.pdf', size: 500, type: 'text/plain' }), '')
    assert.notEqual(validateHeaderFileMeta({ name: 'page.html', size: 500, type: 'text/plain' }), '')
    assert.notEqual(validateHeaderFileMeta({ name: 'trick.eml.exe', size: 500, type: 'text/plain' }), '')
    assert.notEqual(validateHeaderFileMeta({ name: 'noext', size: 500, type: 'text/plain' }), '')
    assert.notEqual(validateHeaderFileMeta({ name: 'empty.eml', size: 0, type: 'message/rfc822' }), '')
    assert.notEqual(
      validateHeaderFileMeta({ name: 'huge.eml', size: EMAIL_HEADER_LIMITS.MAX_FILE_BYTES + 1, type: 'message/rfc822' }),
      '',
    )
  })

  it('rejects disguised binary files and raw null bytes inside .eml/.txt', () => {
    const pdfBytes = new Uint8Array([0x25, 0x50, 0x44, 0x46, 0x2d, 0x31, 0x2e, 0x37]).buffer
    assert.equal(parseAndValidateHeaderFileContent('fake.txt', pdfBytes).ok, false)

    const mzBytes = new Uint8Array([0x4d, 0x5a, 0x90, 0x00, 0x03]).buffer
    assert.equal(parseAndValidateHeaderFileContent('fake.eml', mzBytes).ok, false)

    const zipBytes = new Uint8Array([0x50, 0x4b, 0x03, 0x04, 0x14, 0x00]).buffer
    assert.equal(parseAndValidateHeaderFileContent('fake.eml', zipBytes).ok, false)

    const nullBytes = new Uint8Array([0x46, 0x72, 0x6f, 0x6d, 0x3a, 0x20, 0x00, 0x61]).buffer
    assert.equal(parseAndValidateHeaderFileContent('bad.txt', nullBytes).ok, false)

    const validBytes = enc.encode('From: a@example.com\r\nSubject: Hi\r\n\r\nIgnored body').buffer
    const parsed = parseAndValidateHeaderFileContent('ok.eml', validBytes)
    assert.equal(parsed.ok, true)
    assert.equal(parsed.headers, 'From: a@example.com\nSubject: Hi')
  })

  it('keeps validateEmailForm backward-compatible and validates optional rawHeaders', () => {
    assert.deepEqual(validateEmailForm({ subject: 'Hello', body: '' }), {})
    assert.deepEqual(validateEmailForm({ subject: '', body: 'Email body text' }), {})
    assert.ok(validateEmailForm({ subject: 'Hi', body: 'There', rawHeaders: 'a\0b' }).rawHeaders)
    assert.ok(
      validateEmailForm({ subject: 'Hi', body: 'There', rawHeaders: 'x'.repeat(EMAIL_HEADER_LIMITS.MAX_CHARS + 1) }).rawHeaders,
    )
    assert.ok(validateEmailForm({ subject: '', body: '', rawHeaders: 'From: a@b.com' }).form)
  })
})
