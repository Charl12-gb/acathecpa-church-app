import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import RolesPermissionsPage from '../../src/views/dashboard/admin/RolesPermissionsPage.vue'
import AuditLogPage from '../../src/views/dashboard/admin/AuditLogPage.vue'
import * as permApi from '../../src/services/api/permissions'
import * as auditApi from '../../src/services/api/audit'
import * as feedback from '../../src/services/ui/feedback'

vi.mock('../../src/router', () => ({ default: { push: vi.fn() } }))
vi.mock('../../src/services/api/permissions', () => ({
  getRoles: vi.fn(), getPermissionDefinitions: vi.fn(), getRolePermissions: vi.fn(),
  grantRolePermission: vi.fn(), revokeRolePermission: vi.fn(),
  getUserOverrides: vi.fn(), addUserOverride: vi.fn(), removeUserOverride: vi.fn(),
}))
vi.mock('../../src/services/api/user', () => ({ getUsers: vi.fn() }))
vi.mock('../../src/services/ui/feedback', () => ({
  notifySuccess: vi.fn(), notifyError: vi.fn(), confirmAction: vi.fn(),
}))
vi.mock('../../src/services/api/audit', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../src/services/api/audit')>()),
  getAuditLogs: vi.fn(),
}))
const perm = vi.mocked(permApi)
const audit = vi.mocked(auditApi)
const toast = vi.mocked(feedback)

const roles = ['student', 'professor', 'admin', 'super_admin'].map(name => ({ id: `r-${name}`, name }))
const P = (permission: string, title: string, category: string) => ({ id: `p-${permission}`, permission, title, category })
const permissions = [
  P('enroll_in_course', 'Enroll in Course', 'Course Enrollment'),
  P('create_content', 'Create Content', 'Content Management'),
  P('create_role', 'Create Role', 'Role Management'),
]

/** Logs in a user with this role (the page reads it from the auth store). */
function loginAs(role: string) {
  localStorage.setItem('user', JSON.stringify({ id: 1, email: `${role}@test`, role: { name: role } }))
  localStorage.setItem('token', 'x')
  setActivePinia(createPinia())
}

afterEach(() => localStorage.clear())

beforeEach(() => {
  vi.clearAllMocks()
  loginAs('super_admin')
  perm.getRoles.mockResolvedValue(roles)
  perm.getPermissionDefinitions.mockResolvedValue(permissions)
  perm.getRolePermissions.mockResolvedValue([
    { id: 'l1', role: roles[0], permission: permissions[0] },
  ])
  perm.getUserOverrides.mockResolvedValue([])
})

describe('RolesPermissionsPage', () => {
  it('lets the super admin toggle student and professor permissions only', async () => {
    perm.grantRolePermission.mockResolvedValue({ id: 'l2', role: roles[1], permission: permissions[1] })
    perm.revokeRolePermission.mockResolvedValue()
    const wrapper = mount(RolesPermissionsPage)
    await flushPromises()

    const studentEnroll = wrapper.get('#p-student-enroll_in_course')
    expect((studentEnroll.element as HTMLInputElement).checked).toBe(true)
    // Admin and super admin columns are not editable.
    expect(wrapper.find('#p-admin-enroll_in_course').exists()).toBe(false)
    const createRoleRow = wrapper.findAll('tbody tr').find(r => r.text().includes('Create Role'))!
    expect(createRoleRow.findAll('.bi-check-lg')).toHaveLength(1) // super admin only, not admin
    // Internal codes are not shown, only the French titles.
    expect(wrapper.find('table').text()).not.toContain('create_role')

    await wrapper.get('#p-professor-create_content').trigger('change')
    await flushPromises()
    expect(perm.grantRolePermission).toHaveBeenCalledWith('r-professor', 'p-create_content')
    expect(toast.notifySuccess).toHaveBeenLastCalledWith('Droit accordé au rôle Professeur : « Create Content ».')

    await studentEnroll.trigger('change')
    await flushPromises()
    expect(perm.revokeRolePermission).toHaveBeenCalledWith('l1')
    expect(toast.notifySuccess).toHaveBeenLastCalledWith('Droit retiré au rôle Étudiant : « Enroll in Course ».')
  })

  it('shows the server refusal and puts the box back as it was', async () => {
    perm.grantRolePermission.mockRejectedValue({ isAxiosError: true, response: { status: 403, data: { detail: 'Refusé.' } } })
    const wrapper = mount(RolesPermissionsPage)
    await flushPromises()
    const box = wrapper.get('#p-student-create_content')
    await box.setValue(true) // the click checks the box, then the server refuses
    await flushPromises()
    expect(toast.notifyError).toHaveBeenCalledWith('Refusé.')
    expect(toast.notifySuccess).not.toHaveBeenCalled()
    expect((box.element as HTMLInputElement).checked).toBe(false)
  })

  it('is read only for an admin', async () => {
    loginAs('admin')
    perm.grantRolePermission.mockClear()
    const wrapper = mount(RolesPermissionsPage)
    await flushPromises()
    expect(wrapper.get('.read-only-notice').text()).toContain('Consultation seule')
    const box = wrapper.get('#p-professor-create_content')
    expect(box.attributes('disabled')).toBeDefined()
    expect(wrapper.find('#ov-user').exists()).toBe(false) // no override form
    await box.trigger('change')
    await flushPromises()
    expect(perm.grantRolePermission).not.toHaveBeenCalled()
  })
})

