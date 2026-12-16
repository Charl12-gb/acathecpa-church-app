import { describe, it, expect, vi, beforeEach } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import {
  durationError,
  liveSessionCourseLabel,
  linkCopiedMessage,
  notificationFeedback,
} from '../../src/services/api/liveSession'

const http = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }))
vi.mock('../../src/services/api', () => ({ default: http }))

import { useVideoConferenceStore } from '../../src/stores/videoConference'

describe('live session helpers', () => {
  it('words the result of the emails', () => {
    expect(notificationFeedback('scheduled', { sent: 3, failed: false }).message)
      .toBe('Session programmée : 3 étudiants prévenus par email.')
    expect(notificationFeedback('moved', { sent: 1, failed: false }).message)
      .toBe('Session déplacée : 1 étudiant prévenu par email.')
    expect(notificationFeedback('updated', null)).toEqual({ ok: true, message: 'Session mise à jour.' })
    // Date changée deux fois en moins de 10 minutes : pas de nouvel email.
    expect(notificationFeedback('moved', { sent: 0, failed: false, throttled: true })).toEqual({
      ok: true,
      message: 'Session mise à jour. Les étudiants ont déjà été prévenus il y a moins de 10 minutes : pas de nouvel email.',
    })
    expect(notificationFeedback('deleted', { sent: 0, failed: true })).toEqual({
      ok: false, message: 'La session est supprimée, mais les étudiants n’ont pas pu être prévenus par email.',
    })
  })

  it('checks the duration like the API', () => {
    expect(durationError(null)).toBe('')
    expect(durationError('')).toBe('')
    expect(durationError(15)).toBe('')
    expect(durationError(480)).toBe('')
    expect(durationError(10)).toBe('La durée doit être comprise entre 15 et 480 minutes.')
    expect(durationError(481)).not.toBe('')
  })

  it('names the course, or « Ouverte à tous »', () => {
    expect(liveSessionCourseLabel({ open_to_all: true, course_title: null })).toBe('Ouverte à tous')
    expect(liveSessionCourseLabel({ open_to_all: false, course_title: 'Herméneutique' })).toBe('Herméneutique')
    expect(linkCopiedMessage({ open_to_all: true })).toContain('toute personne connectée')
  })
})

describe('videoConference store: end of the session', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    http.get.mockReset()
    http.post.mockReset()
    http.post.mockResolvedValue({ data: { url: 'https://8x8.test/app/room-1', jwt: null } })
  })

  it('leaves the meeting with a message when the host ended the session', async () => {
    const store = useVideoConferenceStore()
    await store.joinMeeting(12, 'Awa Koné')
    expect(store.activeMeetingUrl).toContain('https://8x8.test/app/room-1')

    http.get.mockResolvedValueOnce({ data: { id: 12, status: 'live' } })
    await store.checkSessionEnded()
    expect(store.activeMeetingUrl).not.toBe('')

    // A network failure is not the end of the session.
    http.get.mockRejectedValueOnce(Object.assign(new Error('Network Error'), { response: undefined }))
    await store.checkSessionEnded()
    expect(store.activeMeetingUrl).not.toBe('')

    http.get.mockResolvedValueOnce({ data: { id: 12, status: 'ended' } })
    await store.checkSessionEnded()
    expect(store.activeMeetingUrl).toBe('')
    expect(store.endedMessage).toBe('La session est terminée.')
    expect(http.post).toHaveBeenLastCalledWith('/live-sessions/12/leave')
  })

  it('treats a deleted session as ended', async () => {
    const store = useVideoConferenceStore()
    await store.joinMeeting(12, 'Awa Koné')
    http.get.mockRejectedValueOnce(Object.assign(new Error('Not found'), { response: { status: 404 } }))
    await store.checkSessionEnded()
    expect(store.activeMeetingUrl).toBe('')
    expect(store.endedMessage).toBe('La session est terminée.')
  })
})
