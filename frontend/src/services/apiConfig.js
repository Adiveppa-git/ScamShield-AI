const rawBaseUrl = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
const rawPrefix = import.meta.env.VITE_API_PREFIX || '/api/v1'

export const API_BASE_URL = rawBaseUrl.replace(/\/+$/, '')
export const API_PREFIX = rawPrefix.startsWith('/')
  ? rawPrefix.replace(/\/+$/, '')
  : `/${rawPrefix.replace(/\/+$/, '')}`

export const API_V1_URL = `${API_BASE_URL}${API_PREFIX}`

export const ENDPOINTS = {
  HEALTH: '/health',
  HEALTH_DATABASE: '/health/database',
  AUTH: {
    REGISTER: '/auth/register',
    LOGIN: '/auth/login',
    ME: '/auth/me',
  },
  DETECT: {
    EMAIL: '/detect/email',
    MESSAGE: '/detect/message',
    URL: '/detect/url',
  },
  HISTORY: {
    LIST: '/history',
    DETAIL: (analysisId) => `/history/${encodeURIComponent(analysisId)}`,
  },
  DASHBOARD: {
    SUMMARY: '/dashboard/summary',
    RECENT: '/dashboard/recent',
  },
  ASSISTANT: {
    CONTEXT: '/assistant/context',
    CHAT: '/assistant/chat',
    STREAM: '/assistant/chat/stream',
  },
  ANNOTATIONS: {
    ME: '/annotations/me',
    TAXONOMY: '/annotations/taxonomy',
    OVERVIEW: '/annotations/overview',
    TASKS: '/annotations/tasks',
    TASK_DETAIL: (recordId) => `/annotations/tasks/${encodeURIComponent(recordId)}`,
    SUBMIT: (recordId) => `/annotations/tasks/${encodeURIComponent(recordId)}/submit`,
    ADJUDICATE: (recordId) => `/annotations/tasks/${encodeURIComponent(recordId)}/adjudicate`,
    QUALITY: '/annotations/quality',
    EXPORT: '/annotations/export',
  },
}
