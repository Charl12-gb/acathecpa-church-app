// Panneaux de Claude à droite, réductibles pendant la rédaction (leçons en série et
// article) : bouton flottant avec le pourcentage, résultat gardé pour la réouverture,
// leçons retrouvées dans le formulaire même modifié entre-temps.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { reactive } from 'vue'
import apiClient from '../../src/services/api/index'
import type { AiAccount } from '../../src/services/api/ai'
import { useAiStore } from '../../src/stores/aiAssistant'
import AiBatchLessonsDialog, { type BatchLesson } from '../../src/components/ai/AiBatchLessonsDialog.vue'
import AiArticleDialog from '../../src/components/ai/AiArticleDialog.vue'
import { emptyTextLessons, findBatchLesson, isBatchLessonPending, type CourseFormLike } from '../../src/components/ai/courseEditorAi'

vi.mock('../../src/services/api/index', () => ({
  default: { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() },
}))
vi.mock('../../src/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 1 } }) }))

const http = vi.mocked(apiClient)
const flat = (text: string) => text.replace(/\s+/g, ' ').trim()
const COSTS = { course_plan: 3, course_lesson: 2, course_quiz: 2, section_edit: 2, article: 3, field_edit: 1, cover_photo: 1 }
const STUBS = { teleport: true, RouterLink: { props: ['to'], template: '<a :href="String(to)"><slot /></a>' } }
const buttonByText = (wrapper: any, text: string) =>
  wrapper.findAll('button').find((b: any) => flat(b.text()).includes(text))

let ai: ReturnType<typeof useAiStore>
const ready = (balance = 20) => {
  ai.account = {
    configured: true, photos_configured: true, balance, next_expiry: null, batches: [], costs: { ...COSTS }, actions: [],
  } as AiAccount
  ai.state = 'ready'
  ai.loadedFor = 1 as any
}

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
  ai = useAiStore()
})
afterEach(() => { vi.useRealTimers() })

