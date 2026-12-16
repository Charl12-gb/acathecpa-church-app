import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, enableAutoUnmount } from '@vue/test-utils'
import { reactive } from 'vue'
import LiveSessionsPage from '../../src/views/dashboard/student/LiveSessionsPage.vue'
import * as liveApi from '../../src/services/api/liveSession'

const videoStore = reactive({
  activeMeetingUrl: '' as string,
  error: '',
  endedMessage: '',
  joinMeeting: vi.fn(async () => { videoStore.activeMeetingUrl = 'https://8x8.test/app/live-session-1' }),
  leaveMeeting: vi.fn(async () => { videoStore.activeMeetingUrl = '' }),
})

vi.mock('../../src/services/api/liveSession', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../src/services/api/liveSession')>()),
  getAllLiveSessions: vi.fn(),
}))
vi.mock('../../src/stores/videoConference', () => ({ useVideoConferenceStore: () => videoStore }))
vi.mock('../../src/stores/auth', () => ({ useAuthStore: () => ({ user: { name: 'Awa Koné' } }) }))
vi.mock('vue-router', async (importOriginal) => ({
  ...(await importOriginal<typeof import('vue-router')>()),
  useRoute: () => ({ query: {} }),
}))

const mocked = vi.mocked(liveApi)
// Each page listens to the document (visibility): unmount it after each test.
enableAutoUnmount(afterEach)

const session = (id: number, status: string, scheduled_for: string, extra: Record<string, unknown> = {}) => ({
  id, title: `Session ${id}`, status, scheduled_for, duration_minutes: 60, host_id: 2, host: { name: 'Prof. Diallo' }, ...extra,
})

const titlesOf = (wrapper: ReturnType<typeof mount>, group: string) =>
  wrapper.findAll(`.group-${group} .fw-semibold`).map(e => e.text())

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-10-17T10:30:00Z'))
})
afterEach(() => vi.useRealTimers())

