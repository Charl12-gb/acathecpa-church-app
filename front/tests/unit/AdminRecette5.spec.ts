// Recette de l'administration (agent 5) : suppression d'un professeur,
// fiches introuvables, invitation à la création, recherche des catégories,
// liste des cours qui suit son filtre, boutons des fenêtres.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ProfessorsPage from '../../src/views/dashboard/admin/ProfessorsPage.vue'
import ProfessorFormPage from '../../src/views/dashboard/admin/ProfessorFormPage.vue'
import ProfessorDetailPage from '../../src/views/dashboard/admin/ProfessorDetailPage.vue'
import TeamMemberFormPage from '../../src/views/dashboard/admin/TeamMemberFormPage.vue'
import CategoriesPage from '../../src/views/dashboard/admin/CategoriesPage.vue'
import AdminCoursesPage from '../../src/views/dashboard/admin/AdminCoursesPage.vue'
import * as userApi from '../../src/services/api/user'
import * as professorApi from '../../src/services/api/professor'
import * as dashboardApi from '../../src/services/api/adminDashboardService'
import * as teamApi from '../../src/services/api/team'
import * as categoryApi from '../../src/services/api/category'
import * as coursesApi from '../../src/services/api/adminCourses'
import * as feedback from '../../src/services/ui/feedback'
import { makeRouter } from './helpers'

vi.mock('../../src/services/api/user', () => ({
  getUsers: vi.fn(), getUserById: vi.fn(), updateUser: vi.fn(), deleteUser: vi.fn(), getUserDeletionImpact: vi.fn(),
}))
vi.mock('../../src/services/api/professor', () => ({
  getProfessors: vi.fn(), getProfessor: vi.fn(), createProfessorUserAndProfile: vi.fn(),
  createProfessorProfile: vi.fn(), updateProfessorProfile: vi.fn(), deleteProfessorProfile: vi.fn(),
}))
vi.mock('../../src/services/api/adminDashboardService', () => ({
  fetchAdminProfessors: vi.fn(), fetchAdminProfessorCourses: vi.fn(),
}))
vi.mock('../../src/services/api/team', () => ({
  getTeamMember: vi.fn(), createTeamMember: vi.fn(), updateTeamMember: vi.fn(),
}))
vi.mock('../../src/services/api/category', () => ({
  getCategories: vi.fn(), createCategory: vi.fn(), updateCategory: vi.fn(), deleteCategory: vi.fn(),
}))
vi.mock('../../src/services/api/adminCourses', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../src/services/api/adminCourses')>()),
  getAdminCourses: vi.fn(), getAdminCourseOptions: vi.fn(), updateAdminCourse: vi.fn(), deleteAdminCourse: vi.fn(),
}))
vi.mock('../../src/services/ui/feedback', () => ({
  notifySuccess: vi.fn(), notifyInfo: vi.fn(), notifyError: vi.fn(), confirmAction: vi.fn(),
}))
vi.mock('../../src/components/FileUploader.vue', () => ({
  __esModule: true,
  default: { name: 'FileUploader', props: ['modelValue', 'category'], template: '<div class="uploader-stub" />' },
}))

const users = vi.mocked(userApi)
const professors = vi.mocked(professorApi)
const dashboard = vi.mocked(dashboardApi)
const team = vi.mocked(teamApi)
const categories = vi.mocked(categoryApi)
const courses = vi.mocked(coursesApi)
const toast = vi.mocked(feedback)

const notFoundError = { isAxiosError: true, response: { status: 404, data: { detail: 'Introuvable.' } } }
const NAMED_ROUTES = [
  { path: '/admin/professors', name: 'manage-professors' },
  { path: '/admin/professors/:id', name: 'professor-detail' },
  { path: '/professor-form/:id?', name: 'professor-form' },
  { path: '/all-courses', name: 'admin-courses' },
  { path: '/course-editor/:id', name: 'course-editor' },
  { path: '/course-students/:id', name: 'course-students' },
]

async function mountAt(component: any, path: string, routePath: string) {
  const router = await makeRouter(component, [
    { path: routePath }, ...NAMED_ROUTES.filter(r => r.path !== routePath),
  ], path)
  const wrapper = mount(component, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
  dashboard.fetchAdminProfessors.mockResolvedValue([])
})