describe('rédiger toutes les leçons vides : panneau réductible', () => {
  const lessons = (): BatchLesson[] => [1, 2, 3].map(i => ({ key: `0:${i}`, sectionTitle: 'S', lessonTitle: `Leçon ${i}`, otherLessons: [] }))
  const ok = (balance: number) => ({ data: { action: 'course_lesson', credits_spent: 2, balance, result: { content_body: '<p>T</p>', duration: '' } } })
  const mountBatch = (props: Record<string, unknown> = {}) => mount(AiBatchLessonsDialog, {
    props: { open: true, course: { title: 'Les psaumes' }, lessons: lessons(), ...props },
    global: { stubs: STUBS },
  })

  it('opens on the right; reducing keeps Claude writing, with the percentage in a floating button', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] })
    ready()
    let resolve!: (v: unknown) => void
    http.post.mockReturnValueOnce(new Promise(r => { resolve = r }) as any)
    const wrapper = mountBatch()
    expect(wrapper.find('.ai-dialog--right').exists()).toBe(true)

    await buttonByText(wrapper, 'Rédiger les 3 leçons')!.trigger('click')
    // La croix réduit au lieu d'être bloquée.
    const cross = wrapper.get('.ai-dialog-close')
    expect(cross.attributes('disabled')).toBeUndefined()
    expect(cross.attributes('aria-label')).toBe('Réduire : Claude continue de travailler')
    expect(flat(wrapper.text())).toContain('Vous pouvez réduire ce panneau et continuer à travailler sur le cours')

    await buttonByText(wrapper, 'Réduire et continuer')!.trigger('click')
    expect(wrapper.emitted('close')).toHaveLength(1)
    await wrapper.setProps({ open: false })
    expect(wrapper.find('.ai-dialog').exists()).toBe(false)

    // 25 s sur la première leçon (sur 3) : 60 % de la leçon, soit 20 % du tout.
    await vi.advanceTimersByTimeAsync(25_000)
    const float = wrapper.get('.ai-float')
    expect(float.classes()).toContain('ai-float--running')
    expect(flat(float.text())).toContain('20 %')
    expect(flat(float.text())).toContain('Claude rédige les leçons')
    expect(flat(float.text())).toContain('Leçon 1 sur 3')
    expect(flat(float.attributes('aria-label')!)).toBe('Claude rédige les leçons · 20 % · Leçon 1 sur 3. Afficher le panneau.')

    await float.trigger('click')
    expect(wrapper.emitted('reopen')).toHaveLength(1)
    await wrapper.setProps({ open: true })
    expect(wrapper.find('.ai-float').exists()).toBe(false)
    expect(flat(wrapper.text())).toContain('Leçon 1 sur 3')
    // Le temps écoulé continue (il ne repart pas de zéro à la réouverture).
    expect(wrapper.get('.ai-progress-time').text()).toBe('25 s')

    resolve(ok(18))
    await flushPromises()
  })

  it('finished while reduced: the floating button says so, and reopening shows the result', async () => {
    ready()
    http.post.mockResolvedValueOnce(ok(18)).mockResolvedValueOnce(ok(16)).mockResolvedValueOnce(ok(14))
    const wrapper = mountBatch()
    await buttonByText(wrapper, 'Rédiger les 3 leçons')!.trigger('click')
    await wrapper.setProps({ open: false })
    await flushPromises()

    const float = wrapper.get('.ai-float')
    expect(float.classes()).toContain('ai-float--done')
    expect(flat(float.text())).toContain('Leçons rédigées')
    expect(flat(float.text())).toContain('3 sur 3 · Voir le détail')

    await wrapper.setProps({ open: true })
    expect(flat(wrapper.get('[role="status"].ai-alert').text())).toContain('3 leçons rédigées sur 3.')
    expect(wrapper.find('.ai-float').exists()).toBe(false)

    // Fermé puis rouvert ensuite : nouveau départ.
    await buttonByText(wrapper, 'Fermer')!.trigger('click')
    await wrapper.setProps({ open: false })
    await wrapper.setProps({ open: true })
    expect(buttonByText(wrapper, 'Rédiger les 3 leçons')).toBeTruthy()
  })

  it('stopped for lack of credits while reduced: warning button', async () => {
    ready(2)
    let resolve!: (v: unknown) => void
    http.post.mockReturnValueOnce(new Promise(r => { resolve = r }) as any)
    const wrapper = mountBatch()
    await buttonByText(wrapper, 'Rédiger les 3 leçons')!.trigger('click')
    await wrapper.setProps({ open: false })
    resolve(ok(0))
    await flushPromises()
    const float = wrapper.get('.ai-float')
    expect(float.classes()).toContain('ai-float--warn')
    expect(flat(float.text())).toContain('Rédaction arrêtée')
    expect(flat(float.text())).toContain('1 sur 3 · Voir le détail')
  })

  it('leaves aside a lesson filled or removed meanwhile, without asking Claude for it', async () => {
    ready()
    http.post.mockResolvedValueOnce(ok(18)).mockResolvedValueOnce(ok(16))
    const wrapper = mountBatch({ isPending: (l: BatchLesson) => l.key !== '0:2' })
    await buttonByText(wrapper, 'Rédiger les 3 leçons')!.trigger('click')
    await flushPromises()
    expect(http.post).toHaveBeenCalledTimes(2)
    expect(wrapper.emitted('written')!.map(e => (e[0] as any).key)).toEqual(['0:1', '0:3'])
    expect(flat(wrapper.get('[role="status"].ai-alert').text()))
      .toContain('2 leçons rédigées sur 3. 1 leçon laissée de côté : remplie ou supprimée pendant la rédaction.')
  })

  it('never overwrites a lesson typed in while Claude was writing it', async () => {
    ready()
    http.post.mockResolvedValue(ok(18))
    let checks = 0
    // Leçon 1 : encore vide avant l'envoi, remplie par le professeur pendant la rédaction.
    const isPending = (l: BatchLesson) => (l.key === '0:1' ? (checks++ === 0) : true)
    const wrapper = mountBatch({ isPending })
    await buttonByText(wrapper, 'Rédiger les 3 leçons')!.trigger('click')
    await flushPromises()
    expect(http.post).toHaveBeenCalledTimes(3)
    expect(wrapper.emitted('written')!.map(e => (e[0] as any).key)).toEqual(['0:2', '0:3'])
  })

  it('stops after the current lesson when the page is left', async () => {
    ready()
    let resolve!: (v: unknown) => void
    http.post.mockReturnValueOnce(new Promise(r => { resolve = r }) as any)
    const wrapper = mountBatch()
    await buttonByText(wrapper, 'Rédiger les 3 leçons')!.trigger('click')
    expect((wrapper.vm as any).running).toBe(true)
    wrapper.unmount()
    resolve(ok(18))
    await flushPromises()
    expect(http.post).toHaveBeenCalledTimes(1)
  })
})

