import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { defineComponent } from 'vue'
import { createRouter, createMemoryHistory } from 'vue-router'
import CoursesPage from '../../src/views/dashboard/student/CoursesPage.vue'
import * as enrollmentApi from '../../src/services/api/enrollment'
import * as courseApi from '../../src/services/api/course'
import * as certificatesApi from '../../src/services/api/certificates'

vi.mock('../../src/services/api/enrollment', () => ({ getMyEnrolledCoursesWithActivity: vi.fn() }))
vi.mock('../../src/services/api/course', () => ({ triggerStudentCertificateCheck: vi.fn() }))
vi.mock('../../src/services/api/certificates', () => ({ getCertificatePdf: vi.fn() }))
vi.mock('../../src/services/ui/feedback', () => ({ notifyError: vi.fn(), notifySuccess: vi.fn() }))
const enrollments = vi.mocked(enrollmentApi)
const courses = vi.mocked(courseApi)
const certificates = vi.mocked(certificatesApi)

const Stub = defineComponent({ template: '<div />' })

const course = (id: number, title: string, enrollment: Record<string, unknown>, over: Record<string, unknown> = {}) => ({
  id, title, short_description: null, description: null, status: 'draft', image_url: null,
  instructor: { id: 9, name: 'Koffi Agbo', avatar_url: null },
  enrollment: { enrolled_at: '2026-12-01T09:00:00Z', last_activity_at: null, progress_percentage: 0,
    completed_at: null, certificate_id: null, ...enrollment },
  ...over,
})

async function mountPage() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/my-courses', component: CoursesPage },
      { path: '/course/:id', name: 'course-detail', component: Stub },
      { path: '/:rest(.*)*', component: Stub },
    ],
  })
  router.push('/my-courses')
  await router.isReady()
  const wrapper = mount(CoursesPage, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  enrollments.getMyEnrolledCoursesWithActivity.mockResolvedValue([
    course(1, 'Lire Marc', { last_activity_at: '2026-12-10T10:00:00Z', progress_percentage: 40 },
      { short_description: "Une lecture suivie de l'Évangile" }),
    course(2, 'Prêcher avec clarté', { enrolled_at: '2026-12-14T08:00:00Z', progress_percentage: 100 }),
    course(3, 'Histoire de l’Église', { last_activity_at: '2026-11-02T10:00:00Z', progress_percentage: 100,
      certificate_id: 31 }, { description: 'Les premiers siècles' }),
  ] as any)
})

describe('CoursesPage (Mes cours)', () => {
  it('counts « 3 cours », sorts by the latest activity and shows no Publié/Brouillon badge', async () => {
    const wrapper = await mountPage()
    expect(wrapper.find('.result-count').text()).toBe('3 cours')
    expect(wrapper.findAll('.card-title').map(t => t.text())).toEqual(['Prêcher avec clarté', 'Lire Marc', 'Histoire de l’Église'])
    expect(wrapper.text()).toContain('Dernière activité : 10 déc. 2026')
    expect(wrapper.text()).not.toMatch(/Brouillon|Publié/)
    expect(wrapper.text()).not.toContain('undefined')
  })

  it('opens the official PDF certificate, or asks for it when the course is finished', async () => {
    const tab = { location: { href: '' }, close: vi.fn() }
    const open = vi.spyOn(window, 'open').mockReturnValue(tab as any)
    certificates.getCertificatePdf.mockResolvedValue(new Blob(['%PDF']) as any)
    courses.triggerStudentCertificateCheck.mockResolvedValue({ id: 44 } as any)
    URL.createObjectURL = vi.fn(() => 'blob:certificat')
    const wrapper = await mountPage()

    const buttons = wrapper.findAll('button').filter(b => /Certificat|Obtenir le certificat/.test(b.text()))
    expect(buttons.map(b => b.text())).toEqual(['Obtenir le certificat', 'Certificat'])

    await buttons[1].trigger('click')
    await flushPromises()
    expect(open).toHaveBeenCalled()
    expect(certificates.getCertificatePdf).toHaveBeenCalledWith(31)
    expect(tab.location.href).toBe('blob:certificat')

    await buttons[0].trigger('click')
    await flushPromises()
    expect(courses.triggerStudentCertificateCheck).toHaveBeenCalledWith(2)
    expect(wrapper.findAll('button').filter(b => b.text() === 'Certificat')).toHaveLength(2)
  })

  it('shows a simple message and « Réessayer » when the list cannot load', async () => {
    enrollments.getMyEnrolledCoursesWithActivity.mockRejectedValueOnce(new Error('Network Error'))
    const wrapper = await mountPage()
    expect(wrapper.text()).toContain('Impossible de charger vos cours pour le moment.')
    const retry = wrapper.findAll('button').find(b => b.text().includes('Réessayer'))!
    await retry.trigger('click')
    await flushPromises()
    expect(wrapper.findAll('.card-title')).toHaveLength(3)
  })
})
