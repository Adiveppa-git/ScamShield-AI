export const ROUTES = {
  HOME: '/',
  LOGIN: '/login',
  REGISTER: '/register',
  DASHBOARD: '/dashboard',
  DETECT_EMAIL: '/detect/email',
  DETECT_MESSAGE: '/detect/message',
  DETECT_URL: '/detect/url',
  RESULTS: '/results/:analysisId',
  HISTORY: '/history',
  PROFILE: '/profile',
  ANNOTATIONS: '/annotations',
}

export const RISK_THRESHOLDS = {
  LOW_MAX: 29,
  MEDIUM_MAX: 69,
}

export const RISK_LEVEL_BADGE_VARIANT = {
  Low: 'low',
  Medium: 'medium',
  High: 'high',
}

export function getRouteTitle(pathname) {
  if (pathname.startsWith('/detect/email')) return 'Email Phishing Detection'
  if (pathname.startsWith('/detect/message')) return 'Scam Message Detection'
  if (pathname.startsWith('/detect/url')) return 'Malicious URL Detection'
  if (pathname.startsWith('/results/')) return 'Analysis Result'
  if (pathname.startsWith('/history')) return 'Analysis History'
  if (pathname.startsWith('/profile')) return 'Account Profile'
  if (pathname.startsWith('/annotations')) return 'Human Annotation Management'
  if (pathname.startsWith('/dashboard')) return 'Security Dashboard'
  return 'ScamShield AI'
}
