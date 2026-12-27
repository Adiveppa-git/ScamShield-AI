import { apiClient, rootApiClient } from './apiClient'
import { ENDPOINTS } from './apiConfig'
import { MAX_DASHBOARD_PAGES, MAX_DASHBOARD_PAGE_SIZE } from '../utils/dashboardStats'

export const historyService = {
  async listHistory({ page = 1, limit = 10, detectionType = null, signal } = {}) {
    const params = { page, limit }
    if (detectionType) {
      params.detection_type = detectionType
    }
    const { data } = await apiClient.get(ENDPOINTS.HISTORY.LIST, { params, signal })
    return data
  },

  async getHistoryById(analysisId, { signal } = {}) {
    const { data } = await apiClient.get(ENDPOINTS.HISTORY.DETAIL(analysisId), { signal })
    return data
  },

  /**
   * Fetch authenticated user's history across paginated pages (capped safely at
   * `maxPages * 50` records) so dashboard statistics never rely only on page 1.
   */
  async fetchDashboardHistory({ maxPages = MAX_DASHBOARD_PAGES, signal } = {}) {
    const firstPage = await this.listHistory({
      page: 1,
      limit: MAX_DASHBOARD_PAGE_SIZE,
      signal,
    })

    const allItems = Array.isArray(firstPage?.items) ? [...firstPage.items] : []
    const total = typeof firstPage?.total === 'number' ? firstPage.total : allItems.length
    const totalPages = typeof firstPage?.total_pages === 'number' ? firstPage.total_pages : 0
    const pagesToFetch = Math.min(totalPages, maxPages)

    const BATCH_SIZE = 4
    for (let start = 2; start <= pagesToFetch; start += BATCH_SIZE) {
      const batchPromises = []
      for (let page = start; page < start + BATCH_SIZE && page <= pagesToFetch; page += 1) {
        batchPromises.push(
          this.listHistory({ page, limit: MAX_DASHBOARD_PAGE_SIZE, signal }),
        )
      }
      const batchResults = await Promise.all(batchPromises)
      for (const res of batchResults) {
        if (Array.isArray(res?.items)) {
          allItems.push(...res.items)
        }
      }
    }

    return { items: allItems, total, totalPages }
  },
}

export const healthService = {
  async checkApiHealth() {
    const { data } = await rootApiClient.get(ENDPOINTS.HEALTH)
    return data
  },

  async checkDatabaseHealth() {
    const { data } = await rootApiClient.get(ENDPOINTS.HEALTH_DATABASE)
    return data
  },
}
