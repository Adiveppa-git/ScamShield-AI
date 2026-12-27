const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export const AUTH_RULES = {
  NAME_MIN: 2,
  NAME_MAX: 100,
  PASSWORD_MIN: 8,
  PASSWORD_MAX: 128,
}

export function normalizeEmail(value) {
  return String(value || '').trim().toLowerCase()
}

export function isValidEmail(value) {
  return EMAIL_RE.test(normalizeEmail(value))
}

export function getPasswordStrength(password) {
  const value = String(password || '')
  if (!value) {
    return { score: 0, label: '', colorClass: 'bg-navy-700' }
  }
  let score = 0
  if (value.length >= AUTH_RULES.PASSWORD_MIN) score += 1
  if (value.length >= 12) score += 1
  if (/[A-Z]/.test(value) && /[a-z]/.test(value)) score += 1
  if (/\d/.test(value)) score += 1
  if (/[^A-Za-z0-9]/.test(value)) score += 1

  if (value.length < AUTH_RULES.PASSWORD_MIN || score <= 2) {
    return { score: Math.max(1, score), label: 'Weak', colorClass: 'bg-rose-500' }
  }
  if (score <= 3) {
    return { score, label: 'Fair', colorClass: 'bg-amber-400' }
  }
  return { score, label: 'Strong', colorClass: 'bg-emerald-400' }
}

export function validateRegisterForm({ name, email, password, confirmPassword }) {
  const errors = {}
  const trimmedName = String(name || '').trim()
  const cleanEmail = normalizeEmail(email)

  if (!trimmedName) {
    errors.name = 'Full name is required.'
  } else if (trimmedName.length < AUTH_RULES.NAME_MIN) {
    errors.name = `Full name must be at least ${AUTH_RULES.NAME_MIN} characters.`
  } else if (trimmedName.length > AUTH_RULES.NAME_MAX) {
    errors.name = `Full name must not exceed ${AUTH_RULES.NAME_MAX} characters.`
  }

  if (!cleanEmail) {
    errors.email = 'Email address is required.'
  } else if (!isValidEmail(cleanEmail)) {
    errors.email = 'Please enter a valid email address.'
  }

  if (!password) {
    errors.password = 'Password is required.'
  } else if (!String(password).trim()) {
    errors.password = 'Password must not consist solely of whitespace.'
  } else if (String(password).includes('\0')) {
    errors.password = 'Password contains invalid characters.'
  } else if (password.length < AUTH_RULES.PASSWORD_MIN) {
    errors.password = `Password must be at least ${AUTH_RULES.PASSWORD_MIN} characters.`
  } else if (password.length > AUTH_RULES.PASSWORD_MAX) {
    errors.password = `Password must not exceed ${AUTH_RULES.PASSWORD_MAX} characters.`
  }

  if (!confirmPassword) {
    errors.confirmPassword = 'Please confirm your password.'
  } else if (password !== confirmPassword) {
    errors.confirmPassword = 'Passwords do not match.'
  }

  return errors
}

export function validateLoginForm({ email, password }) {
  const errors = {}
  const cleanEmail = normalizeEmail(email)

  if (!cleanEmail) {
    errors.email = 'Email address is required.'
  } else if (!isValidEmail(cleanEmail)) {
    errors.email = 'Please enter a valid email address.'
  }

  if (!password) {
    errors.password = 'Password is required.'
  } else if (password.length > AUTH_RULES.PASSWORD_MAX) {
    errors.password = `Password must not exceed ${AUTH_RULES.PASSWORD_MAX} characters.`
  }

  return errors
}

export function validateProfileName(name) {
  const raw = String(name ?? '')
  if (raw.includes('\0')) {
    return 'Full name contains invalid characters.'
  }
  const trimmed = raw.trim()
  if (!trimmed) {
    return 'Full name is required.'
  }
  if (trimmed.length < AUTH_RULES.NAME_MIN) {
    return `Full name must be at least ${AUTH_RULES.NAME_MIN} characters.`
  }
  if (trimmed.length > AUTH_RULES.NAME_MAX) {
    return `Full name must not exceed ${AUTH_RULES.NAME_MAX} characters.`
  }
  return ''
}

export function formatApiErrorMessage(err, fallback = 'Request failed. Please try again.') {
  if (!err) return fallback
  if (Array.isArray(err.details) && err.details.length > 0) {
    return err.details
      .map((item) => (item?.field ? `${item.field}: ${item.issue}` : item?.issue))
      .filter(Boolean)
      .join(' ')
  }
  return err.message || fallback
}