describe('ProfessorsPage', () => {
  const koffi = {
    id: 12, name: 'Koffi Dossou', email: 'koffi@test', role: { name: 'professor' }, is_active: true,
    created_at: '2026-10-01', professor_profile: { specialization: 'Théologie' },
  }

  it('asks to type the email before a permanent deletion, as on the Users page', async () => {
    professors.getProfessors.mockResolvedValue([koffi] as any)
    users.getUserDeletionImpact.mockResolvedValue({
      history: { enrollments: 0, payments: 0, certificates: 0, courses: 0, course_enrollments: 0, contents: 1, live_sessions: 0 },
      has_history: true, can_delete: true, reason: '', reason_code: null, can_deactivate: true,
    } as any)
    users.deleteUser.mockResolvedValue({} as any)
    const { wrapper } = await mountAt(ProfessorsPage, '/admin/professors', '/admin/professors')

    await wrapper.get('button.action-btn.danger').trigger('click')
    await flushPromises()
    const confirm = () => wrapper.findAll('[role="dialog"] button').find(b => b.text() === 'Supprimer définitivement')!
    expect(confirm().attributes('disabled')).toBeDefined()
    await wrapper.get('#del-confirm').setValue('autre@test')
    expect(confirm().attributes('disabled')).toBeDefined()
    await wrapper.get('#del-confirm').setValue('koffi@test')
    await confirm().trigger('click')
    await flushPromises()
    expect(users.deleteUser).toHaveBeenCalledWith(12)
    expect(wrapper.text()).not.toContain('Koffi Dossou')
  })

  it('uses a grey « Annuler » and a red confirmation button', async () => {
    professors.getProfessors.mockResolvedValue([koffi] as any)
    users.getUserDeletionImpact.mockResolvedValue({
      history: {}, has_history: false, can_delete: true, reason: '', reason_code: null, can_deactivate: true,
    } as any)
    const { wrapper } = await mountAt(ProfessorsPage, '/admin/professors', '/admin/professors')
    await wrapper.get('button.action-btn.danger').trigger('click')
    await flushPromises()
    const buttons = wrapper.findAll('[role="dialog"] button')
    expect(buttons.find(b => b.text() === 'Annuler')!.classes()).toContain('btn-cancel')
    expect(buttons.find(b => b.text() === 'Supprimer')!.classes()).toContain('btn-danger-solid')
  })
})

describe('ProfessorFormPage', () => {
  it('shows « introuvable » for an unknown professor, without a form', async () => {
    professors.getProfessor.mockRejectedValue(notFoundError)
    const { wrapper } = await mountAt(ProfessorFormPage, '/professor-form/999', '/professor-form/:id?')
    expect(wrapper.text()).toContain('Professeur introuvable')
    expect(wrapper.find('#prof-name').exists()).toBe(false)
  })

  it('does not open a student account as a professor', async () => {
    professors.getProfessor.mockResolvedValue({ id: 3, name: 'Afi', email: 'afi@test', role: { name: 'student' } } as any)
    const { wrapper } = await mountAt(ProfessorFormPage, '/professor-form/3', '/professor-form/:id?')
    expect(wrapper.text()).toContain('Professeur introuvable')
  })

  it('says the password must be given by the admin when one was typed', async () => {
    professors.createProfessorUserAndProfile.mockResolvedValue({ id: 20, invitation_sent: false } as any)
    const { wrapper } = await mountAt(ProfessorFormPage, '/professor-form', '/professor-form/:id?')
    await wrapper.get('#prof-name').setValue('Pasteur Mawuli Agbo')
    await wrapper.get('#prof-email').setValue('mawuli@test')
    await wrapper.get('#prof-password').setValue('Kpalime-2026-Agou')
    await wrapper.get('.ss-control').trigger('click') // specialization
    await wrapper.get('.ss-option').trigger('click')
    await wrapper.get('button.btn-primary').trigger('click')
    await flushPromises()
    expect(professors.createProfessorUserAndProfile).toHaveBeenCalledWith(
      expect.objectContaining({ email: 'mawuli@test', password: 'Kpalime-2026-Agou' }))
    expect(toast.notifySuccess).toHaveBeenCalledWith('Professeur créé. Communiquez-lui son mot de passe.')
  })

  it('says an invitation was sent when no password was typed', async () => {
    professors.createProfessorUserAndProfile.mockResolvedValue({ id: 21, invitation_sent: true } as any)
    const { wrapper } = await mountAt(ProfessorFormPage, '/professor-form', '/professor-form/:id?')
    await wrapper.get('#prof-name').setValue('Pasteure Ablavi Kodjo')
    await wrapper.get('#prof-email').setValue('ablavi@test')
    await wrapper.get('.ss-control').trigger('click')
    await wrapper.get('.ss-option').trigger('click')
    await wrapper.get('button.btn-primary').trigger('click')
    await flushPromises()
    expect(toast.notifySuccess).toHaveBeenCalledWith(
      'Professeur créé : une invitation lui a été envoyée par email pour choisir son mot de passe.')
  })
})

