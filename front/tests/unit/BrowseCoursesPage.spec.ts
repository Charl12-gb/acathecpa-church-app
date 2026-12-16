import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import BrowseCoursesPage from '../../src/views/dashboard/student/BrowseCoursesPage.vue'
import * as courseApi from '../../src/services/api/course'
import * as enrollmentApi from '../../src/services/api/enrollment'
import { makeRouter } from './helpers'

vi.mock('../../src/router', () => ({ default: { push: vi.fn() } }))
vi.mock('../../src/services/api/course', () => ({
  getAllCourses: vi.fn(), getMyEnrolledCourses: vi.fn(), enrollInCourse: vi.fn(),
}))
vi.mock('../../src/services/api/enrollment', () => ({ getEnrollmentRights: vi.fn() }))
vi.mock('../../src/services/api/category', () => ({ getCategories: vi.fn().mockRejectedValue(new Error('x')) }))
const api = vi.mocked(courseApi)
const rights = vi.mocked(enrollmentApi)

const course = (id: number, title: string, over: Record<string, unknown> = {}) => ({
  id, title, short_description: null, description: null, category: null, level: 'beginner', price: 0, is_free: true,
  status: 'published', image_url: null, sections: [], instructor: { id: 9, name: 'Pasteur Agbo' }, ...over,
})

async function mountPage() {
  const router = await makeRouter(BrowseCoursesPage, [{ path: '/browse-courses' }], '/browse-courses')
  const wrapper = mount(BrowseCoursesPage, { global: { plugins: [router], stubs: { PaymentModal: true } } })
  await flushPromises()
  return wrapper
}

const titles = (wrapper: any) => wrapper.findAll('.catalog-card-title').map((t: any) => t.text())

beforeEach(() => {
  localStorage.clear()
  localStorage.setItem('token', 't')
  localStorage.setItem('user', JSON.stringify({ id: 5, name: 'Afi Dossou', role: { name: 'student' } }))
  setActivePinia(createPinia())
  api.getAllCourses.mockResolvedValue([
    course(1, 'Lire Marc', { short_description: "Une lecture suivie de l'Évangile" }),
    course(2, 'Prêcher avec clarté', { category: 'Homilétique', instructor: { id: 3, name: 'Koffi Mensah' } }),
    course(3, 'Histoire de l’Église', { description: 'Les premiers siècles' }),
  ] as any)
  api.getMyEnrolledCourses.mockResolvedValue([])
  rights.getEnrollmentRights.mockResolvedValue({ can_enroll: true, can_unenroll: true })
})

describe('BrowseCoursesPage search', () => {
  it('searches the summary, description, category and instructor, ignoring accents and capitals', async () => {
    const wrapper = await mountPage()
    const input = wrapper.get('#catalog-search-input')

    await input.setValue('EVANGILE')
    expect(titles(wrapper)).toEqual(['Lire Marc'])
    await input.setValue('homiletique')
    expect(titles(wrapper)).toEqual(['Prêcher avec clarté'])
    await input.setValue('mensah')
    expect(titles(wrapper)).toEqual(['Prêcher avec clarté'])
    await input.setValue('siecles')
    expect(titles(wrapper)).toEqual(['Histoire de l’Église'])
    await input.setValue("histoire de l'eglise")
    expect(titles(wrapper)).toEqual(['Histoire de l’Église'])
    await input.setValue('agbo')
    expect(titles(wrapper)).toEqual(['Lire Marc', 'Histoire de l’Église'])
  })

  it('hides « S\'inscrire » from an account that cannot enroll', async () => {
    rights.getEnrollmentRights.mockResolvedValue({ can_enroll: false, can_unenroll: false })
    const wrapper = await mountPage()
    expect(wrapper.text()).toContain("L'inscription est réservée aux comptes étudiants.")
    expect(wrapper.findAll('.catalog-card-cta')).toHaveLength(0)
  })
})
