import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import StudentDashboard from '../../src/views/dashboard/student/StudentDashboard.vue'
import * as service from '../../src/services/api/studentDashboardService'
import { makeRouter } from './helpers'

vi.mock('vue-chartjs', () => ({ Doughnut: { template: '<div />' }, Line: { template: '<div />' } }))
vi.mock('../../src/services/api/studentDashboardService', () => ({
  fetchStudentDashboardStats: vi.fn(),
  fetchStudentEnrolledCourses: vi.fn(),
  fetchStudentOverallProgress: vi.fn(),
  fetchStudentWeeklyActivity: vi.fn(),
  fetchStudentRecommendedCourses: vi.fn(),
  fetchStudentRecentCertificates: vi.fn(),
}))
const api = vi.mocked(service)

const enrolled = (id: number, title: string, progress: number, completed = false) => ({
  id, title, progress, completed, last_activity_timestamp: '2026-12-10T10:00:00Z', image_url: null,
})

async function mountPage() {
  const router = await makeRouter(StudentDashboard, [{ path: '/dashboard' }], '/dashboard')
  const wrapper = mount(StudentDashboard, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  setActivePinia(createPinia())
  api.fetchStudentDashboardStats.mockResolvedValue({
    enrolled_courses_count: 3, certificates_count: 1, completed_lessons_count: 7, total_lessons_count: 12,
    study_minutes: 80, total_study_hours: 1, average_progress: 66.7,
  } as any)
  api.fetchStudentEnrolledCourses.mockResolvedValue([
    enrolled(1, 'Lire Marc', 40), enrolled(2, 'Prêcher avec clarté', 100, true), enrolled(3, 'Les Psaumes', 0),
  ] as any)
  api.fetchStudentOverallProgress.mockResolvedValue({ completed_percentage: 67, in_progress_percentage: 33 } as any)
  api.fetchStudentWeeklyActivity.mockResolvedValue([])
  api.fetchStudentRecommendedCourses.mockResolvedValue([])
  api.fetchStudentRecentCertificates.mockResolvedValue([])
})

describe('StudentDashboard', () => {
  it('lists only unfinished courses under « Mes cours en cours » and the others under « Cours terminés »', async () => {
    const wrapper = await mountPage()
    const text = wrapper.text()
    const [inProgress, finished] = text.split('Cours terminés')
    expect(inProgress).toContain('Lire Marc')
    expect(inProgress).toContain('Les Psaumes')
    expect(inProgress).not.toContain('Prêcher avec clarté')
    expect(finished).toContain('Prêcher avec clarté')
    expect(text).toContain('Dernière activité : 10 décembre 2026')
  })

  it('shows a simple message and « Réessayer » when the dashboard cannot load', async () => {
    api.fetchStudentDashboardStats.mockRejectedValueOnce(new Error('Network Error'))
    const wrapper = await mountPage()
    const banner = wrapper.get('[role="alert"]')
    expect(banner.text()).not.toContain('Network Error')
    const retry = banner.findAll('button').find(b => b.text().includes('Réessayer'))!
    await retry.trigger('click')
    await flushPromises()
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(api.fetchStudentDashboardStats).toHaveBeenCalledTimes(2)
  })
})
