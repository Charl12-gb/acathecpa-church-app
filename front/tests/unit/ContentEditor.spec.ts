import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import ContentEditor from '../../src/components/content/ContentEditor.vue'
import ContentEditorPage from '../../src/views/dashboard/content/ContentEditorPage.vue'
import { useContentStore } from '../../src/stores/content'
import { confirmAction } from '../../src/services/ui/feedback'
import { makeRouter } from './helpers'

vi.mock('../../src/services/api', () => ({ default: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() } }))
// SweetAlert2 needs a real browser (matchMedia): its toasts are not tested here.
vi.mock('../../src/services/ui/feedback', () => ({
  confirmAction: vi.fn(async () => true), notifySuccess: vi.fn(), notifyError: vi.fn(), notifyInfo: vi.fn(),
}))

// ProseMirror measures the DOM; jsdom has no layout.
beforeEach(() => {
  setActivePinia(createPinia())
  window.scrollTo = (() => undefined) as any
  ;(document as any).elementFromPoint = () => null
  Range.prototype.getClientRects = () => ({ length: 0, item: () => null, [Symbol.iterator]: [][Symbol.iterator] }) as any
  Range.prototype.getBoundingClientRect = () => ({ top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0 }) as any
})

describe('ContentEditor tables', () => {
  it('inserts a table and edits rows from the table toolbar', async () => {
    const wrapper = mount(ContentEditor, { props: { modelValue: '<p>Intro</p>' }, attachTo: document.body })
    await flushPromises()
    expect(wrapper.find('.table-toolbar').exists()).toBe(false)

    await wrapper.get('button[aria-label="Insérer un tableau"]').trigger('click')
    await flushPromises()
    const html = () => wrapper.emitted('update:modelValue')!.at(-1)![0] as string
    expect(html()).toContain('<table')
    expect((html().match(/<tr>/g) || []).length).toBe(3)
    expect(html()).toContain('<th')

    // The cursor is in the new table: its toolbar is shown.
    expect(wrapper.find('.table-toolbar').exists()).toBe(true)
    await wrapper.findAll('.tt-btn').find(b => b.text() === '+ Ligne')!.trigger('click')
    expect((html().match(/<tr>/g) || []).length).toBe(4)
    await wrapper.findAll('.tt-btn').find(b => b.text() === 'Supprimer le tableau')!.trigger('click')
    expect(html()).not.toContain('<table')
    wrapper.unmount()
  })

  it('shows an existing table loaded from the server', async () => {
    const wrapper = mount(ContentEditor, { props: { modelValue: '' }, attachTo: document.body })
    await wrapper.setProps({ modelValue: '<table><tbody><tr><th><p>Taux</p></th></tr><tr><td><p>18 %</p></td></tr></tbody></table>' })
    await flushPromises()
    expect(wrapper.find('.ProseMirror table').exists()).toBe(true)
    expect(wrapper.find('.ProseMirror').text()).toContain('18 %')
    wrapper.unmount()
  })
})

describe('ContentEditor counters', () => {
  const counters = (wrapper: any) => wrapper.get('.pro-statusbar').text()

  it('counts the words of a text that is already saved', async () => {
    const wrapper = mount(ContentEditor, { props: { modelValue: '<p>Un deux trois</p>' }, attachTo: document.body })
    await flushPromises()
    expect(counters(wrapper)).toContain('3 mots')
    expect(counters(wrapper)).toContain('13 caractères')
    wrapper.unmount()
  })

  it('counts the words of a text that arrives after the editor is created', async () => {
    const wrapper = mount(ContentEditor, { props: { modelValue: '' }, attachTo: document.body })
    await flushPromises()
    expect(counters(wrapper)).toContain('0 mot')
    await wrapper.setProps({ modelValue: '<p>Texte chargé depuis le serveur</p>' })
    await flushPromises()
    expect(counters(wrapper)).toContain('5 mots')
    wrapper.unmount()
  })

  it('writes « 1 mot » in the singular', async () => {
    const wrapper = mount(ContentEditor, { props: { modelValue: '<p>Psaumes</p>' }, attachTo: document.body })
    await flushPromises()
    expect(counters(wrapper)).toMatch(/1 mot(?!s)/)
    wrapper.unmount()
  })
})

describe('ContentEditorPage', () => {
  const apiContent = {
    id: 5, title: 'La TVA', description: 'Résumé', content_body: '<p>Texte existant de l’article</p>',
    type: 'article', format: 'text', media_url: null, is_premium: true, price: 1500,
    status: 'draft', tags: ['fiscalité'],
  }

  it('loads the saved text into the editor and updates the same content', async () => {
    const store = useContentStore()
    vi.spyOn(store, 'getContent').mockResolvedValue(apiContent as any)
    const save = vi.spyOn(store, 'saveContent').mockResolvedValue({} as any)
    const router = await makeRouter(ContentEditorPage, [{ path: '/content/editor/:id?' }, { path: '/my-content' }], '/content/editor/5')
    const wrapper = mount(ContentEditorPage, { global: { plugins: [router] }, attachTo: document.body })
    await flushPromises()

    expect(wrapper.find('.ProseMirror').text()).toContain('Texte existant de l’article')

    await wrapper.get('.btn-next').trigger('click')
    await wrapper.findAll('.btn-save')[0].trigger('click')
    await flushPromises()
    expect(save).toHaveBeenCalledWith(expect.objectContaining({
      title: 'La TVA', content_body: '<p>Texte existant de l’article</p>', is_premium: true, price: 1500,
      media_url: null, tags: ['fiscalité'],
    }), 5)
    wrapper.unmount()
  })
})

