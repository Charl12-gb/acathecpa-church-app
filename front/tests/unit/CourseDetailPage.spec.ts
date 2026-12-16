import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import CourseDetailPage from '../../src/views/dashboard/student/CourseDetailPage.vue'
import * as courseApi from '../../src/services/api/course'
import * as enrollmentApi from '../../src/services/api/enrollment'
import * as feedback from '../../src/services/ui/feedback'
import { firstStep, resumeStep } from '../../src/services/course/steps'
import { makeRouter } from './helpers'

vi.mock('../../src/router', () => ({ default: { push: vi.fn() } }))
vi.mock('../../src/services/api/course', () => ({
  getCourseById: vi.fn(),
  getMyCertificateForCourse: vi.fn(),
  getMyCourseEnrollmentProgress: vi.fn(),
  triggerStudentCertificateCheck: vi.fn(),
  enrollInCourse: vi.fn(),
}))
vi.mock('../../src/services/api/enrollment', () => ({
  getEnrollmentRights: vi.fn(),
  unenrollFromCourse: vi.fn(),
}))
vi.mock('../../src/services/ui/feedback', () => ({
  confirmAction: vi.fn(), notifySuccess: vi.fn(), notifyError: vi.fn(),
}))
const api = vi.mocked(courseApi)
const rights = vi.mocked(enrollmentApi)
const ui = vi.mocked(feedback)

// Section 1 : introduction + 2 leçons (texte, vidéo) ; section 2 : introduction + 1 leçon + quiz.
const course = (over: Record<string, unknown> = {}) => ({
  id: 3, title: 'Introduction à la Bible', short_description: null, description: null, image_url: null,
  price: 0, is_free: true, category: 'Théologie', level: 'beginner', status: 'published', objectives: [], prerequisites: [],
  instructor: { id: 9, name: 'Pasteur Agbo', avatar_url: null, professor_profile: null },
  sections: [
    { id: 1, title: 'Ancien Testament', order: 1, text_content: '<p>Présentation</p>', video_url: null, test: null,
      lessons: [
        { id: 11, title: 'La Genèse', type: 'text', duration: null },
        { id: 12, title: "L'Exode", type: 'video', duration: '12 min' },
      ] },
    { id: 2, title: 'Nouveau Testament', order: 2, text_content: '<p>Les Évangiles</p>', video_url: null,
      test: { id: 7, title: 'Quiz final', question_count: 2 },
      lessons: [{ id: 21, title: 'Matthieu', type: 'text', duration: null }] },
  ],
  ...over,
})

const progress = (over: Record<string, unknown> = {}) => ({
  user_id: 5, course_id: 3, enrolled_at: '2026-12-01T10:00:00Z', progress_percentage: 0,
  completed_lessons: [], completed_sections: [], test_attempts: [], test_scores: [], ...over,
})

async function mountPage() {
  const router = await makeRouter(CourseDetailPage, [{ path: '/course/:id', meta: { layout: 'auto' } }], '/course/3')
  const push = vi.spyOn(router, 'push')
  const wrapper = mount(CourseDetailPage, {
    global: { plugins: [router], stubs: { PaymentModal: true, Teleport: true } },
  })
  await flushPromises()
  return { wrapper, push }
}

const button = (wrapper: any, label: string) =>
  wrapper.findAll('button').find((b: any) => b.text().includes(label))

beforeEach(() => {
  localStorage.clear()
  localStorage.setItem('token', 't')
  localStorage.setItem('user', JSON.stringify({ id: 5, name: 'Afi Dossou', role: { name: 'student' } }))
  setActivePinia(createPinia())
  api.getCourseById.mockResolvedValue(course() as any)
  api.getMyCourseEnrollmentProgress.mockResolvedValue(progress() as any)
  api.getMyCertificateForCourse.mockResolvedValue(null)
  rights.getEnrollmentRights.mockResolvedValue({ can_enroll: true, can_unenroll: true })
})

describe('steps (Commencer, Continuer, Revoir)', () => {
  const sections = course().sections as any
  it('starts with the introduction of the first section', () => {
    expect(firstStep(sections)?.key).toBe('s1')
    expect(resumeStep(sections, progress() as any)?.key).toBe('s1')
  })
  it('opens the next section with its introduction', () => {
    expect(resumeStep(sections, progress({ completed_lessons: [11, 12] }) as any)?.key).toBe('s2')
  })
  it('goes to the quiz not passed yet once every lesson is done', () => {
    const p = progress({ completed_lessons: [11, 12, 21], test_attempts: [{ test_id: 7, passed: false }] })
    expect(resumeStep(sections, p as any)?.key).toBe('q2')
  })
  it('handles a course with a single section', () => {
    const single = [{ ...sections[1] }]
    expect(resumeStep(single, progress({ completed_lessons: [21] }) as any)?.key).toBe('q2')
  })
})