describe('ProfessorDetailPage', () => {
  it('shows « introuvable » for an unknown professor', async () => {
    professors.getProfessor.mockRejectedValue(notFoundError)
    const { wrapper } = await mountAt(ProfessorDetailPage, '/admin/professors/999', '/admin/professors/:id')
    expect(wrapper.text()).toContain('Professeur introuvable')
    expect(wrapper.text()).not.toContain('Modifier')
  })

  it('shows the photo instead of the initials', async () => {
    professors.getProfessor.mockResolvedValue({
      id: 12, name: 'Koffi Dossou', email: 'koffi@test', role: { name: 'professor' }, is_active: true,
      avatar_url: '/media/uploads/image/koffi.jpg', professor_profile: { specialization: 'Théologie' },
    } as any)
    dashboard.fetchAdminProfessorCourses.mockResolvedValue([])
    const { wrapper } = await mountAt(ProfessorDetailPage, '/admin/professors/12', '/admin/professors/:id')
    const img = wrapper.get('.profile-avatar img')
    expect(img.attributes('src')).toContain('/media/uploads/image/koffi.jpg')
    expect(img.attributes('alt')).toBe('Photo de Koffi Dossou')
  })
})

describe('TeamMemberFormPage', () => {
  it('shows « introuvable » for an unknown member, without a form', async () => {
    team.getTeamMember.mockRejectedValue(notFoundError)
    const { wrapper } = await mountAt(TeamMemberFormPage, '/team-form/999', '/team-form/:id?')
    expect(wrapper.text()).toContain('Membre introuvable')
    expect(wrapper.find('#member-name').exists()).toBe(false)
  })

  it('shows the photo refusal under the photo', async () => {
    team.createTeamMember.mockRejectedValue({
      isAxiosError: true,
      response: { status: 400, data: { photo_url: ['Format de photo non accepté : choisissez une image JPG, PNG, GIF, WebP ou AVIF.'] } },
    })
    const { wrapper } = await mountAt(TeamMemberFormPage, '/team-form', '/team-form/:id?')
    await wrapper.get('#member-name').setValue('Sena Akakpo')
    await wrapper.get('#member-title').setValue('Secrétaire académique')
    await wrapper.get('button.btn-main').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Format de photo non accepté')
    expect(wrapper.findAll('button').find(b => b.text() === 'Annuler')!.classes()).toContain('btn-cancel')
  })
})

describe('CategoriesPage', () => {
  it('says that nothing matches the search, rather than « créez votre première catégorie »', async () => {
    categories.getCategories.mockResolvedValue([
      { id: 1, name: 'Théologie', description: '', is_active: true },
    ] as any)
    const { wrapper } = await mountAt(CategoriesPage, '/manage-categories', '/manage-categories')
    await wrapper.get('input[aria-label="Rechercher une catégorie"]').setValue('zzz')
    expect(wrapper.text()).toContain('Aucune catégorie ne correspond à « zzz ».')
    expect(wrapper.text()).not.toContain('Créez votre première catégorie')
  })

  it('still invites to create the first one when there is none', async () => {
    categories.getCategories.mockResolvedValue([])
    const { wrapper } = await mountAt(CategoriesPage, '/manage-categories', '/manage-categories')
    expect(wrapper.text()).toContain('Créez votre première catégorie.')
  })
})

describe('AdminCoursesPage', () => {
  const row = (over = {}) => ({
    id: 5, title: 'Introduction à la Bible', image_url: null, category: null, level: null, price: 0, is_free: true,
    status: 'draft', instructor: { id: 12, name: 'Koffi Dossou', email: 'koffi@test', role: 'professor' },
    students_count: 0, revenue: 0, created_at: '2026-10-01', updated_at: '2026-10-01', ...over,
  })

  it('removes a course just published from the « Brouillons » list', async () => {
    courses.getAdminCourses.mockResolvedValue([row()] as any)
    courses.getAdminCourseOptions.mockResolvedValue({ statuses: ['draft', 'published'], instructors: [] } as any)
    courses.updateAdminCourse.mockResolvedValue(row({ status: 'published' }) as any)
    const { wrapper } = await mountAt(AdminCoursesPage, '/all-courses', '/all-courses')
    await wrapper.get('#courses-status').setValue('draft')
    await flushPromises()
    expect(courses.getAdminCourses).toHaveBeenLastCalledWith(expect.objectContaining({ status: 'draft' }))

    await wrapper.get('#course-status-5').setValue('published')
    await flushPromises()
    expect(wrapper.text()).not.toContain('Introduction à la Bible')
    expect(toast.notifySuccess.mock.calls[0][0]).toContain('quitte la liste')
  })

  it('lists only the courses of the professor given in the address', async () => {
    courses.getAdminCourses.mockResolvedValue([row()] as any)
    courses.getAdminCourseOptions.mockResolvedValue({ statuses: ['draft', 'published'], instructors: [] } as any)
    const { wrapper } = await mountAt(AdminCoursesPage, '/all-courses?formateur=12', '/all-courses')
    expect(courses.getAdminCourses).toHaveBeenCalledWith(expect.objectContaining({ instructor: 12 }))
    expect(wrapper.text()).toContain('Cours de Koffi Dossou')
  })
})
