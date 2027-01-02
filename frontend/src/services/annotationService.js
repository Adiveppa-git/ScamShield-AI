import { apiClient } from './apiClient'
import { ENDPOINTS } from './apiConfig'

export const annotationService = {
  async getProfile() {
    const { data } = await apiClient.get(ENDPOINTS.ANNOTATIONS.ME)
    return data
  },
  async getTaxonomy() {
    const { data } = await apiClient.get(ENDPOINTS.ANNOTATIONS.TAXONOMY)
    return data
  },
  async getOverview() {
    const { data } = await apiClient.get(ENDPOINTS.ANNOTATIONS.OVERVIEW)
    return data
  },
  async listTasks({ page = 1, pageSize = 20, personalStatus = null, batchId = null, recordId = null } = {}) {
    const params = { page, page_size: pageSize }
    if (personalStatus) params.personal_status = personalStatus
    if (batchId) params.batch_id = batchId
    if (recordId && String(recordId).trim()) params.record_id = String(recordId).trim()
    const { data } = await apiClient.get(ENDPOINTS.ANNOTATIONS.TASKS, { params })
    return data
  },
  async getTaskDetail(recordId) {
    const { data } = await apiClient.get(ENDPOINTS.ANNOTATIONS.TASK_DETAIL(recordId))
    return data
  },
  async submitAnnotation(recordId, payload) {
    const { data } = await apiClient.post(ENDPOINTS.ANNOTATIONS.SUBMIT(recordId), payload)
    return data
  },
  async submitAdjudication(recordId, payload) {
    const { data } = await apiClient.post(ENDPOINTS.ANNOTATIONS.ADJUDICATE(recordId), payload)
    return data
  },
  async getQuality() {
    const { data } = await apiClient.get(ENDPOINTS.ANNOTATIONS.QUALITY)
    return data
  },
  async exportTrainingDataset() {
    const { data } = await apiClient.post(ENDPOINTS.ANNOTATIONS.EXPORT)
    return data
  },
}
