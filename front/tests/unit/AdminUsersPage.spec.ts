import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import UsersPage from '../../src/views/dashboard/admin/UsersPage.vue'
import UserFormPage from '../../src/views/dashboard/admin/UserFormPage.vue'
import * as userApi from '../../src/services/api/user'
import * as feedback from '../../src/services/ui/feedback'
import { makeRouter } from './helpers'

let currentRole = 'admin'
vi.mock('../../src/stores/auth', () => ({
  useAuthStore: () => ({ hasRole: (r: string) => r === currentRole, user: { id: 99 } }),
}))
vi.mock('../../src/services/api/user', () => ({
  getUsers: vi.fn(), deleteUser: vi.fn(), updateUser: vi.fn(), createUser: vi.fn(),
  getUserDeletionImpact: vi.fn(), getUserById: vi.fn(), downloadNewsletterSubscribers: vi.fn(),
}))
vi.mock('../../src/services/ui/feedback', () => ({
  notifySuccess: vi.fn(), notifyInfo: vi.fn(), notifyError: vi.fn(), confirmAction: vi.fn(),
}))
// The real uploader asks the server for its rules: a stub is enough here.
vi.mock('../../src/components/FileUploader.vue', () => ({
  __esModule: true,
  default: { name: 'FileUploader', props: ['modelValue', 'category'], template: '<div class="uploader-stub" />' },
}))
const api = vi.mocked(userApi)
const toast = vi.mocked(feedback)

const history = (over = {}) => ({
  enrollments: 0, payments: 0, certificates: 0, courses: 0, course_enrollments: 0, contents: 0, live_sessions: 0, ...over,
})
const users = [
  { id: 1, name: 'Super Admin', email: 'super@test', role: { name: 'super_admin' }, is_active: true, created_at: '2026-10-01' },
  { id: 2, name: 'Yao Adjo', email: 'yao@test', role: { name: 'student' }, is_active: true, created_at: '2026-10-01' },
]