describe('CourseDetailPage', () => {
  it('« Continuer le cours » goes to the first quiz not passed', async () => {
    api.getMyCourseEnrollmentProgress.mockResolvedValue(progress({
      progress_percentage: 75, completed_lessons: [11, 12, 21],
      test_attempts: [{ test_id: 7, attempt_number: 1, passed: false, score: 0 }],
    }) as any)
    const { wrapper, push } = await mountPage()
    expect(wrapper.text()).toContain('3 leçons terminées sur 3')
    await button(wrapper, 'Continuer le cours').trigger('click')
    expect(push).toHaveBeenCalledWith('/lesson/3/section/2/quiz')
  })

  it('« Revoir le cours » opens the very first step, even with a certificate', async () => {
    api.getMyCourseEnrollmentProgress.mockResolvedValue(progress({
      progress_percentage: 100, completed_lessons: [11, 12, 21], test_attempts: [{ test_id: 7, passed: true }],
    }) as any)
    api.getMyCertificateForCourse.mockResolvedValue({ id: 1, certificate_url: '/certificates/verify/CERT-1' } as any)
    const { wrapper, push } = await mountPage()
    expect(wrapper.text()).toContain('Voir le certificat')
    await button(wrapper, 'Revoir le cours').trigger('click')
    expect(push).toHaveBeenCalledWith('/lesson/3/section/1')
  })

  it('says « Commencer le cours » before any lesson and agrees « 0 leçon terminée »', async () => {
    const { wrapper, push } = await mountPage()
    expect(wrapper.text()).toContain('0 leçon terminée sur 3')
    await button(wrapper, 'Commencer le cours').trigger('click')
    expect(push).toHaveBeenCalledWith('/lesson/3/section/1')
  })

  it('shows an icon matching each lesson type', async () => {
    const { wrapper } = await mountPage()
    const icons = wrapper.findAll('.cd-lesson-icon').map(i => i.classes())
    expect(icons[0]).toContain('bi-file-text')
    expect(icons[1]).toContain('bi-play-circle')
  })

  it('lets the student leave a free course after a warning', async () => {
    ui.confirmAction.mockResolvedValue(true)
    rights.unenrollFromCourse.mockResolvedValue({ detail: 'Vous êtes désinscrit de cette formation.' })
    const { wrapper } = await mountPage()
    await button(wrapper, 'Se désinscrire').trigger('click')
    await flushPromises()
    expect(ui.confirmAction).toHaveBeenCalledWith(expect.objectContaining({
      title: 'Se désinscrire de cette formation ?', danger: true,
    }))
    expect((ui.confirmAction.mock.calls[0][0] as any).text).toContain('Votre progression sera perdue')
    expect(rights.unenrollFromCourse).toHaveBeenCalledWith(3)
    expect(ui.notifySuccess).toHaveBeenCalledWith('Vous êtes désinscrit de cette formation.')
  })

  it('no longer offers to leave a free course once a quiz has been taken', async () => {
    api.getMyCourseEnrollmentProgress.mockResolvedValue(progress({
      progress_percentage: 75, completed_lessons: [11, 12, 21], can_unenroll: false,
      test_attempts: [{ test_id: 7, attempt_number: 1, passed: false, score: 0 }],
    }) as any)
    const { wrapper } = await mountPage()
    expect(button(wrapper, 'Se désinscrire')).toBeUndefined()
    expect(wrapper.get('.cd-unenroll-note').text()).toBe(
      "Vous avez déjà passé un quiz de cette formation : la désinscription n'est plus possible. Contactez l'académie si besoin.")
  })

  it('sends a student of a paid course to the academy instead', async () => {
    api.getCourseById.mockResolvedValue(course({ is_free: false, price: 15000 }) as any)
    const { wrapper } = await mountPage()
    expect(button(wrapper, 'Se désinscrire')).toBeUndefined()
    expect(wrapper.text()).toContain("Pour vous désinscrire d'une formation payante, contactez l'académie.")
  })

  it('does not offer enrollment to an account without the right to enroll', async () => {
    api.getMyCourseEnrollmentProgress.mockRejectedValue({ response: { status: 404 } })
    rights.getEnrollmentRights.mockResolvedValue({ can_enroll: false, can_unenroll: false })
    const { wrapper } = await mountPage()
    expect(wrapper.text()).toContain("L'inscription est réservée aux comptes étudiants.")
    expect(button(wrapper, "S'inscrire")).toBeUndefined()
  })

  it('shows a clear page for a course that does not exist', async () => {
    api.getCourseById.mockRejectedValue({ isAxiosError: true, response: { status: 404, data: { detail: 'Non trouvé.' } } })
    const { wrapper } = await mountPage()
    expect(wrapper.text()).toContain("Cette formation n'existe pas ou n'est plus disponible.")
    expect(wrapper.text()).not.toContain('Non trouvé')
    expect(wrapper.get('a[href="/browse-courses"]').text()).toContain('Voir le catalogue')
  })

  it("shows the instructor's photo when there is one", async () => {
    api.getCourseById.mockResolvedValue(course({
      instructor: { id: 9, name: 'Pasteur Agbo', avatar_url: '/media/avatars/agbo.jpg', professor_profile: null },
    }) as any)
    const { wrapper } = await mountPage()
    const photos = wrapper.findAll('img.cd-avatar-photo')
    expect(photos).toHaveLength(2)
    expect(photos[0].attributes('alt')).toBe('Photo de Pasteur Agbo')
    expect(wrapper.find('.cd-teacher-avatar:not(img)').exists()).toBe(false)
  })
})
