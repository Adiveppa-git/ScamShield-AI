export const EMAIL_LIMITS = {
  SUBJECT_MAX: 500,
  BODY_MAX: 50000,
  HEADERS_MAX: 25000,
}

export const MESSAGE_LIMITS = {
  TEXT_MAX: 10000,
}

// Exact accepted Literal values from backend/app/schemas/detection.py
export const MESSAGE_CHANNELS = ['SMS', 'WhatsApp', 'Instagram', 'Facebook', 'Other']

export const URL_LIMITS = {
  URL_MAX: 2048,
}

function hasWhitespaceOrControlChars(value) {
  for (let i = 0; i < value.length; i += 1) {
    const code = value.charCodeAt(i)
    if (code <= 0x1f || code === 0x7f || /\s/.test(value[i])) {
      return true
    }
  }
  return false
}

export function validateEmailForm({ subject = '', body = '', rawHeaders = '' }) {
  const errors = {}
  const subj = String(subject)
  const text = String(body)
  const headers = rawHeaders == null ? '' : String(rawHeaders)

  if (subj.includes('\0')) {
    errors.subject = 'Subject contains invalid characters.'
  } else if (subj.length > EMAIL_LIMITS.SUBJECT_MAX) {
    errors.subject = `Subject must not exceed ${EMAIL_LIMITS.SUBJECT_MAX} characters.`
  }

  if (text.includes('\0')) {
    errors.body = 'Email body contains invalid characters.'
  } else if (text.length > EMAIL_LIMITS.BODY_MAX) {
    errors.body = `Email body must not exceed ${EMAIL_LIMITS.BODY_MAX} characters.`
  }

  if (headers) {
    if (headers.includes('\0')) {
      errors.rawHeaders = 'Email headers contain invalid null characters.'
    } else if (headers.trim().length > EMAIL_LIMITS.HEADERS_MAX) {
      errors.rawHeaders = `Email headers must not exceed ${EMAIL_LIMITS.HEADERS_MAX.toLocaleString()} characters.`
    }
  }

  if (!subj.trim() && !text.trim()) {
    errors.form = 'Please enter at least an email subject or body.'
  }

  return errors
}

export function validateMessageForm({ text = '', channel = '' }) {
  const errors = {}
  const raw = String(text)

  if (raw.includes('\0')) {
    errors.text = 'Message contains invalid characters.'
  } else if (!raw.trim()) {
    errors.text = 'Please enter a message to analyze.'
  } else if (raw.trim().length > MESSAGE_LIMITS.TEXT_MAX) {
    errors.text = `Message must not exceed ${MESSAGE_LIMITS.TEXT_MAX} characters.`
  }

  if (channel && !MESSAGE_CHANNELS.includes(channel)) {
    errors.channel = `Channel must be one of: ${MESSAGE_CHANNELS.join(', ')}.`
  }

  return errors
}

export function validateUrlForm({ url = '' }) {
  const errors = {}
  const cleaned = String(url).trim()

  if (!cleaned) {
    errors.url = 'Please enter a URL to analyze.'
    return errors
  }

  if (cleaned.length > URL_LIMITS.URL_MAX) {
    errors.url = `URL must not exceed ${URL_LIMITS.URL_MAX} characters.`
    return errors
  }

  if (hasWhitespaceOrControlChars(cleaned)) {
    errors.url = 'URL must not contain whitespace or control characters.'
    return errors
  }

  let parsed
  try {
    parsed = new URL(cleaned)
  } catch {
    errors.url = 'Please enter a valid URL starting with http:// or https://.'
    return errors
  }

  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    errors.url = 'URL must start with http:// or https://.'
    return errors
  }

  const host = parsed.hostname || ''
  if (!host || host.length > 253 || host.startsWith('.') || host.endsWith('.')) {
    errors.url = 'URL must include a valid hostname.'
  }

  return errors
}