describe('AuditLogPage', () => {
  it('lists actions with readable details', async () => {
    audit.getAuditLogs.mockResolvedValue([
      { id: 2, created_at: '2026-10-18T09:00:00Z', actor_email: 'super@test', action: 'user.deleted_with_data',
        action_label: 'Compte supprimé définitivement avec ses données', target_type: 'user', target_id: '5',
        target_label: 'prof@test', details: { history: { courses: 1, payments: 0, course_enrollments: 3 } } },
      { id: 1, created_at: '2026-10-18T08:00:00Z', actor_email: 'admin@test', action: 'user.role_changed',
        action_label: 'Changement de rôle', target_type: 'user', target_id: '4', target_label: 'eleve@test',
        details: { old: 'student', new: 'professor' } },
      { id: 3, created_at: '2026-10-18T07:00:00Z', actor_email: 'admin@test', action: 'settings.certificates_updated',
        action_label: 'Signataire des certificats modifié', target_type: 'settings', target_id: 'certificates',
        target_label: 'Signataire des certificats',
        details: { changes: { signatory_name: { old: '', new: 'Pr Jean Dossou' }, signatory_title: { old: 'Directeur académique', new: 'Recteur' } } } },
      { id: 4, created_at: '2026-10-18T06:00:00Z', actor_email: 'super@test', action: 'role.permission_granted',
        action_label: 'Permission accordée à un rôle', target_type: 'role', target_id: 'r1', target_label: 'student',
        details: { permission: 'create_content', permission_title: 'Créer un contenu' } },
      { id: 5, created_at: '2026-10-18T05:00:00Z', actor_email: 'super@test', action: 'user.permission_override_added',
        action_label: 'Dérogation ajoutée', target_type: 'user', target_id: '9', target_label: 'kodjo@test',
        details: { permission: 'create_content', permission_title: 'Créer un contenu', type: 'Add' } },
      { id: 6, created_at: '2026-10-18T04:00:00Z', actor_email: 'admin@test', action: 'users.newsletter_exported',
        action_label: 'Export des abonnés aux actualités', target_type: 'users', target_id: '',
        target_label: 'Abonnés aux actualités', details: { count: 1 } },
    ])
    const wrapper = mount(AuditLogPage)
    await flushPromises()
    const rows = wrapper.findAll('tbody tr').map(r => r.text())
    expect(rows[0]).toContain('1 cours, 3 inscriptions à ses cours')
    expect(rows[1]).toContain('Étudiant → Professeur')
    expect(rows[2]).toContain('Nom : (vide) → Pr Jean Dossou ; Fonction : Directeur académique → Recteur')
    // A role is shown by its French name, a permission by its title (never the code).
    expect(rows[3]).toContain('Rôle Étudiant')
    expect(rows[3]).toContain('« Créer un contenu »')
    expect(rows[3]).not.toContain('create_content')
    expect(rows[4]).toContain('« Créer un contenu » (accordée)')
    expect(rows[5]).toContain('1 abonné exporté')

    await wrapper.get('#audit-action').setValue('user.role_changed')
    await flushPromises()
    expect(audit.getAuditLogs).toHaveBeenLastCalledWith({ action: 'user.role_changed', q: undefined })
  })
})

describe('auth store', () => {
  it('does not crash for a user without role', async () => {
    localStorage.setItem('user', JSON.stringify({ id: 1, email: 'root@test', role: null }))
    localStorage.setItem('token', 'x')
    setActivePinia(createPinia())
    const { useAuthStore } = await import('../../src/stores/auth')
    const store = useAuthStore()
    expect(store.hasMinRole('student' as any)).toBe(false)
    expect(store.hasRole('super_admin' as any)).toBe(false)
    localStorage.clear()
  })
})
