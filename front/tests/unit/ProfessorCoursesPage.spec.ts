import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import CoursesPage from '../../src/views/dashboard/professor/CoursesPage.vue'
import * as api from '../../src/services/api/course'
import { makeRouter } from './helpers'
import { notifySuccess } from '../../src/services/ui/feedback'

vi.mock('../../src/services/api/course', () => ({
  getInstructorCourses: vi.fn(),
  deleteCourse: vi.fn(),
  publishCourse: vi.fn(),
  updateCourse: vi.fn(),
}))
vi.mock('../../src/services/ui/feedback', () => ({
  confirmAction: vi.fn(async () => true),
  notifySuccess: vi.fn(),
  notifyError: vi.fn(),
  notifyInfo: vi.fn(),
}))
const mocked = vi.mocked(api)

const course = (id: number, title: string, extra: Record<string, unknown> = {}) => ({
  id, title, status: 'published', is_free: false, price: 5000, created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z', students_count: 0, revenue: 0, ...extra,
})

async function mountPage() {
  const router = await makeRouter(CoursesPage, [{ path: '/manage-courses' }], '/manage-courses')
  const wrapper = mount(CoursesPage, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  mocked.getInstructorCourses.mockResolvedValue([
    course(1, 'Fiscalité', { students_count: 3, revenue: 15000 }),
    course(2, 'Brouillon vide', { status: 'draft', students_count: 0 }),
  ] as any)
})

describe('Professor CoursesPage', () => {
  it('shows real students and revenue per course and in total', async () => {
    const wrapper = await mountPage()
    expect(wrapper.find('.stats-strip').text()).toContain('3 étudiants')
    expect(wrapper.find('.stats-strip').text()).toMatch(/15\s000 XOF/)
    expect(wrapper.find('.stats-strip').text()).not.toContain('note')
    const fisc = wrapper.findAll('.course-card')[0]
    expect(fisc.text()).toContain('3 étudiants')
    expect(fisc.get('a[href="/manage-courses/1/students"]').text()).toContain('Étudiants')
  })

  it('explains why a course with students cannot be deleted, and keeps it listed', async () => {
    mocked.deleteCourse.mockRejectedValue({
      isAxiosError: true, // as axios rejects
      response: { status: 409, data: { detail: 'Ce cours a des étudiants inscrits… il ne peut pas être supprimé.' } },
    })
    const wrapper = await mountPage()
    await wrapper.findAll('.course-card')[0].get('button.danger').trigger('click')
    await flushPromises()
    expect(wrapper.get('.notice-banner').text()).toContain('il ne peut pas être supprimé')
    expect(wrapper.findAll('.course-card')).toHaveLength(2)
  })

  it('explains why an empty course cannot be published', async () => {
    mocked.publishCourse.mockRejectedValue({
      isAxiosError: true, // as axios rejects
      response: { status: 400, data: { detail: 'Ajoutez au moins une leçon ou un quiz avant de publier ce cours.' } },
    })
    const wrapper = await mountPage()
    const draft = wrapper.findAll('.course-card')[1]
    await draft.get('.status-select .ss-control').trigger('click')
    await draft.findAll('.ss-option').find(o => o.text() === 'Publié')!.trigger('click')
    await flushPromises()
    expect(mocked.publishCourse).toHaveBeenCalledWith(2)
    expect(wrapper.get('.notice-banner').text()).toContain('Ajoutez au moins une leçon')
    expect(draft.get('.thumb-badge').text()).toBe('Brouillon')
  })

  it('counts a student enrolled in two courses once in the chip', async () => {
    mocked.getInstructorCourses.mockResolvedValue([
      course(1, 'Fiscalité', { students_count: 3, instructor_students_count: 4 }),
      course(2, 'Psaumes', { students_count: 2, instructor_students_count: 4 }),
    ] as any)
    const wrapper = await mountPage()
    expect(wrapper.find('.stats-strip').text()).toContain('4 étudiants')
  })

  it('finds a course by its title, without minding capitals or accents', async () => {
    mocked.getInstructorCourses.mockResolvedValue([
      course(1, 'La Genèse'), course(2, 'Les Psaumes'), course(3, 'Exode et Genèse'),
    ] as any)
    const wrapper = await mountPage()
    await wrapper.get('#course-search').setValue('genese')
    expect(wrapper.findAll('.course-card .card-title').map(t => t.text())).toEqual(['La Genèse', 'Exode et Genèse'])
    await wrapper.get('#course-search').setValue('lévitique')
    expect(wrapper.findAll('.course-card')).toHaveLength(0)
    expect(wrapper.text()).toContain('Aucun de vos cours ne contient « lévitique » dans son titre.')
  })

  it('confirms a status change and clears an older warning', async () => {
    mocked.deleteCourse.mockRejectedValue({
      isAxiosError: true,
      response: { status: 409, data: { detail: 'Ce cours a des étudiants inscrits… il ne peut pas être supprimé.' } },
    })
    mocked.updateCourse.mockResolvedValue({} as any)
    const wrapper = await mountPage()
    await wrapper.findAll('.course-card')[0].get('button.danger').trigger('click')
    await flushPromises()
    expect(wrapper.find('.notice-banner').exists()).toBe(true)

    const fisc = wrapper.findAll('.course-card')[0]
    await fisc.get('.status-select .ss-control').trigger('click')
    await fisc.findAll('.ss-option').find(o => o.text() === 'Brouillon')!.trigger('click')
    await flushPromises()
    expect(mocked.updateCourse).toHaveBeenCalledWith(1, { status: 'draft' })
    expect(notifySuccess).toHaveBeenCalledWith('« Fiscalité » est repassé en brouillon : il n’est plus visible dans le catalogue.')
    expect(wrapper.find('.notice-banner').exists()).toBe(false)
  })
})
