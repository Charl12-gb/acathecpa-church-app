// 25d : session expirée. Une page publique reste affichée (en visiteur) ; une page
// privée renvoie à la connexion, avec le message et le retour à la page demandée.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { createPinia, setActivePinia } from 'pinia'

const nav = vi.hoisted(() => ({
  push: vi.fn(),
  current: { value: { fullPath: '/browse-courses', matched: [{ meta: {} }] as any[] } },
}))
vi.mock('../../src/router', () => ({ default: { push: nav.push, currentRoute: nav.current } }))
const notifyInfo = vi.hoisted(() => vi.fn())
vi.mock('../../src/services/ui/feedback', () => ({ notifyInfo, notifySuccess: vi.fn(), notifyError: vi.fn() }))

import apiClient from '../../src/services/api/index'
import { useAuthStore } from '../../src/stores/auth'

// Faux serveur : refuse tout jeton (expiré), répond normalement à un visiteur.
const seenAuth: Array<string | undefined> = []
apiClient.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
  const auth = config.headers?.Authorization as string | undefined
  seenAuth.push(auth)
  if (auth) {
    throw new AxiosError('expired', 'ERR_BAD_REQUEST', config, null, {
      status: 401, statusText: 'Unauthorized', data: {}, headers: {}, config,
    } as any)
  }
  return { data: { courses: 10 }, status: 200, statusText: 'OK', headers: {}, config }
}

const startExpiredSession = () => {
  localStorage.setItem('token', 'expired-access')
  localStorage.setItem('refreshToken', 'expired-refresh')
  localStorage.setItem('user', JSON.stringify({ id: 5, name: 'Awa', role: { name: 'student' } }))
  setActivePinia(createPinia())
  return useAuthStore()
}

beforeEach(() => {
  localStorage.clear()
  seenAuth.length = 0
  nav.push.mockClear()
  notifyInfo.mockClear()
  vi.spyOn(axios, 'post').mockRejectedValue(new Error('refresh expired'))
})

describe('session expirée', () => {
  it('sur une page publique : la page reste affichée, en visiteur, avec un message', async () => {
    nav.current.value = { fullPath: '/browse-courses', matched: [{ meta: {} }] }
    const store = startExpiredSession()
    expect(store.isAuthenticated).toBe(true)

    const resp = await apiClient.get('/courses/')

    expect(resp.data).toEqual({ courses: 10 })
    expect(seenAuth).toEqual(['Bearer expired-access', undefined])
    expect(nav.push).not.toHaveBeenCalled()
    expect(notifyInfo).toHaveBeenCalledWith(expect.stringContaining('session a expiré'))
    expect(store.isAuthenticated).toBe(false)
    expect(localStorage.getItem('refreshToken')).toBeNull()
  })

  it('sur une page privée : retour à la connexion avec le message et la page demandée', async () => {
    nav.current.value = { fullPath: '/my-courses', matched: [{ meta: { requiresAuth: true } }] }
    startExpiredSession()

    await expect(apiClient.get('/student-dashboard/stats')).rejects.toBeTruthy()

    expect(nav.push).toHaveBeenCalledWith({ name: 'login', query: { sessionExpired: '1', redirect: '/my-courses' } })
    expect(localStorage.getItem('token')).toBeNull()
  })

  it('la déconnexion oublie aussi le jeton de renouvellement', () => {
    const store = startExpiredSession()
    store.logout()
    expect(localStorage.getItem('refreshToken')).toBeNull()
    expect(nav.push).toHaveBeenCalledWith('/login')
  })
})
