import { apiClient } from './apiClient'
import { ENDPOINTS } from './apiConfig'

export const authService = {
  async register({ name, email, password }) {
    const { data } = await apiClient.post(ENDPOINTS.AUTH.REGISTER, { name, email, password })
    return data
  },

  async login({ email, password }) {
    const { data } = await apiClient.post(ENDPOINTS.AUTH.LOGIN, { email, password })
    return data
  },

  async getCurrentUser(config = {}) {
    const { data } = await apiClient.get(ENDPOINTS.AUTH.ME, config)
    return data
  },

  async updateProfile({ name }) {
    const { data } = await apiClient.patch(ENDPOINTS.AUTH.ME, { name })
    return data
  },
}
