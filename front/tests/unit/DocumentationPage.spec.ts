// Page /documentation : écran du code, ouverture, sommaire, recherche, accès expiré.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createRouter, createMemoryHistory } from 'vue-router'
import { defineComponent } from 'vue'
import { AxiosError } from 'axios'

vi.mock('../../src/services/api/documentation', () => ({
  requestDocumentationAccess: vi.fn(),
  fetchDocumentation: vi.fn(),
  documentationCaptureUrl: (name: string, token: string) => `https://api.test/captures/${name}?t=${token}`,
}))
import * as api from '../../src/services/api/documentation'
import DocumentationPage from '../../src/views/public/DocumentationPage.vue'

const mocked = vi.mocked(api)
const DOC = {
  updated_at: '2026-12-15T20:00:00Z',
  chapters: [
    { slug: '01-prise-en-main', title: 'Prise en main', markdown: '# Prise en main\n\nBienvenue sur ACATHECPA.\n\n## Les profils\n\nÉtudiant, professeur.\n' },
    { slug: '04-espace-etudiant', title: 'Espace étudiant', markdown: '# Espace étudiant\n\n## Passer un quiz\n\nLe score requis.\n\n![Le quiz](captures/04-quiz.jpg)\n' },
  ],
}

const apiError = (status: number, detail: string) =>
  new AxiosError(detail, String(status), undefined, null, { status, statusText: '', data: { detail }, headers: {}, config: {} as any })

const Stub = defineComponent({ template: '<div />' })
async function mountAt(path: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/documentation/:chapitre?', name: 'documentation', component: DocumentationPage },
      { path: '/:rest(.*)*', component: Stub },
    ],
  })
  router.push(path)
  await router.isReady()
  const wrapper = mount(DocumentationPage, { global: { plugins: [router] }, attachTo: document.body })
  await flushPromises()
  return { wrapper, router }
}

beforeEach(() => {
  localStorage.clear()
  vi.clearAllMocks()
  window.scrollTo = vi.fn() as any
  Element.prototype.scrollIntoView = vi.fn()
})

describe('DocumentationPage', () => {
  it("demande le code, affiche l'erreur de l'API puis ouvre la documentation", async () => {
    mocked.requestDocumentationAccess.mockRejectedValueOnce(apiError(400, "Code d'accès incorrect."))
    mocked.requestDocumentationAccess.mockResolvedValueOnce({ token: 'pass-1', expires_in: 3600 })
    mocked.fetchDocumentation.mockResolvedValue(DOC)
    const { wrapper } = await mountAt('/documentation')

    expect(wrapper.text()).toContain("Code d'accès")
    expect(mocked.fetchDocumentation).not.toHaveBeenCalled()

    await wrapper.find('form').trigger('submit')
    expect(wrapper.text()).toContain("Saisissez le code d'accès.")

    await wrapper.find('#doc-code').setValue('MAUVAIS')
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(wrapper.text()).toContain("Code d'accès incorrect.")

    await wrapper.find('#doc-code').setValue('bon-code')
    await wrapper.find('form').trigger('submit')
    await flushPromises()
    expect(mocked.requestDocumentationAccess).toHaveBeenLastCalledWith('bon-code')
    expect(mocked.fetchDocumentation).toHaveBeenCalledWith('pass-1')
    expect(wrapper.text()).toContain('Par où commencer ?')
    expect(wrapper.findAll('.doc-card')).toHaveLength(2)
    expect(JSON.parse(localStorage.getItem('acathecpa-documentation')!).token).toBe('pass-1')
    wrapper.unmount()
  })

  it("affiche un chapitre avec ses captures et cherche dans toute la documentation", async () => {
    localStorage.setItem('acathecpa-documentation', JSON.stringify({ token: 'pass-2', expiresAt: Date.now() + 60_000 }))
    mocked.fetchDocumentation.mockResolvedValue(DOC)
    const { wrapper, router } = await mountAt('/documentation/01-prise-en-main')

    expect(wrapper.find('.doc-article h1').text()).toBe('Prise en main')
    expect(wrapper.find('.doc-toc-sections').text()).toContain('Les profils')
    expect(wrapper.find('.doc-pager').text()).toContain('Espace étudiant')

    await wrapper.find('.doc-search-input').setValue('SCORE requis')
    await wrapper.find('.doc-search-input').trigger('focus')
    const result = wrapper.find('.doc-result')
    expect(result.text()).toContain('Espace étudiant › Passer un quiz')
    expect(result.html()).toContain('<mark>score</mark>')

    await wrapper.find('.doc-search-input').trigger('keydown', { key: 'Enter' })
    await flushPromises()
    expect(router.currentRoute.value.params.chapitre).toBe('04-espace-etudiant')
    expect(router.currentRoute.value.hash).toBe('#04-espace-etudiant--passer-un-quiz')
    expect(wrapper.find('.doc-figure img').attributes('src')).toBe('https://api.test/captures/04-quiz.jpg?t=pass-2')
    expect(wrapper.find('mark.doc-hit').exists()).toBe(true)
    wrapper.unmount()
  })

  it("revient à l'écran du code quand l'accès a expiré", async () => {
    localStorage.setItem('acathecpa-documentation', JSON.stringify({ token: 'vieux', expiresAt: Date.now() + 60_000 }))
    mocked.fetchDocumentation.mockRejectedValue(apiError(403, "Code d'accès requis."))
    const { wrapper } = await mountAt('/documentation')
    expect(wrapper.text()).toContain('Votre accès a expiré. Saisissez à nouveau le code.')
    expect(localStorage.getItem('acathecpa-documentation')).toBeNull()
    wrapper.unmount()
  })
})