async function mountUsers() {
  api.getUsers.mockResolvedValue(users as any)
  const router = await makeRouter(UsersPage, [
    { path: '/manage-users' }, { path: '/all-courses', name: 'admin-courses' },
  ], '/manage-users')
  const wrapper = mount(UsersPage, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}
const yaoRow = (w: any) => w.findAll('tbody tr').find((r: any) => r.text().includes('Yao Adjo'))

const refused = (reason_code: string, reason: string, over = {}) => ({
  has_history: true, can_delete: false, reason, reason_code, can_deactivate: true, ...over,
})

beforeEach(() => {
  vi.clearAllMocks()
  currentRole = 'admin'
})

describe('Admin UsersPage', () => {
  it('shows super admin accounts as protected to an admin', async () => {
    const wrapper = await mountUsers()
    const superRow = wrapper.findAll('tbody tr').find(r => r.text().includes('Super Admin'))!
    expect(superRow.text()).toContain('Protégé')
    expect(superRow.find('.btn-outline-danger-custom').exists()).toBe(false)
  })

  it('never offers to delete a super admin account, even to a super admin', async () => {
    currentRole = 'super_admin'
    const wrapper = await mountUsers()
    const superRow = wrapper.findAll('tbody tr').find(r => r.text().includes('Super Admin'))!
    expect(superRow.find('.btn-outline-danger-custom').exists()).toBe(false)
    expect(superRow.get('.undeletable').attributes('title')).toBe('Le compte super administrateur ne peut pas être supprimé.')
    expect(yaoRow(wrapper).find('.btn-outline-danger-custom').exists()).toBe(true)
  })

  it('shows a loading sign instead of zero counters while the list loads', async () => {
    api.getUsers.mockReturnValue(new Promise(() => {}))
    const router = await makeRouter(UsersPage, [{ path: '/manage-users' }], '/manage-users')
    const wrapper = mount(UsersPage, { global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.findAll('.stat-loading').length).toBe(4)
    expect(wrapper.findAll('.stat-value').every(v => v.text() !== '0')).toBe(true)
  })

  it('offers deactivation instead of deletion for an account with history', async () => {
    api.getUserDeletionImpact.mockResolvedValue({
      history: history({ enrollments: 1, payments: 1 }),
      ...refused('history', 'Ce compte a un historique : désactivez-le plutôt.'),
    } as any)
    api.updateUser.mockResolvedValue({} as any)
    const wrapper = await mountUsers()
    await yaoRow(wrapper).get('.btn-outline-danger-custom').trigger('click')
    await flushPromises()

    const dialog = wrapper.get('[role="dialog"]')
    expect(dialog.text()).toContain('1 inscription, 1 paiement')
    expect(dialog.text()).toContain('désactivez-le plutôt')
    await dialog.findAll('button').find(b => b.text() === 'Désactiver à la place')!.trigger('click')
    await flushPromises()
    expect(api.updateUser).toHaveBeenCalledWith(2, { is_active: false })
    expect(api.deleteUser).not.toHaveBeenCalled()
    expect(yaoRow(wrapper).text()).toContain('Inactif')
  })

  it('lets a super admin delete permanently once the email is typed', async () => {
    currentRole = 'super_admin'
    api.getUserDeletionImpact.mockResolvedValue({
      history: history({ payments: 1 }), has_history: true, can_delete: true,
      reason: '', reason_code: null, can_deactivate: true,
    } as any)
    api.deleteUser.mockResolvedValue({} as any)
    const wrapper = await mountUsers()
    await yaoRow(wrapper).get('.btn-outline-danger-custom').trigger('click')
    await flushPromises()

    const confirmBtn = () => wrapper.findAll('[role="dialog"] button').find(b => b.text() === 'Supprimer définitivement')!
    expect(confirmBtn().attributes('disabled')).toBeDefined()
    await wrapper.get('#del-confirm').setValue('yao@test')
    await confirmBtn().trigger('click')
    await flushPromises()
    expect(api.deleteUser).toHaveBeenCalledWith(2)
    expect(yaoRow(wrapper)).toBeUndefined()
    expect(toast.notifySuccess).toHaveBeenCalledWith('Compte supprimé.')
  })

  it('sends to the courses to hand over when the professor still teaches', async () => {
    currentRole = 'super_admin'
    api.getUserDeletionImpact.mockResolvedValue({
      history: history({ courses: 2 }),
      ...refused('teaches_courses', 'Ce compte enseigne encore 2 cours (page « Tous les cours »). Confiez d’abord ses cours à un autre professeur.', { can_deactivate: true }),
    } as any)
    const wrapper = await mountUsers()
    await yaoRow(wrapper).get('.btn-outline-danger-custom').trigger('click')
    await flushPromises()
    const dialog = wrapper.get('[role="dialog"]')
    expect(dialog.text()).toContain('Confiez d’abord ses cours à un autre professeur.')
    expect(dialog.find('#del-confirm').exists()).toBe(false)
    expect(dialog.get('a.btn-main').attributes('href')).toBe('/all-courses?formateur=2')
  })

  it('refuses to erase recorded payments and offers deactivation instead', async () => {
    currentRole = 'super_admin'
    const message = 'Ce compte a des paiements enregistrés : le supprimer effacerait la comptabilité. Désactivez-le plutôt.'
    api.getUserDeletionImpact.mockResolvedValue({
      history: history({ payments: 1 }), ...refused('payments', message),
    } as any)
    const wrapper = await mountUsers()
    await yaoRow(wrapper).get('.btn-outline-danger-custom').trigger('click')
    await flushPromises()
    const dialog = wrapper.get('[role="dialog"]')
    expect(dialog.text()).toContain(message)
    expect(dialog.find('#del-confirm').exists()).toBe(false)
    expect(dialog.findAll('button').some(b => b.text() === 'Désactiver à la place')).toBe(true)
  })

  it('exports the newsletter subscribers as a file', async () => {
    (URL as any).createObjectURL = vi.fn(() => 'blob:abonnes');
    (URL as any).revokeObjectURL = vi.fn()
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    api.downloadNewsletterSubscribers.mockResolvedValue({ blob: new Blob(['x']), filename: 'abonnes.csv', count: 2 })
    const wrapper = await mountUsers()
    const button = wrapper.findAll('button').find(b => b.text().includes('Exporter les abonnés aux actualités'))!
    await button.trigger('click')
    await flushPromises()
    expect(api.downloadNewsletterSubscribers).toHaveBeenCalled()
    expect(click).toHaveBeenCalledTimes(1)
    expect(toast.notifySuccess).toHaveBeenCalledWith('Fichier téléchargé : 2 abonnés.')

    api.downloadNewsletterSubscribers.mockResolvedValue({ blob: new Blob(['']), filename: 'abonnes.csv', count: 0 })
    await button.trigger('click')
    await flushPromises()
    expect(toast.notifyInfo).toHaveBeenCalledWith('Aucun compte actif n’est abonné aux actualités pour le moment.')
    expect(click).toHaveBeenCalledTimes(1) // no empty file
    click.mockRestore()
  })
})

async function mountForm(path: string) {
  const router = await makeRouter(UserFormPage, [{ path: '/user-form/:id?' }], path)
  const wrapper = mount(UserFormPage, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

describe('Admin UserFormPage', () => {
  it('creates an account with a password without inviting, and says so', async () => {
    api.createUser.mockResolvedValue({ id: 7, invitation_sent: false } as any)
    const wrapper = await mountForm('/user-form')
    await wrapper.get('#user-name').setValue('Kossi Agbéko')
    await wrapper.get('#user-email').setValue('kossi@test')
    await wrapper.get('#user-password').setValue('Lome-2026-Golfe')
    await wrapper.get('#user-confirm-password').setValue('Lome-2026-Golfe')
    await wrapper.get('button.btn-primary').trigger('click')
    await flushPromises()
    expect(api.createUser).toHaveBeenCalledWith(expect.objectContaining({ email: 'kossi@test', password: 'Lome-2026-Golfe' }))
    expect(toast.notifySuccess).toHaveBeenCalledWith('Utilisateur créé. Communiquez-lui son mot de passe.')
  })

  it('creates an account without a password by sending an invitation', async () => {
    api.createUser.mockResolvedValue({ id: 8, invitation_sent: true } as any)
    const wrapper = await mountForm('/user-form')
    await wrapper.get('#user-name').setValue('Afi Mensah')
    await wrapper.get('#user-email').setValue('afi@test')
    await wrapper.get('button.btn-primary').trigger('click')
    await flushPromises()
    expect(api.createUser.mock.calls[0][0].password).toBeUndefined()
    expect(toast.notifySuccess).toHaveBeenCalledWith(
      'Utilisateur créé : une invitation lui a été envoyée par email pour choisir son mot de passe.')
  })

  it('shows a super admin account read only to an admin', async () => {
    api.getUserById.mockResolvedValue({ id: 1, name: 'Super Admin', email: 'super@test', role: { name: 'super_admin' }, is_active: true } as any)
    const wrapper = await mountForm('/user-form/1')
    expect(wrapper.text()).toContain('Seul un super administrateur peut modifier ce compte.')
    expect(wrapper.find('button.btn-primary').exists()).toBe(false)
    expect(wrapper.get('fieldset').attributes('disabled')).toBeDefined()
    expect(wrapper.text()).toContain('Super administrateur') // the role is shown, not left empty
  })

  it('shows « introuvable » instead of an empty form for an unknown account', async () => {
    api.getUserById.mockRejectedValue({ isAxiosError: true, response: { status: 404, data: { detail: 'Not found.' } } })
    const wrapper = await mountForm('/user-form/999')
    expect(wrapper.text()).toContain('Utilisateur introuvable')
    expect(wrapper.find('#user-name').exists()).toBe(false)
    expect(wrapper.text()).toContain('Retour aux utilisateurs')
  })

  it('sends the role as a plain name', async () => {
    api.getUserById.mockResolvedValue({ id: 2, name: 'Yao Adjo', email: 'yao@test', role: { name: 'student' }, is_active: true } as any)
    api.updateUser.mockResolvedValue({} as any)
    const router = await makeRouter(UserFormPage, [{ path: '/user-form/:id?' }], '/user-form/2')
    const wrapper = mount(UserFormPage, { global: { plugins: [router] } })
    await flushPromises()
    await wrapper.get('#user-name').setValue('Yao A.')
    await wrapper.get('button.btn-primary').trigger('click')
    await flushPromises()
    expect(api.updateUser).toHaveBeenCalledWith(2, expect.objectContaining({ name: 'Yao A.', role: 'student' }))
  })
})
