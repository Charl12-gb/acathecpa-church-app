import { defineStore } from 'pinia'
import { ref } from 'vue'
import apiClient from '../services/api'

export interface Content {
  id: number
  title: string
  description: string
  content: string
  type: 'article' | 'podcast'
  format?: 'audio' | 'video' | 'text' | 'pdf'
  mediaUrl?: string
  isPremium: boolean
  // Names actually sent by the API (snake_case).
  content_body?: string | null
  media_url?: string | null
  is_premium?: boolean
  price?: number | null
  author: {
    id: number
    name: string
  }
  status: 'draft' | 'published'
  tags: string[]
  created_at: string
  updated_at: string
}

export const useContentStore = defineStore('content', () => {
  const loading = ref(false)
  const error = ref('')
  const currentContent = ref<Content | null>(null)
  const userContents = ref<Content[]>([])

  // Get content list
  const getContents = async (type?: 'article' | 'podcast') => {
    loading.value = true
    error.value = ''
    
    try {
      const response = await apiClient.get(`/contents/${type ? `?type=${type}` : ''}`)
      return response.data
    } catch (err: any) {
      error.value = err.message || 'Failed to load contents'
      throw error.value
    } finally {
      loading.value = false
    }
  }

  // Get single content
  const getContent = async (contentId: number) => {
    loading.value = true
    error.value = ''
    
    try {
      const response = await apiClient.get(`/contents/${contentId}`)
      currentContent.value = response.data
      return response.data
    } catch (err: any) {
      error.value = err.message || 'Failed to load content'
      throw error.value
    } finally {
      loading.value = false
    }
  }

  // Create (no id) or update (id) a content. `payload` uses the API field names.
  const saveContent = async (payload: Record<string, unknown>, contentId?: number) => {
    loading.value = true
    error.value = ''
    
    try {
      const response = contentId
        ? await apiClient.put(`/contents/${contentId}`, payload)
        : await apiClient.post('/contents/', payload)
      return response.data
    } catch (err: any) {
      error.value = err.message || 'Failed to save content'
      // The original error is rethrown: pages explain it with getApiErrorMessage.
      throw err
    } finally {
      loading.value = false
    }
  }

  // Delete content
  const deleteContent = async (contentId: number) => {
    loading.value = true
    error.value = ''
    
    try {
      await apiClient.delete(`/contents/${contentId}`)
    } catch (err: any) {
      error.value = err.message || 'Failed to delete content'
      // The original error is rethrown: pages explain it with getApiErrorMessage.
      throw err
    } finally {
      loading.value = false
    }
  }

  // Get user's contents
  const getUserContents = async () => {
    loading.value = true
    error.value = ''
    
    try {
      const response = await apiClient.get('/contents/user')
      userContents.value = response.data
      return response.data
    } catch (err: any) {
      error.value = err.message || 'Failed to load user contents'
      throw error.value
    } finally {
      loading.value = false
    }
  }

  // Publish content
  const publishContent = async (contentId: number) => {
    loading.value = true
    error.value = ''
    
    try {
      const response = await apiClient.post(`/contents/${contentId}/publish`)
      return response.data
    } catch (err: any) {
      error.value = err.message || 'Failed to publish content'
      // The original error is rethrown: pages explain it with getApiErrorMessage.
      throw err
    } finally {
      loading.value = false
    }
  }

  return {
    loading,
    error,
    currentContent,
    userContents,
    getContents,
    getContent,
    saveContent,
    deleteContent,
    getUserContents,
    publishContent
  }
})