describe('ContentEditorPage (recette du 15/12)', () => {
  const mountNew = async () => {
    const router = await makeRouter(ContentEditorPage, [{ path: '/content/editor/:id?' }, { path: '/my-content' }], '/content/editor')
    const wrapper = mount(ContentEditorPage, { global: { plugins: [router] }, attachTo: document.body })
    await flushPromises()
    return wrapper
  }
  const state = (wrapper: any) => wrapper.vm.$.setupState

  it('names the format in French in the preview and the writing header', async () => {
    const wrapper = await mountNew()
    expect(wrapper.get('.pv-badge.format').text()).toBe('Texte')
    expect(wrapper.get('.wh-badge.format').text()).toBe('Texte')
    await wrapper.findAll('input[name="cformat"]').find(i => (i.element as HTMLInputElement).value === 'video')!.setValue()
    expect(wrapper.get('.pv-badge.format').text()).toBe('Vidéo')
    wrapper.unmount()
  })

  it('limits the description to 300 characters', async () => {
    const wrapper = await mountNew()
    const textarea = wrapper.get('#content-description')
    expect(textarea.attributes('maxlength')).toBe('300')
    await textarea.setValue('Prier chaque jour')
    expect(wrapper.get('.char-count').text()).toBe('17 / 300 caractères')
    wrapper.unmount()
  })

  it('saves the cover image with the content', async () => {
    const store = useContentStore()
    const save = vi.spyOn(store, 'saveContent').mockResolvedValue({ id: 9 } as any)
    const wrapper = await mountNew()
    await wrapper.get('#content-title').setValue('Le pardon')
    state(wrapper).contentForm.coverUrl = 'http://localhost:8000/media/uploads/image/pardon.jpg'
    await flushPromises()
    expect(wrapper.get('.preview-cover').attributes('src')).toContain('pardon.jpg')
    await wrapper.get('.btn-next').trigger('click')
    await wrapper.findAll('.btn-save')[0].trigger('click')
    await flushPromises()
    expect(save).toHaveBeenCalledWith(expect.objectContaining({
      title: 'Le pardon', cover_url: 'http://localhost:8000/media/uploads/image/pardon.jpg',
    }), undefined)
    wrapper.unmount()
  })

  it('refuses a non-PDF file for the PDF format', async () => {
    const store = useContentStore()
    const save = vi.spyOn(store, 'saveContent').mockResolvedValue({} as any)
    const wrapper = await mountNew()
    await wrapper.get('#content-title').setValue('Notes de cours')
    Object.assign(state(wrapper).contentForm, { format: 'pdf', mediaUrl: 'http://x/media/uploads/document/notes.docx' })
    await flushPromises()
    await wrapper.get('.btn-next').trigger('click')
    await wrapper.findAll('.btn-save')[0].trigger('click')
    await flushPromises()
    expect(save).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('Pour un contenu au format PDF, envoyez un fichier PDF.')
    wrapper.unmount()
  })
})

describe('ContentEditorPage: leaving with unsaved changes', () => {
  const mountInApp = async () => {
    const router = await makeRouter(ContentEditorPage, [{ path: '/content/editor/:id?' }, { path: '/my-content' }], '/content/editor')
    const App = { template: '<router-view />' }
    const wrapper = mount(App, { global: { plugins: [router] }, attachTo: document.body })
    await flushPromises()
    return { wrapper, router }
  }

  it('asks before leaving only when something changed', async () => {
    const ask = vi.mocked(confirmAction)
    ask.mockClear()
    const { wrapper, router } = await mountInApp()

    // Nothing typed: no question.
    await router.push('/my-content')
    await flushPromises()
    expect(ask).not.toHaveBeenCalled()
    expect(router.currentRoute.value.path).toBe('/my-content')

    await router.push('/content/editor')
    await flushPromises()
    await wrapper.get('#content-title').setValue('Brouillon non enregistré')
    ask.mockResolvedValueOnce(false) // « Rester sur la page »
    await router.push('/my-content')
    await flushPromises()
    expect(ask).toHaveBeenCalledWith(expect.objectContaining({ title: 'Quitter sans enregistrer ?' }))
    expect(router.currentRoute.value.path).toBe('/content/editor')
    wrapper.unmount()
  })
})

describe('ContentEditor empty value', () => {
  it('emits an empty string, not <p></p>, once everything is erased', async () => {
    const wrapper = mount(ContentEditor, { props: { modelValue: '<p>x</p>', compact: true }, attachTo: document.body })
    await flushPromises()
    expect(wrapper.find('.pro-editor').classes()).toContain('compact')
    const editor = (wrapper.vm as any).$?.setupState?.editor
    editor.commands.clearContent(true)
    expect(wrapper.emitted('update:modelValue')!.at(-1)![0]).toBe('')
    wrapper.unmount()
  })
})
