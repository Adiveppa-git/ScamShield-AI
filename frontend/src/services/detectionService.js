import { apiClient } from './apiClient'
import { ENDPOINTS } from './apiConfig'

export const detectionService = {
  async detectEmail({ subject = '', body = '' }) {
    const { data } = await apiClient.post(ENDPOINTS.DETECT.EMAIL, { subject, body })
    return data
  },

  async detectMessage({ text, channel = null }) {
    const payload = channel ? { text, channel } : { text }
    const { data } = await apiClient.post(ENDPOINTS.DETECT.MESSAGE, payload)
    return data
  },

  async detectURL({ url }) {
    const { data } = await apiClient.post(ENDPOINTS.DETECT.URL, { url })
    return data
  },

  // Backward-compatible alias matching Task 7.1 signature
  async detectUrl({ url }) {
    return this.detectURL({ url })
  },
}
