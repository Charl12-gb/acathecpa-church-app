// Assistant IA dans les éditeurs : article (éditeur de contenu) et questions de quiz.
// Rien n'est enregistré par Claude : le texte accepté va dans le formulaire.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import apiClient from '../../src/services/api/index'
import * as course from '../../src/services/api/course'
import { notifySuccess } from '../../src/services/ui/feedback'
import ContentEditorPage from '../../src/views/dashboard/content/ContentEditorPage.vue'
import CourseTestEditor from '../../src/components/CourseTestEditor.vue'
import { useContentStore } from '../../src/stores/content'
import { useAiStore } from '../../src/stores/aiAssistant'
import { makeRouter } from './helpers'

vi.mock('../../src/services/api/index', () => ({
  default: { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() },
}))
vi.mock('../../src/services/ui/feedback', () => ({
  confirmAction: vi.fn(async () => true), notifySuccess: vi.fn(), notifyError: vi.fn(), notifyInfo: vi.fn(),
}))
vi.mock('../../src/stores/auth', () => ({
  useAuthStore: () => ({ user: { id: 1, role: { name: 'professor' } }, hasMinRole: () => true, isAuthenticated: true }),
}))
vi.mock('../../src/services/api/course', async (importOriginal) => {
  const real = await importOriginal<typeof import('../../src/services/api/course')>()
  return { ...real, getCourseTestBySectionId: vi.fn(), createCourseTest: vi.fn(), updateCourseTest: vi.fn() }
})

const http = vi.mocked(apiClient)
const courseApi = vi.mocked(course)
const flat = (text: string) => text.replace(/\s+/g, ' ').trim()
const ACCOUNT = {
  configured: true, photos_configured: false, balance: 18, next_expiry: null, batches: [], actions: [],
  costs: { course_plan: 3, course_lesson: 2, course_quiz: 2, section_edit: 2, article: 3, field_edit: 1, cover_photo: 1 },
}
const findButton = (root: ParentNode, text: string) =>
  [...root.querySelectorAll('button')].find(b => flat(b.textContent || '').includes(text)) as HTMLButtonElement | undefined

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
  document.body.innerHTML = ''
  window.scrollTo = (() => undefined) as any
  ;(document as any).elementFromPoint = () => null
  Range.prototype.getClientRects = () => ({ length: 0, item: () => null, [Symbol.iterator]: [][Symbol.iterator] }) as any
  Range.prototype.getBoundingClientRect = () => ({ top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0 }) as any
  http.get.mockImplementation((async (url: string) => {
    if (url === '/ai/account') return { data: structuredClone(ACCOUNT) }
    if (url.startsWith('/uploads/rules')) return { data: {} }
    return { data: [] }
  }) as any)
})

describe('article rédigé par Claude', () => {
  const mountNew = async () => {
    const router = await makeRouter(ContentEditorPage, [{ path: '/content/editor/:id?' }, { path: '/my-content' }], '/content/editor')
    const wrapper = mount(ContentEditorPage, { global: { plugins: [router] }, attachTo: document.body })
    await flushPromises()
    return wrapper
  }

  it('fills the title, the description, the text and the tags, without saving', async () => {
    const save = vi.spyOn(useContentStore(), 'saveContent')
    http.post.mockResolvedValue({ data: { action: 'article', credits_spent: 3, balance: 15, result: {
      title: 'Prier avec les Psaumes', description: 'Une prière pour chaque jour.',
      content_body: '<h2>Pourquoi prier</h2><p>Texte</p>', tags: ['psaumes', ' prière '],
    } } })
    const wrapper = await mountNew()
    expect(flat(wrapper.get('.ai-balance').text())).toContain('18 crédits')
    findButton(document.body, 'Rédiger l’article avec Claude')!.click()
    await flushPromises()
    const topic = document.getElementById('ai-article-topic') as HTMLTextAreaElement
    topic.value = 'Prier avec les Psaumes'
    topic.dispatchEvent(new Event('input'))
    document.getElementById('ai-article-form')!.dispatchEvent(new Event('submit'))
    await flushPromises()
    expect(http.post).toHaveBeenCalledWith('/ai/generate', expect.objectContaining({ action: 'article' }), expect.anything())
    findButton(document.body, 'Utiliser cet article')!.click()
    await flushPromises()
    expect((document.getElementById('content-title') as HTMLInputElement).value).toBe('Prier avec les Psaumes')
    expect((document.getElementById('content-description') as HTMLTextAreaElement).value).toBe('Une prière pour chaque jour.')
    expect(flat(wrapper.get('.tags-list').text())).toBe('psaumes prière')
    expect(notifySuccess).toHaveBeenCalledWith('Article ajouté à l’éditeur. Relisez-le, puis enregistrez-le.')
    expect(save).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('offers no AI for a podcast', async () => {
    const wrapper = await mountNew()
    await wrapper.get('input[value="podcast"]').setValue(true)
    expect(wrapper.find('.ai-balance').exists()).toBe(false)
    expect(findButton(document.body, 'avec Claude')).toBeUndefined()
    wrapper.unmount()
  })
})

describe('questions proposées par Claude dans le quiz', () => {
  it('adds the kept questions, a Vrai / Faux one as Vrai/Faux, without saving', async () => {
    courseApi.getCourseTestBySectionId.mockResolvedValue({
      id: 7, title: 'Quiz', description: '', duration_minutes: null, passing_score: 0, max_attempts: null, questions: [],
    } as any)
    http.post.mockResolvedValue({ data: { action: 'course_quiz', credits_spent: 2, balance: 16, result: { questions: [
      { question_text: 'David a écrit tous les psaumes.', question_type: 'multiple_choice', points: 1,
        options: [{ text: 'Vrai', is_correct: false }, { text: 'Faux', is_correct: true }] },
      { question_text: 'Combien de psaumes ?', question_type: 'multiple_choice', points: 1,
        options: [{ text: '100', is_correct: false }, { text: '150', is_correct: true }] },
      { question_text: 'Quel psaume vous touche ?', question_type: 'essay', points: 1, options: null },
    ] } } })
    await useAiStore().load() // chargé par l'éditeur de cours, parent du quiz
    const wrapper = mount(CourseTestEditor, {
      props: { sectionId: 4, aiCourseTitle: 'Les psaumes',
        aiSources: [{ key: 'section', label: 'Cette section (1 texte rédigé)', lessons: [{ title: 'L1', content: 'Texte' }] }] },
      attachTo: document.body,
    })
    await flushPromises()
    findButton(document.body, 'Proposer des questions avec Claude')!.click()
    await flushPromises()
    document.getElementById('ai-quiz-form')!.dispatchEvent(new Event('submit'))
    await flushPromises()
    findButton(document.body, 'Ajouter les 3 questions cochées')!.click()
    await flushPromises()
    const titles = [...document.querySelectorAll('.course-test-modal h6')].map(h => h.textContent).filter(t => t?.startsWith('Question '))
    expect(titles).toEqual(['Question 1 (Vrai/Faux)', 'Question 2 (Choix multiple)', 'Question 3 (Réponse libre)'])
    expect((document.querySelector('#q_0_false') as HTMLInputElement).checked).toBe(true)
    expect(notifySuccess).toHaveBeenCalledWith('3 questions ajoutées. Relisez-les, puis cliquez sur « Mettre à jour ».'.replace(/« /g, '« ').replace(/ »/g, ' »'))
    expect(courseApi.updateCourseTest).not.toHaveBeenCalled()
    expect(courseApi.createCourseTest).not.toHaveBeenCalled()
    wrapper.unmount()
  })
})
