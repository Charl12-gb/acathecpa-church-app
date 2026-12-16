import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises, RouterLinkStub } from '@vue/test-utils'
import LiveListe from '../../src/views/dashboard/professor/LiveListe.vue'
import * as liveApi from '../../src/services/api/liveSession'
import * as feedback from '../../src/services/ui/feedback'

vi.mock('../../src/services/api/liveSession', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../src/services/api/liveSession')>()),
  getManagedLiveSessions: vi.fn(),
  deleteLiveSession: vi.fn(),
  rescheduleLiveSession: vi.fn(),
  updateLiveSessionStatus: vi.fn(),
}))
vi.mock('../../src/services/ui/feedback', () => ({
  confirmAction: vi.fn(async () => true),
  notifyError: vi.fn(),
  notifySuccess: vi.fn(),
  notifyInfo: vi.fn(),
}))
const auth = { isAdmin: false }
vi.mock('../../src/stores/auth', () => ({
  useAuthStore: () => ({ hasMinRole: () => auth.isAdmin }),
}))

const api = vi.mocked(liveApi)
const ui = vi.mocked(feedback)

const session = (id: number, extra: Record<string, unknown> = {}) => ({
  id, title: `Session ${id}`, status: 'scheduled', scheduled_for: '2030-10-20T10:00:00Z', duration_minutes: 60,
  host_id: 2, host: { name: 'Aminata Diallo' }, course_id: 4, course_title: 'Herméneutique', open_to_all: false, ...extra,
})
const page = (results: any[], count: number, counts = { all: count, scheduled: count, live: 0, ended: 0 }) =>
  ({ results, count, counts }) as any

const mountList = async () => {
  const wrapper = mount(LiveListe, { global: { stubs: { RouterLink: RouterLinkStub, Teleport: true } } })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  auth.isAdmin = false
  ui.confirmAction.mockResolvedValue(true)
})

describe('Professor LiveListe', () => {
  it('lists the managed sessions with their course, and loads more on demand', async () => {
    const first = Array.from({ length: 20 }, (_, i) => session(i + 1))
    api.getManagedLiveSessions
      .mockResolvedValueOnce(page(first, 23))
      .mockResolvedValueOnce(page([session(21), session(22, { open_to_all: true, course_id: null, course_title: null })], 23))
    const wrapper = await mountList()

    expect(api.getManagedLiveSessions).toHaveBeenCalledWith({ status: undefined, skip: 0, limit: 20 })
    expect(wrapper.find('h1').text()).toBe('Sessions en direct')
    expect(wrapper.findAll('.session-card')).toHaveLength(20)
    expect(wrapper.find('.meta-course').text()).toBe('Herméneutique')
    expect(wrapper.find('.stat-value').text()).toBe('23')
    // A trainer can reach the sessions he attends as a participant.
    expect(wrapper.findComponent(RouterLinkStub).props('to')).toBe('/my-live-sessions')

    const more = wrapper.findAll('button').find(b => b.text().startsWith('Afficher plus'))!
    expect(more.text()).toBe('Afficher plus (20 sur 23)')
    await more.trigger('click')
    await flushPromises()
    expect(api.getManagedLiveSessions).toHaveBeenLastCalledWith({ status: undefined, skip: 20, limit: 20 })
    expect(wrapper.findAll('.session-card')).toHaveLength(22)
    expect(wrapper.findAll('.meta-course').at(-1)!.text()).toBe('Ouverte à tous')
  })

  it('filters by status on the server', async () => {
    api.getManagedLiveSessions.mockResolvedValue(page([session(1)], 1, { all: 3, scheduled: 1, live: 0, ended: 2 }))
    const wrapper = await mountList()
    await wrapper.findAll('.filter-tab').find(t => t.text().startsWith('Terminées'))!.trigger('click')
    await flushPromises()
    expect(api.getManagedLiveSessions).toHaveBeenLastCalledWith({ status: 'ended', skip: 0, limit: 20 })
  })

  it('tells the trainer when the students could not be warned of a cancellation', async () => {
    api.getManagedLiveSessions.mockResolvedValue(page([session(1)], 1))
    api.deleteLiveSession.mockResolvedValue({ ...session(1), notification: { sent: 0, failed: true } } as any)
    const wrapper = await mountList()
    await wrapper.get('button[aria-label="Supprimer la session"]').trigger('click')
    await flushPromises()
    expect(ui.confirmAction.mock.calls[0][0].text).toContain('prévenus de l’annulation par email')
    expect(ui.notifyError).toHaveBeenCalledWith(
      'La session est supprimée, mais les étudiants n’ont pas pu être prévenus par email.')
  })

  it('checks the duration in the « Reprogrammer » window', async () => {
    api.getManagedLiveSessions.mockResolvedValue(page([session(1, { status: 'ended' })], 1))
    const wrapper = await mountList()
    await wrapper.findAll('button').find(b => b.text().includes('Reprogrammer'))!.trigger('click')
    await flushPromises()
    const date = new Date(Date.now() + 2 * 86_400_000)
    await wrapper.get('#reschedule-date').setValue(date.toISOString().slice(0, 10))
    await wrapper.get('#reschedule-time').setValue('10:00')
    await wrapper.get('#reschedule-duration').setValue(500)
    await wrapper.findAll('.modal-footer-custom button').at(-1)!.trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('La durée doit être comprise entre 15 et 480 minutes.')
    expect(api.rescheduleLiveSession).not.toHaveBeenCalled()
    // Corrected: the error goes away.
    await wrapper.get('#reschedule-duration').setValue(90)
    expect(wrapper.text()).not.toContain('La durée doit être comprise')
  })
})