describe('leçons retrouvées dans le formulaire pendant la rédaction', () => {
  const form = (): CourseFormLike => reactive({
    title: 'T', short_description: '', description: '', category: '', level: 'beginner', objectives: [], prerequisites: [],
    sections: [{ title: 'S', lessons: [{ title: 'L1', type: 'text', content: '' }] }],
  }) as CourseFormLike

  it('finds the lesson itself after another lesson was added before it', () => {
    const f = form()
    const [item] = emptyTextLessons(f)
    f.sections[0].lessons.unshift({ title: 'Nouvelle', type: 'text', content: '' })
    expect(item.key).toBe('0:0')
    expect(findBatchLesson(f, item)).toBe(f.sections[0].lessons[1])
    expect(isBatchLessonPending(f, item)).toBe(true)
  })

  it('is no longer pending once filled, changed to a video, or removed', () => {
    const f = form()
    const [item] = emptyTextLessons(f)
    f.sections[0].lessons[0].content = '<p>Mon texte</p>'
    expect(isBatchLessonPending(f, item)).toBe(false)
    f.sections[0].lessons[0].content = ''
    f.sections[0].lessons[0].type = 'video'
    expect(isBatchLessonPending(f, item)).toBe(false)
    f.sections[0].lessons.splice(0, 1)
    expect(findBatchLesson(f, item)).toBeNull()
  })
})

describe('rédiger l’article : panneau réductible', () => {
  const article = { title: 'Prier avec les Psaumes', description: 'Une courte description.', content_body: '<p>Texte</p>', tags: ['psaumes'] }
  const mountArticle = () => mount(AiArticleDialog, {
    props: { open: true, initialTopic: 'Prier avec les Psaumes' },
    global: { stubs: STUBS },
  })

  it('reduced while writing: floating progress, then « Article prêt » and the preview on reopening', async () => {
    ready()
    let resolve!: (v: unknown) => void
    http.post.mockReturnValueOnce(new Promise(r => { resolve = r }) as any)
    const wrapper = mountArticle()
    expect(wrapper.find('.ai-dialog--right').exists()).toBe(true)

    await wrapper.get('#ai-article-form').trigger('submit')
    expect(flat(wrapper.text())).toContain('Vous pouvez réduire ce panneau et continuer votre travail')
    await buttonByText(wrapper, 'Réduire et continuer')!.trigger('click')
    expect(wrapper.emitted('close')).toHaveLength(1)
    await wrapper.setProps({ open: false })
    expect(flat(wrapper.get('.ai-float').text())).toContain('Claude rédige l’article')

    resolve({ data: { action: 'article', credits_spent: 3, balance: 17, result: article } })
    await flushPromises()
    const float = wrapper.get('.ai-float')
    expect(float.classes()).toContain('ai-float--done')
    expect(flat(float.text())).toContain('Article prêt')
    expect(flat(float.text())).toContain('Voir l’article proposé')

    await float.trigger('click')
    expect(wrapper.emitted('reopen')).toHaveLength(1)
    await wrapper.setProps({ open: true })
    expect(wrapper.find('.ai-float').exists()).toBe(false)
    expect(wrapper.get('.ai-article-preview h2').text()).toBe('Prier avec les Psaumes')
    expect(buttonByText(wrapper, 'Utiliser cet article')).toBeTruthy()
  })

  it('an error while reduced is shown on the button and kept on reopening', async () => {
    ready()
    let reject!: (e: unknown) => void
    http.post.mockReturnValueOnce(new Promise((_, r) => { reject = r }) as any)
    const wrapper = mountArticle()
    await wrapper.get('#ai-article-form').trigger('submit')
    await wrapper.setProps({ open: false })
    reject(Object.assign(new Error('502'), { isAxiosError: true, response: { status: 502, data: { code: 'AI_FAILED' } } }))
    await flushPromises()
    const float = wrapper.get('.ai-float')
    expect(float.classes()).toContain('ai-float--warn')
    expect(flat(float.text())).toContain('Rédaction interrompue')
    await wrapper.setProps({ open: true })
    expect(wrapper.get('[role="alert"]').text()).toContain("Claude n'a pas répondu correctement. Aucun crédit n'a été débité.")
  })
})
