import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import SettingsPage from '../../src/views/dashboard/admin/SettingsPage.vue'
import * as certApi from '../../src/services/api/certificates'

vi.mock('../../src/services/api/certificates', () => ({
  getCertificateSettings: vi.fn(),
  updateCertificateSettings: vi.fn(),
}))
vi.mock('../../src/services/ui/feedback', () => ({ notifySuccess: vi.fn() }))
const api = vi.mocked(certApi)

const saved = {
  signatory_name: 'Pr Jean Dossou',
  signatory_title: 'Directeur académique',
  updated_at: '2026-12-14T10:00:00Z',
  updated_by_name: 'Admin Test',
}

beforeEach(() => {
  vi.clearAllMocks()
  api.getCertificateSettings.mockResolvedValue({ ...saved })
})

describe('SettingsPage — certificats', () => {
  it('shows the current signatory and its preview', async () => {
    const wrapper = mount(SettingsPage)
    await flushPromises()

    expect((wrapper.get('#signatory-name').element as HTMLInputElement).value).toBe('Pr Jean Dossou')
    expect((wrapper.get('#signatory-title').element as HTMLInputElement).value).toBe('Directeur académique')
    expect(wrapper.get('.signature-preview').text()).toContain('Pr Jean Dossou')
    expect(wrapper.get('.signature-preview').text()).toContain('Directeur académique, ACATHECPA')
    expect(wrapper.text()).toContain('par Admin Test')
    // Rien à enregistrer tant que rien n'a changé.
    expect(wrapper.get('button[type="submit"]').attributes('disabled')).toBeDefined()
  })

  it('saves the trimmed values', async () => {
    api.updateCertificateSettings.mockResolvedValue({ ...saved, signatory_name: 'Dr Awa Koné', signatory_title: 'Recteur' })
    const wrapper = mount(SettingsPage)
    await flushPromises()

    await wrapper.get('#signatory-name').setValue('  Dr Awa Koné ')
    await wrapper.get('#signatory-title').setValue('Recteur ')
    expect(wrapper.get('.signature-preview').text()).toContain('Recteur, ACATHECPA')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(api.updateCertificateSettings).toHaveBeenCalledWith({ signatory_name: 'Dr Awa Koné', signatory_title: 'Recteur' })
    expect((wrapper.get('#signatory-name').element as HTMLInputElement).value).toBe('Dr Awa Koné')
  })

  it('requires a title before calling the server', async () => {
    const wrapper = mount(SettingsPage)
    await flushPromises()

    await wrapper.get('#signatory-title').setValue('   ')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(api.updateCertificateSettings).not.toHaveBeenCalled()
    expect(wrapper.get('#signatory-title-error').text()).toBe('Indiquez la fonction du signataire.')
  })

  it('explains when the settings cannot be loaded', async () => {
    api.getCertificateSettings.mockRejectedValue(new Error('boom'))
    const wrapper = mount(SettingsPage)
    await flushPromises()

    expect(wrapper.find('form').exists()).toBe(false)
    expect(wrapper.text()).toContain('n’ont pas pu être chargés')
  })
})
