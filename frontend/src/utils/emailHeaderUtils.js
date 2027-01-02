export const EMAIL_HEADER_LIMITS = {
  MAX_CHARS: 25000,
  MAX_FILE_BYTES: 200 * 1024, // 200 KB pre-read limit
  ALLOWED_EXTENSIONS: ['.eml', '.txt'],
}

// Common non-text / executable / archive magic headers rejected regardless of MIME or filename
const BINARY_SIGNATURES = [
  [0x25, 0x50, 0x44, 0x46], // %PDF
  [0x50, 0x4b, 0x03, 0x04], // ZIP/DOCX/JAR
  [0x4d, 0x5a], // MZ (Windows PE/EXE/DLL)
  [0x7f, 0x45, 0x4c, 0x46], // ELF
  [0x89, 0x50, 0x4e, 0x47], // PNG
  [0xff, 0xd8, 0xff], // JPEG
  [0x47, 0x49, 0x46, 0x38], // GIF8
]

const HEADER_LINE_RE = /^[A-Za-z0-9-]+:\s*.*$/

export function getFileExtension(filename = '') {
  const clean = String(filename).trim().toLowerCase()
  const dot = clean.lastIndexOf('.')
  if (dot <= 0 || dot === clean.length - 1) return ''
  return clean.slice(dot)
}

function hasDisguisedBinarySignature(bytes) {
  for (const sig of BINARY_SIGNATURES) {
    if (bytes.length < sig.length) continue
    let match = true
    for (let i = 0; i < sig.length; i += 1) {
      if (bytes[i] !== sig[i]) {
        match = false
        break
      }
    }
    if (match) return true
  }
  return false
}

function hasExcessiveControlChars(text) {
  if (!text) return false
  let ctrlCount = 0
  for (let i = 0; i < text.length; i += 1) {
    const code = text.charCodeAt(i)
    // Allow tab (9), LF (10), CR (13)
    if ((code < 32 && code !== 9 && code !== 10 && code !== 13) || code === 127) {
      ctrlCount += 1
    }
  }
  return ctrlCount > 0 && ctrlCount / text.length > 0.01
}

export function validateRawHeaders(rawText, { allowEmpty = false } = {}) {
  const text = typeof rawText === 'string' ? rawText : String(rawText ?? '')

  if (text.includes('\0')) {
    return 'Email headers contain invalid null characters.'
  }

  const trimmed = text.trim()
  if (!trimmed) {
    return allowEmpty ? '' : 'Email headers cannot be empty.'
  }

  if (trimmed.length > EMAIL_HEADER_LIMITS.MAX_CHARS) {
    return `Email headers must not exceed ${EMAIL_HEADER_LIMITS.MAX_CHARS.toLocaleString()} characters.`
  }

  if (hasExcessiveControlChars(trimmed)) {
    return 'Email headers contain unsupported binary or control characters.'
  }

  return ''
}

export function validateHeaderFileMeta(file) {
  if (!file || typeof file.name !== 'string') {
    return 'No valid file selected.'
  }

  const ext = getFileExtension(file.name)
  if (!EMAIL_HEADER_LIMITS.ALLOWED_EXTENSIONS.includes(ext)) {
    return `Unsupported file type. Only ${EMAIL_HEADER_LIMITS.ALLOWED_EXTENSIONS.join(' and ')} files are allowed.`
  }

  if (typeof file.size !== 'number' || file.size <= 0) {
    return 'The selected file is empty.'
  }

  if (file.size > EMAIL_HEADER_LIMITS.MAX_FILE_BYTES) {
    const maxKb = Math.round(EMAIL_HEADER_LIMITS.MAX_FILE_BYTES / 1024)
    return `File exceeds the ${maxKb} KB size limit. Please copy only the header section.`
  }

  return ''
}

export function extractHeadersFromEml(rawText) {
  if (typeof rawText !== 'string') {
    return { ok: false, error: 'Unable to read .eml file content.' }
  }

  if (rawText.includes('\0')) {
    return { ok: false, error: 'The .eml file contains invalid null characters.' }
  }

  const normalized = rawText.replace(/\r\n/g, '\n').replace(/\r/g, '\n')
  if (!normalized.trim()) {
    return { ok: false, error: 'The .eml file is empty.' }
  }

  // Split at the first blank line (RFC 5322 header/body separator)
  const sepIndex = normalized.indexOf('\n\n')
  const hasBodySeparator = sepIndex !== -1
  const headerSection = (hasBodySeparator ? normalized.slice(0, sepIndex) : normalized).trim()

  if (!headerSection) {
    return { ok: false, error: 'Could not find a header section before the blank line in the .eml file.' }
  }

  // Require at least one syntactically plausible RFC 5322 header line (field-name: value)
  const lines = headerSection.split('\n')
  const hasHeaderField = lines.some((line) => HEADER_LINE_RE.test(line))
  if (!hasHeaderField) {
    return { ok: false, error: 'Malformed .eml file: no valid email header fields found.' }
  }

  const err = validateRawHeaders(headerSection)
  if (err) {
    return { ok: false, error: err }
  }

  return {
    ok: true,
    headers: headerSection,
    hasBodySeparator,
  }
}

export function extractHeadersFromTxt(rawText) {
  if (typeof rawText !== 'string') {
    return { ok: false, error: 'Unable to read .txt file content.' }
  }

  if (rawText.includes('\0')) {
    return { ok: false, error: 'The .txt file contains invalid null characters.' }
  }

  const normalized = rawText.replace(/\r\n/g, '\n').replace(/\r/g, '\n').trim()
  const err = validateRawHeaders(normalized)
  if (err) {
    return { ok: false, error: err }
  }

  return {
    ok: true,
    headers: normalized,
    hasBodySeparator: false,
  }
}

export function parseAndValidateHeaderFileContent(filename, arrayBuffer) {
  const ext = getFileExtension(filename)
  if (!EMAIL_HEADER_LIMITS.ALLOWED_EXTENSIONS.includes(ext)) {
    return {
      ok: false,
      error: `Unsupported file type. Only ${EMAIL_HEADER_LIMITS.ALLOWED_EXTENSIONS.join(' and ')} files are allowed.`,
    }
  }

  if (!arrayBuffer || arrayBuffer.byteLength === 0) {
    return { ok: false, error: 'The selected file is empty.' }
  }

  if (arrayBuffer.byteLength > EMAIL_HEADER_LIMITS.MAX_FILE_BYTES) {
    const maxKb = Math.round(EMAIL_HEADER_LIMITS.MAX_FILE_BYTES / 1024)
    return { ok: false, error: `File exceeds the ${maxKb} KB size limit.` }
  }

  const bytes = new Uint8Array(arrayBuffer)
  if (hasDisguisedBinarySignature(bytes)) {
    return { ok: false, error: 'File content appears to be binary and is not valid header text.' }
  }

  // Reject any raw null byte before decoding
  for (let i = 0; i < bytes.length; i += 1) {
    if (bytes[i] === 0x00) {
      return { ok: false, error: 'File contains invalid null bytes and cannot be processed.' }
    }
  }

  let decoded
  try {
    decoded = new TextDecoder('utf-8', { fatal: false }).decode(bytes)
  } catch {
    return { ok: false, error: 'Unable to decode the selected file as UTF-8 text.' }
  }

  return ext === '.eml' ? extractHeadersFromEml(decoded) : extractHeadersFromTxt(decoded)
}
