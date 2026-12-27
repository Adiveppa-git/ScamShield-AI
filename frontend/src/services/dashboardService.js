import { apiClient } from './apiClient'
import { ENDPOINTS } from './apiConfig'

export const dashboardService = {
  async getSummary({ signal } = {}) {
    const { data } = await apiClient.get(ENDPOINTS.DASHBOARD.SUMMARY, { signal })
    return data
  },

  async getRecent({ limit = 5, signal } = {}) {
    const { data } = await apiClient.get(ENDPOINTS.DASHBOARD.RECENT, {
      params: { limit },
      signal,
    })
    return data
  },
}
