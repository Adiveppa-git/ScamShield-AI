import axios from 'axios'
import { API_BASE_URL, API_V1_URL } from './apiConfig'
import { getStoredToken } from '../utils/tokenStorage'

export function normalizeApiError(error) {
  const response = error?.response
  const payload = response?.data

  if (payload?.error) {
    return {
      status: response.status,
      code: payload.error.code || 'API_ERROR',
      message: payload.error.message || 'Request failed.',
      details: Array.isArray(payload.error.details) ? payload.error.details : [],
    }
  }

  if (response) {
    return {
      status: response.status,
      code: 'HTTP_ERROR',
      message: payload?.detail || error.message || 'Request failed.',
      details: [],
    }
  }

  return {
    status: 0,
    code: 'NETWORK_ERROR',
    message: 'Unable to reach the ScamShield AI backend server.',
    details: [],
  }
}

export const apiClient = axios.create({
  baseURL: API_V1_URL,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  },
})

apiClient.interceptors.request.use((config) => {
  const token = getStoredToken()
  if (token) {
    config.headers = config.headers || {}
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error?.response?.status
    const reqUrl = String(error?.config?.url || '')
    const isAuthAttempt = reqUrl.includes('/auth/login') || reqUrl.includes('/auth/register')
    const skipUnauthorizedEvent = Boolean(error?.config?.skipUnauthorizedEvent)

    if (status === 401 && !isAuthAttempt && !skipUnauthorizedEvent && getStoredToken()) {
      window.dispatchEvent(new CustomEvent('scamshield:unauthorized'))
    }
    return Promise.reject(normalizeApiError(error))
  },
)

export const rootApiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 10000,
  headers: {
    Accept: 'application/json',
  },
})
