import { describe, it, expect, vi } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import CourseStudentsPage from '../../src/views/dashboard/professor/CourseStudentsPage.vue'
import * as api from '../../src/services/api/course'
import * as enrollmentApi from '../../src/services/api/enrollment'
import * as feedback from '../../src/services/ui/feedback'
import { makeRouter } from './helpers'

vi.mock('../../src/services/api/course', () => ({ getCourseById: vi.fn(), getCourseStudents: vi.fn() }))
vi.mock('../../src/services/api/enrollment', () => ({ grantExtraAttempt: vi.fn() }))
vi.mock('../../src/services/ui/feedback', () => ({
  confirmAction: vi.fn(), notifySuccess: vi.fn(), notifyError: vi.fn(),
}))
const mocked = vi.mocked(api)
const grant = vi.mocked(enrollmentApi.grantExtraAttempt)
const ui = vi.mocked(feedback)

const quiz = (best: number | null, attempts: number, passed: boolean, extra: Record<string, unknown> = {}) =>
  [{ test_id: 7, title: 'Quiz TVA', attempts, best_score: best, passed, attempt_details: [], ...extra }]

const rows = [
  { user_id: 1, name: 'Awa Koné', email: 'awa@test', enrolled_at: '2026-10-01T10:00:00Z', progress_percentage: 100,
    completed_lessons: 3, completed_at: '2026-10-10T10:00:00Z', is_finished: true, last_activity: '2026-10-10T10:00:00Z',
    quizzes: quiz(100, 2, true), certificate_code: 'CERT-AAAA000001' },
  { user_id: 2, name: 'Koffi Mensah', email: 'koffi@test', enrolled_at: '2026-10-05T10:00:00Z', progress_percentage: 33.3,
    completed_lessons: 1, completed_at: null, is_finished: false, last_activity: '2026-10-16T10:00:00Z',
    quizzes: quiz(0, 1, false, {
      attempts_allowed: 1, can_grant_attempt: true,
      attempt_details: [{ attempt_number: 1, score: 0, passed: false, points_earned: 0, points_possible: 2,
        attempted_at: '2026-10-16T10:00:00Z', timed_out: true,
        open_answers: [{ question_id: 9, question_text: 'Définissez la TVA.', answer: 'Un impôt sur la consommation.' }] }],
    }),
    certificate_code: null },
  { user_id: 3, name: 'Yao Adjo', email: 'yao@test', enrolled_at: '2026-10-15T10:00:00Z', progress_percentage: 0,
    completed_lessons: 0, completed_at: null, is_finished: false, last_activity: '2026-10-15T10:00:00Z',
    quizzes: quiz(null, 0, false), certificate_code: null },
  // 100 % sans certificat : « Terminé », certificat pas encore demandé.
  { user_id: 4, name: 'Sèna Houngbo', email: 'sena@test', enrolled_at: '2026-10-02T10:00:00Z', progress_percentage: 100,
    completed_lessons: 3, completed_at: null, is_finished: true, last_activity: '2026-10-12T10:00:00Z',
    quizzes: quiz(100, 1, true), certificate_code: null },
]

async function mountPage() {
  mocked.getCourseById.mockResolvedValue({ id: 4, title: 'Fiscalité' } as any)
  mocked.getCourseStudents.mockResolvedValue(rows as any)
  const router = await makeRouter(CourseStudentsPage, [{ path: '/manage-courses/:id/students' }], '/manage-courses/4/students')
  const wrapper = mount(CourseStudentsPage, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

const names = (wrapper: Awaited<ReturnType<typeof mountPage>>) =>
  wrapper.findAll('tbody tr.student-row').map(r => r.find('.fw-semibold').text())

describe('CourseStudentsPage', () => {
  it('summarises the class and lists each student', async () => {
    const wrapper = await mountPage()
    expect(mocked.getCourseStudents).toHaveBeenCalledWith(4)
    expect(wrapper.find('h2').text()).toBe('Étudiants · Fiscalité')
    const tiles = wrapper.findAll('.row .card-body').map(t => t.text())
    expect(tiles).toEqual(['Inscrits4', 'Progression moyenne58 %', 'Ont terminé2', 'Certificats1'])
    expect(wrapper.findAll('th').map(th => th.text())).toContain('Quiz TVA')

    const [awa, koffi, yao, sena] = wrapper.findAll('tbody tr.student-row')
    expect(awa.text()).toContain('100 % (2 essais)')
    expect(awa.text()).toContain('Certificat obtenu')
    expect(awa.text()).toContain('CERT-AAAA000001')
    expect(koffi.text()).toContain('0 % (1 essai)')
    expect(yao.text()).toContain('—')
    expect(sena.text()).toContain('Terminé')
    expect(sena.text()).toContain('Certificat pas encore demandé')
  })

  it('filters by state and by name', async () => {
    const wrapper = await mountPage()
    await wrapper.get('#student-filter').setValue('in_progress')
    expect(names(wrapper)).toEqual(['Koffi Mensah'])

    // « Terminé » dès 100 %, certificat ou non.
    await wrapper.get('#student-filter').setValue('completed')
    expect(names(wrapper)).toEqual(['Awa Koné', 'Sèna Houngbo'])

    await wrapper.get('#student-filter').setValue('all')
    await wrapper.get('#student-search').setValue('yao')
    expect(names(wrapper)).toEqual(['Yao Adjo'])
  })

  it('shows the attempts with the open answers', async () => {
    const wrapper = await mountPage()
    const koffi = wrapper.findAll('tbody tr.student-row')[1]
    await koffi.get('button.detail-toggle').trigger('click')
    const detail = wrapper.get('.attempts-row').text()
    expect(detail).toContain('Tentative n° 1')
    expect(detail).toContain('0 % (0/2 points)')
    expect(detail).toContain('Temps écoulé')
    expect(detail).toContain('Définissez la TVA.')
    expect(detail).toContain('Un impôt sur la consommation.')
  })

  it('grants one more attempt after confirmation', async () => {
    ui.confirmAction.mockResolvedValue(true)
    grant.mockResolvedValue({ detail: 'Une tentative de plus a été accordée à Koffi Mensah.', attempts_allowed: 2 })
    const wrapper = await mountPage()
    const buttons = wrapper.findAll('.grant-btn')
    expect(buttons).toHaveLength(1)
    expect(buttons[0].text()).toBe('Accorder une tentative')

    await buttons[0].trigger('click')
    await flushPromises()
    expect(grant).toHaveBeenCalledWith(4, 7, 2)
    expect(ui.notifySuccess).toHaveBeenCalledWith('Une tentative de plus a été accordée à Koffi Mensah.')
    expect(mocked.getCourseStudents).toHaveBeenCalledTimes(2)
  })
})