describe('Student LiveSessionsPage', () => {
  it('classifies sessions as live, upcoming or past and lets the student join a live one', async () => {
    mocked.getAllLiveSessions.mockResolvedValue([
      session(3, 'ended', '2026-10-01T10:00:00Z'),
      session(2, 'scheduled', '2026-10-20T10:00:00Z'),
      session(1, 'live', '2026-10-17T10:00:00Z', { actual_started_at: '2026-10-17T10:02:00Z' }),
      // Forgotten « live » for two weeks, and a scheduled session that never took place.
      session(4, 'live', '2026-10-01T16:03:00Z', { actual_started_at: '2026-10-01T16:05:00Z' }),
      session(5, 'scheduled', '2026-10-10T10:00:00Z'),
    ] as any)
    const wrapper = mount(LiveSessionsPage)
    await flushPromises()

    expect(titlesOf(wrapper, 'live')).toEqual(['Session 1 En direct'])
    expect(titlesOf(wrapper, 'upcoming')).toEqual(['Session 2'])
    // Most recent first.
    expect(titlesOf(wrapper, 'past')).toEqual(['Session 5 Non tenue', 'Session 4 Terminée', 'Session 3 Terminée'])
    expect(wrapper.find('.group-live h5').text()).toBe('En cours')
    expect(wrapper.find('.group-upcoming h5').text()).toBe('À venir')
    expect(wrapper.find('.group-past h5').text()).toBe('Passées')
    // Only the session in progress can be joined.
    expect(wrapper.findAll('button.btn-primary')).toHaveLength(1)

    await wrapper.get('button.btn-primary').trigger('click')
    await flushPromises()
    expect(videoStore.joinMeeting).toHaveBeenCalledWith(1, 'Awa Koné')
    expect(wrapper.get('iframe').attributes('src')).toBe('https://8x8.test/app/live-session-1')

    await wrapper.get('button.btn-outline-danger').trigger('click')
    await flushPromises()
    expect(videoStore.leaveMeeting).toHaveBeenCalled()
    expect(wrapper.find('iframe').exists()).toBe(false)
  })

  it('shows a neutral message when the video conference is unavailable', async () => {
    mocked.getAllLiveSessions.mockResolvedValue([
      session(1, 'live', '2026-10-17T10:00:00Z'),
    ] as any)
    const unavailable = Object.assign(new Error('Request failed with status code 503'), {
      isAxiosError: true,
      response: { status: 503, data: { detail: "La visioconférence n'est pas configurée. Veuillez définir JITSI_APP_ID." } },
    })
    videoStore.joinMeeting.mockRejectedValueOnce(unavailable)
    const wrapper = mount(LiveSessionsPage)
    await flushPromises()
    await wrapper.get('button.btn-primary').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Session indisponible pour le moment, contactez le formateur.')
    expect(wrapper.text()).not.toContain('JITSI')
  })

  it('explains when there is no session', async () => {
    mocked.getAllLiveSessions.mockResolvedValue([])
    const wrapper = mount(LiveSessionsPage)
    await flushPromises()
    expect(wrapper.text()).toContain('Aucune session en direct pour le moment.')
  })

  it('shows the course of each session, or « Ouverte à tous »', async () => {
    mocked.getAllLiveSessions.mockResolvedValue([
      session(1, 'scheduled', '2026-10-20T10:00:00Z', { course_id: 4, course_title: 'Introduction à la missiologie' }),
      session(2, 'scheduled', '2026-10-21T10:00:00Z', { course_id: null, course_title: null, open_to_all: true }),
    ] as any)
    const wrapper = mount(LiveSessionsPage)
    await flushPromises()
    expect(wrapper.findAll('.session-course').map(e => e.text()))
      .toEqual(['Introduction à la missiologie', 'Ouverte à tous'])
  })

  it('refreshes by itself every minute and when the page is shown again', async () => {
    vi.useRealTimers()
    vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval', 'setTimeout', 'clearTimeout'] })
    vi.setSystemTime(new Date('2026-10-17T10:30:00Z'))
    mocked.getAllLiveSessions.mockReset()
    mocked.getAllLiveSessions.mockResolvedValueOnce([session(1, 'scheduled', '2026-10-17T10:31:30Z')] as any)
    const wrapper = mount(LiveSessionsPage)
    await flushPromises()
    expect(wrapper.find('.group-upcoming').exists()).toBe(true)
    expect(mocked.getAllLiveSessions).toHaveBeenCalledTimes(1)

    // The trainer starts the session: the next refresh shows « Rejoindre ».
    mocked.getAllLiveSessions.mockResolvedValue([
      session(1, 'live', '2026-10-17T10:31:30Z', { actual_started_at: '2026-10-17T10:31:00Z' }),
    ] as any)
    await vi.advanceTimersByTimeAsync(60_000)
    await flushPromises()
    expect(mocked.getAllLiveSessions).toHaveBeenCalledTimes(2)
    expect(wrapper.find('.group-live button.btn-primary').text()).toContain('Rejoindre')

    // Hidden page: no refresh.
    Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' })
    await vi.advanceTimersByTimeAsync(60_000)
    expect(mocked.getAllLiveSessions).toHaveBeenCalledTimes(2)
    // Back on the page: refreshed at once.
    Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'visible' })
    document.dispatchEvent(new Event('visibilitychange'))
    await flushPromises()
    expect(mocked.getAllLiveSessions).toHaveBeenCalledTimes(3)
  })

  it('loads older sessions on demand', async () => {
    const page = Array.from({ length: 50 }, (_, i) => session(100 + i, 'ended', '2026-09-01T10:00:00Z'))
    mocked.getAllLiveSessions.mockReset()
    mocked.getAllLiveSessions.mockResolvedValueOnce(page as any).mockResolvedValueOnce([session(7, 'ended', '2026-08-01T10:00:00Z')] as any)
    const wrapper = mount(LiveSessionsPage)
    await flushPromises()
    const more = wrapper.findAll('button').find(b => b.text().includes('Afficher les sessions plus anciennes'))!
    await more.trigger('click')
    await flushPromises()
    expect(mocked.getAllLiveSessions).toHaveBeenLastCalledWith({ skip: 50, limit: 50 })
    expect(wrapper.findAll('.group-past .session-item')).toHaveLength(51)
    expect(wrapper.text()).not.toContain('Afficher les sessions plus anciennes')
  })

  it('tells the participant when the trainer ended the session', async () => {
    mocked.getAllLiveSessions.mockResolvedValue([session(1, 'live', '2026-10-17T10:00:00Z')] as any)
    const wrapper = mount(LiveSessionsPage)
    await flushPromises()
    await wrapper.get('button.btn-primary').trigger('click')
    await flushPromises()
    expect(wrapper.find('iframe').exists()).toBe(true)

    // The store noticed the end (periodic check) and left the meeting.
    videoStore.activeMeetingUrl = ''
    videoStore.endedMessage = 'La session est terminée.'
    await flushPromises()
    expect(wrapper.find('iframe').exists()).toBe(false)
    expect(wrapper.text()).toContain('La session est terminée.')
    wrapper.unmount()
    expect(videoStore.endedMessage).toBe('')
  })
})
