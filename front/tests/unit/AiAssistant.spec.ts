// Assistant IA (Claude) : service, solde, boutons, aperçus et rédaction en série.
// Aucun appel réseau : le client HTTP est simulé.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import apiClient from '../../src/services/api/index'
import {
  aiErrorInfo, academyDate, approxUsd, fcfa, generateWithAi, importAiPhoto, updateAdminAiCosts,
  type AiAccount, type CoursePlanResult,
} from '../../src/services/api/ai'
import { useAiStore } from '../../src/stores/aiAssistant'
import AiButton from '../../src/components/ai/AiButton.vue'
import AiBalanceBar from '../../src/components/ai/AiBalanceBar.vue'
import AiFieldEditButton from '../../src/components/ai/AiFieldEditButton.vue'
import AiLessonDialog from '../../src/components/ai/AiLessonDialog.vue'
import AiBatchLessonsDialog from '../../src/components/ai/AiBatchLessonsDialog.vue'
import AiQuizDialog from '../../src/components/ai/AiQuizDialog.vue'
import AiDialog from '../../src/components/ai/AiDialog.vue'
import AiSectionEditDialog from '../../src/components/ai/AiSectionEditDialog.vue'
import AiPhotoDialog from '../../src/components/ai/AiPhotoDialog.vue'
import { applyCoursePlan, emptyTextLessons, type CourseFormLike } from '../../src/components/ai/courseEditorAi'

vi.mock('../../src/services/api/index', () => ({
  default: { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() },
}))
vi.mock('../../src/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 1 } }) }))

const http = vi.mocked(apiClient)
/** Espaces normales à la place des insécables (« 5 000 FCFA », « « Remplacer » »). */
const flat = (text: string) => text.replace(/\s+/g, ' ').trim()
/** Texte affiché, un espace entre les éléments (Vue retire les blancs entre les balises). */
const shown = (wrapper: any) => {
  const parts: string[] = []
  const walk = (node: Node) => {
    if (node.nodeType === Node.TEXT_NODE) parts.push(node.textContent || '')
    else node.childNodes.forEach(walk)
  }
  walk(wrapper.element)
  return flat(parts.join(' '))
}
const httpError = (status: number, data: Record<string, unknown> = {}) => Object.assign(new Error(String(status)), {
  isAxiosError: true, response: { status, data },
})
const COSTS = { course_plan: 3, course_lesson: 2, course_quiz: 2, section_edit: 2, article: 3, field_edit: 1, cover_photo: 1 }
const account = (over: Partial<AiAccount> = {}): AiAccount => ({
  configured: true, photos_configured: true, balance: 18, next_expiry: null, batches: [], costs: { ...COSTS }, actions: [],
  ...over,
})
const STUBS = { teleport: true, RouterLink: { props: ['to'], template: '<a :href="String(to)"><slot /></a>' } }

let ai: ReturnType<typeof useAiStore>
const ready = (over: Partial<AiAccount> = {}) => {
  ai.account = account(over)
  ai.state = 'ready'
  ai.loadedFor = 1 as any
}
const buttonByText = (wrapper: any, text: string) =>
  wrapper.findAll('button').find((b: any) => flat(b.text()).includes(text))

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
  ai = useAiStore()
})

describe('service de l’assistant', () => {
  it('sends the action and its input to /ai/generate, with a long waiting time', async () => {
    http.post.mockResolvedValue({ data: { action: 'field_edit', result: { value: 'Nouveau' }, credits_spent: 1, balance: 17 } })
    const res = await generateWithAi('field_edit', {
      field: { label: 'Titre', format: 'text', value: 'Ancien' }, instruction: 'Plus court', context: { kind: 'course' },
    })
    expect(http.post).toHaveBeenCalledWith('/ai/generate', {
      action: 'field_edit',
      input: { field: { label: 'Titre', format: 'text', value: 'Ancien' }, instruction: 'Plus court', context: { kind: 'course' } },
    }, { timeout: 180_000 })
    expect(res.balance).toBe(17)
  })

  it('imports a photo by its id and saves the costs under « costs »', async () => {
    http.post.mockResolvedValue({ data: { url: 'u', credit: 'c', credits_spent: 1, balance: 3 } })
    http.put.mockResolvedValue({ data: [] })
    await importAiPhoto(42)
    await updateAdminAiCosts({ field_edit: 2 })
    expect(http.post).toHaveBeenCalledWith('/ai/photos/import', { photo_id: 42 }, { timeout: 120_000 })
    expect(http.put).toHaveBeenCalledWith('/ai/admin/costs', { costs: { field_edit: 2 } })
  })

  it('keeps the French message of a 402 with the credits needed and left', () => {
    const info = aiErrorInfo(httpError(402, {
      detail: 'Il vous faut 3 crédits, il vous en reste 1. Achetez un abonnement IA pour continuer.',
      code: 'INSUFFICIENT_CREDITS', needed: 3, balance: 1,
    }))
    expect(info).toEqual({
      message: 'Il vous faut 3 crédits, il vous en reste 1. Achetez un abonnement IA pour continuer.',
      code: 'INSUFFICIENT_CREDITS', status: 402, needed: 3, balance: 1,
    })
  })

  it('explains each refusal of Claude when the API gives no message', () => {
    expect(aiErrorInfo(httpError(422, { code: 'AI_REFUSED' })).message)
      .toBe("Claude n'a pas pu traiter cette demande. Aucun crédit n'a été débité.")
    expect(aiErrorInfo(httpError(502, { code: 'AI_FAILED' })).message)
      .toBe("Claude n'a pas répondu correctement. Aucun crédit n'a été débité. Réessayez.")
    expect(flat(aiErrorInfo(httpError(503, { code: 'AI_UNAVAILABLE' })).message))
      .toBe('Le service de rédaction ne répond pas pour le moment. Aucun crédit n’a été débité. Réessayez dans quelques minutes.')
    expect(aiErrorInfo(httpError(403)).message).toBe("Vous n'avez pas accès à l'assistant IA.")
  })

  it('writes amounts, dollars and dates the French way, at the academy time', () => {
    expect(flat(fcfa(5000))).toBe('5 000 FCFA')
    expect(flat(approxUsd(12.4))).toBe('environ 12,40 $')
    // Fin du dernier jour de validité à Porto-Novo (22:59:59Z = 23:59:59 sur place).
    expect(academyDate('2027-03-12T22:59:59Z')).toBe('12/03/2027')
  })
})

describe('solde et coûts', () => {
  it('reads the account once and hides the assistant without the right', async () => {
    http.get.mockRejectedValue(httpError(403, { detail: "Vous n'avez pas le droit d'utiliser l'assistant IA." }))
    await ai.load()
    expect(http.get).toHaveBeenCalledWith('/ai/account')
    expect(ai.state).toBe('forbidden')
    expect(ai.available).toBe(false)
  })

  it('keeps the buttons and open windows while the balance is read again, even if that fails', async () => {
    http.get.mockResolvedValueOnce({ data: account({ balance: 18 }) })
    await ai.load()
    let fail: (e: unknown) => void = () => {}
    http.get.mockReturnValueOnce(new Promise((_, reject) => { fail = reject }) as any)
    const pending = ai.refresh()
    expect(ai.state).toBe('ready')
    expect(ai.available).toBe(true)
    fail(httpError(500))
    await pending
    expect(ai.available).toBe(true)
    expect(ai.balance).toBe(18)
  })

  it('never makes an action free and compares the balance with its cost', () => {
    ready({ balance: 2, costs: { ...COSTS, field_edit: 0 } })
    expect(ai.cost('field_edit')).toBe(1)
    expect(ai.canAfford('course_lesson')).toBe(true)
    expect(ai.canAfford('course_plan')).toBe(false)
    expect(ai.canAfford('course_lesson', 2)).toBe(false)
  })

  it('shows the balance and the purchase link in the editors', () => {
    ready({ balance: 18 })
    const wrapper = mount(AiBalanceBar, { global: { stubs: STUBS } })
    expect(shown(wrapper)).toBe('Rédaction avec Claude · Solde : 18 crédits · Acheter des crédits')
    expect(wrapper.get('a').attributes('href')).toBe('/ai-credits')
  })
})

describe('bouton d’une action', () => {
  const mountButton = (props: Record<string, unknown> = {}) =>
    mount(AiButton, { props: { action: 'course_plan', label: 'Rédiger le plan avec Claude', ...props }, global: { stubs: STUBS } })

  it('shows its cost', () => {
    ready()
    const wrapper = mountButton()
    expect(shown(wrapper.get('button'))).toBe('Rédiger le plan avec Claude 3 crédits')
    expect(wrapper.get('button').attributes('disabled')).toBeUndefined()
  })

  it('is disabled with the reason and the purchase link when the balance is too low', () => {
    ready({ balance: 1 })
    const wrapper = mountButton()
    expect(wrapper.get('button').attributes('disabled')).toBeDefined()
    expect(flat(wrapper.get('.ai-action-hint').text()))
      .toBe('Solde insuffisant : il faut 3 crédits, il vous en reste 1. Acheter des crédits')
  })

  it('does not appear when the assistant is not configured or not allowed', () => {
    ready({ configured: false })
    expect(mountButton().find('button').exists()).toBe(false)
    ai.state = 'forbidden'
    ai.account = null
    expect(mountButton().find('button').exists()).toBe(false)
  })

  it('hides the photo search when Pexels is not configured', () => {
    ready({ photos_configured: false })
    expect(mountButton({ action: 'cover_photo', label: 'Chercher une photo libre' }).find('button').exists()).toBe(false)
  })
})

describe('fenêtre de Claude', () => {
  it('always shows the two notices and the progress while waiting', () => {
    const wrapper = mount(AiDialog, { props: { open: true, title: 'Test', busy: true }, global: { stubs: STUBS } })
    const text = flat(wrapper.text())
    expect(text).toContain('Envoi de votre demande à Claude…')
    expect(text).toContain('Gardez cette fenêtre ouverte : cela peut prendre jusqu’à une minute.')
    expect(wrapper.find('[role="progressbar"]').exists()).toBe(true)
    expect(text).toContain('Le texte proposé par Claude est un brouillon : relisez-le et corrigez-le avant de publier.')
    expect(text).toContain('Ce que vous saisissez est envoyé à Claude (Anthropic) pour la rédaction. Les crédits ne sont débités que si Claude répond.')
  })
})

describe('« Modifier avec Claude » sur un champ', () => {
  const mountField = (value = 'Les psaumes') => mount(AiFieldEditButton, {
    props: { label: 'Titre du cours', format: 'text', value, context: { kind: 'course', title: value } },
    global: { stubs: STUBS },
  })
  const openAndSend = async (wrapper: any, instruction = 'Plus court') => {
    await wrapper.get('.ai-action-btn').trigger('click')
    await wrapper.get('textarea').setValue(instruction)
    await buttonByText(wrapper, 'Envoyer à Claude')!.trigger('click')
    await flushPromises()
  }

  it('is absent on an empty field', () => {
    ready()
    expect(mountField('').find('.ai-action-btn').exists()).toBe(false)
  })

  it('asks what to change before sending anything', async () => {
    ready()
    const wrapper = mountField()
    await openAndSend(wrapper, '  ')
    expect(wrapper.get('.ai-field-error').text()).toBe('Dites à Claude ce qu’il faut changer.')
    expect(http.post).not.toHaveBeenCalled()
  })

  it('shows Before / After and puts the text in the field only on « Remplacer »', async () => {
    ready({ balance: 18 })
    http.post.mockResolvedValue({ data: { action: 'field_edit', result: { value: 'Prier les psaumes' }, credits_spent: 1, balance: 17 } })
    const wrapper = mountField()
    await openAndSend(wrapper)
    expect(ai.balance).toBe(17)
    expect(shown(wrapper.get('.ai-compare'))).toBe('Avant Les psaumes Après Prier les psaumes')
    expect(wrapper.emitted('apply')).toBeUndefined()
    await buttonByText(wrapper, 'Remplacer')!.trigger('click')
    expect(wrapper.emitted('apply')).toEqual([['Prier les psaumes']])
  })

  it('changes nothing on « Garder l’ancien »', async () => {
    ready()
    http.post.mockResolvedValue({ data: { action: 'field_edit', result: { value: 'Autre' }, credits_spent: 1, balance: 17 } })
    const wrapper = mountField()
    await openAndSend(wrapper)
    await buttonByText(wrapper, 'Garder l’ancien')!.trigger('click')
    expect(wrapper.emitted('apply')).toBeUndefined()
    expect(wrapper.find('.ai-compare').exists()).toBe(false)
  })

  it('sends only once on a double click', async () => {
    ready()
    let resolve!: (v: unknown) => void
    http.post.mockReturnValue(new Promise(r => { resolve = r }) as any)
    const wrapper = mountField()
    await wrapper.get('.ai-action-btn').trigger('click')
    await wrapper.get('textarea').setValue('Plus court')
    await buttonByText(wrapper, 'Envoyer à Claude')!.trigger('click')
    expect(buttonByText(wrapper, 'Envoyer à Claude')!.attributes('disabled')).toBeDefined()
    expect(flat(wrapper.text())).toContain('Gardez cette fenêtre ouverte : cela peut prendre jusqu’à une minute.')
    await buttonByText(wrapper, 'Envoyer à Claude')!.element.click()
    await wrapper.vm.$nextTick()
    expect(http.post).toHaveBeenCalledTimes(1)
    resolve({ data: { action: 'field_edit', result: { value: 'X' }, credits_spent: 1, balance: 17 } })
    await flushPromises()
  })

  it('on 402, shows the API message, the purchase link and the new balance', async () => {
    ready({ balance: 5 })
    http.post.mockRejectedValue(httpError(402, {
      detail: 'Il vous faut 1 crédit, il ne vous en reste aucun. Achetez un abonnement IA pour continuer.',
      code: 'INSUFFICIENT_CREDITS', needed: 1, balance: 0,
    }))
    const wrapper = mountField()
    await openAndSend(wrapper)
    expect(flat(wrapper.get('[role="alert"]').text()))
      .toBe('Il vous faut 1 crédit, il ne vous en reste aucun. Achetez un abonnement IA pour continuer. Acheter des crédits')
    expect(ai.balance).toBe(0)
    expect(wrapper.emitted('apply')).toBeUndefined()
  })

  it('on 422, shows the refusal and keeps the balance', async () => {
    ready({ balance: 5 })
    http.post.mockRejectedValue(httpError(422, {
      detail: "Claude n'a pas pu traiter cette demande. Aucun crédit n'a été débité.", code: 'AI_REFUSED',
    }))
    const wrapper = mountField()
    await openAndSend(wrapper)
    expect(wrapper.get('[role="alert"]').text()).toBe("Claude n'a pas pu traiter cette demande. Aucun crédit n'a été débité.")
    expect(ai.balance).toBe(5)
  })

  it('on 503 « not configured », the buttons disappear', async () => {
    ready()
    http.post.mockRejectedValue(httpError(503, {
      detail: "L'assistant IA n'est pas encore disponible.", code: 'AI_NOT_CONFIGURED',
    }))
    const wrapper = mountField()
    await openAndSend(wrapper)
    expect(ai.available).toBe(false)
    expect(wrapper.find('.ai-action-btn').exists()).toBe(false)
  })
})

describe('rédaction d’une leçon', () => {
  it('shows a preview, cleans the HTML, and applies only on « Utiliser ce texte »', async () => {
    ready()
    http.post.mockResolvedValue({ data: {
      action: 'course_lesson', credits_spent: 2, balance: 16,
      result: { content_body: '<h2>Prier</h2><p>Texte</p><script>alert(1)</script><img src=x onerror="alert(1)">', duration: '15 min' },
    } })
    const wrapper = mount(AiLessonDialog, {
      props: { open: true, course: { title: 'Les psaumes' }, sectionTitle: 'Introduction', lessonTitle: 'Prier', otherLessons: [], hasContent: false },
      global: { stubs: STUBS },
    })
    await wrapper.get('#ai-lesson-form').trigger('submit')
    await flushPromises()
    const html = wrapper.get('.ai-preview').html()
    expect(html).toContain('<h2>Prier</h2>')
    expect(html).not.toContain('script')
    expect(html).not.toContain('onerror')
    expect(wrapper.emitted('apply')).toBeUndefined()
    await buttonByText(wrapper, 'Ignorer')!.trigger('click')
    expect(wrapper.emitted('apply')).toBeUndefined()
    expect(wrapper.emitted('close')).toHaveLength(1)
  })

  it('gives the text to the editor on « Utiliser ce texte »', async () => {
    ready()
    http.post.mockResolvedValue({ data: {
      action: 'course_lesson', credits_spent: 2, balance: 16, result: { content_body: '<p>Texte</p>', duration: '15 min' },
    } })
    const wrapper = mount(AiLessonDialog, {
      props: { open: true, course: { title: 'Les psaumes' }, sectionTitle: 'Introduction', lessonTitle: 'Prier', hasContent: true },
      global: { stubs: STUBS },
    })
    await wrapper.get('#ai-lesson-form').trigger('submit')
    await flushPromises()
    expect(flat(wrapper.text())).toContain('Ce texte remplacera le contenu actuel de la leçon.')
    await buttonByText(wrapper, 'Utiliser ce texte')!.trigger('click')
    expect(wrapper.emitted('apply')).toEqual([[{ content_body: '<p>Texte</p>', duration: '15 min' }]])
  })
})

describe('questions de quiz', () => {
  it('adds only the ticked questions', async () => {
    ready()
    const q = (text: string) => ({ question_text: text, question_type: 'multiple_choice', points: 1,
      options: [{ text: 'Oui', is_correct: true }, { text: 'Non', is_correct: false }] })
    http.post.mockResolvedValue({ data: { action: 'course_quiz', credits_spent: 2, balance: 16,
      result: { questions: [q('Q1'), q('Q2'), q('Q3')] } } })
    const wrapper = mount(AiQuizDialog, {
      props: { open: true, courseTitle: 'Les psaumes',
        sources: [{ key: 'section', label: 'Cette section (1 texte rédigé)', lessons: [{ title: 'L1', content: 'Texte' }] }] },
      global: { stubs: STUBS },
    })
    await wrapper.get('#ai-quiz-form').trigger('submit')
    await flushPromises()
    const boxes = wrapper.findAll('.ai-quiz-list input[type="checkbox"]')
    expect(boxes.length).toBe(3)
    await boxes[1].setValue(false)
    await buttonByText(wrapper, 'Ajouter les 2 questions cochées')!.trigger('click')
    const applied = wrapper.emitted('apply')![0][0] as Array<{ question_text: string }>
    expect(applied.map(x => x.question_text)).toEqual(['Q1', 'Q3'])
  })
})

describe('modifier une section', () => {
  const section = { title: 'Introduction', text_content: '<p>Intro</p>', lessons: [{ title: 'L1', content_body: '<p>A</p>' }, { title: 'L2', content_body: '' }] }
  const mountSection = () => mount(AiSectionEditDialog, {
    props: { open: true, course: { title: 'Les psaumes' }, section }, global: { stubs: STUBS },
  })
  const send = async (wrapper: any) => {
    await wrapper.get('#ai-section-instruction').setValue('Ajouter un exemple')
    await buttonByText(wrapper, 'Envoyer à Claude')!.trigger('click')
    await flushPromises()
  }

  it('does not use an answer that drops or adds lessons', async () => {
    ready()
    http.post.mockResolvedValue({ data: { action: 'section_edit', credits_spent: 2, balance: 16,
      result: { section: { title: 'Introduction', text_content: '<p>Intro</p>', lessons: [{ title: 'L1', content_body: '<p>A</p>' }] } } } })
    const wrapper = mountSection()
    await send(wrapper)
    expect(flat(wrapper.text())).toContain('La réponse de Claude ne garde pas les mêmes leçons : elle n’est pas utilisée. Réessayez.')
    expect(buttonByText(wrapper, 'Remplacer')).toBeUndefined()
  })

  it('gives the new texts to the editor on « Remplacer »', async () => {
    ready()
    const edited = { title: 'Introduction', text_content: '<p>Intro, avec David</p>',
      lessons: [{ title: 'L1', content_body: '<p>A, avec David</p>' }, { title: 'L2', content_body: '' }] }
    http.post.mockResolvedValue({ data: { action: 'section_edit', credits_spent: 2, balance: 16, result: { section: edited } } })
    const wrapper = mountSection()
    await send(wrapper)
    expect(wrapper.emitted('apply')).toBeUndefined()
    await buttonByText(wrapper, 'Remplacer')!.trigger('click')
    expect(wrapper.emitted('apply')).toEqual([[edited]])
  })
})

describe('photo libre (Pexels)', () => {
  const photo = { id: 9, thumb: 't.jpg', preview: 'p.jpg', width: 800, height: 600, photographer: 'Ama', photographer_url: '#', pexels_url: '#', alt: 'Bible' }

  it('searches for free, then imports the chosen photo for 1 credit', async () => {
    ready({ balance: 5 })
    http.get.mockResolvedValue({ data: { photos: [photo], page: 1, has_more: false, cost: 1 } })
    http.post.mockResolvedValue({ data: { url: 'http://x/media/a.jpg', credit: 'Photo : Ama sur Pexels', credits_spent: 1, balance: 4 } })
    const wrapper = mount(AiPhotoDialog, { props: { open: true, query: 'Bible' }, global: { stubs: STUBS } })
    await flushPromises()
    expect(http.get).toHaveBeenCalledWith('/ai/photos/search', { params: { q: 'Bible', page: 1 } })
    expect(ai.balance).toBe(5)
    await wrapper.get('.ai-photo').trigger('click')
    await buttonByText(wrapper, 'Utiliser cette photo')!.trigger('click')
    await flushPromises()
    expect(wrapper.emitted('apply')).toEqual([[{ url: 'http://x/media/a.jpg', credit: 'Photo : Ama sur Pexels' }]])
    expect(ai.balance).toBe(4)
  })

  it('says that nothing was debited when the import fails', async () => {
    ready({ balance: 5 })
    http.get.mockResolvedValue({ data: { photos: [photo], page: 1, has_more: false, cost: 1 } })
    http.post.mockRejectedValue(httpError(502, { code: 'PHOTO_FAILED',
      detail: "La photo n'a pas pu être importée. Aucun crédit n'a été débité. Réessayez ou choisissez une autre photo." }))
    const wrapper = mount(AiPhotoDialog, { props: { open: true, query: 'Bible' }, global: { stubs: STUBS } })
    await flushPromises()
    await wrapper.get('.ai-photo').trigger('click')
    await buttonByText(wrapper, 'Utiliser cette photo')!.trigger('click')
    await flushPromises()
    expect(wrapper.get('[role="alert"]').text())
      .toBe("La photo n'a pas pu être importée. Aucun crédit n'a été débité. Réessayez ou choisissez une autre photo.")
    expect(wrapper.emitted('apply')).toBeUndefined()
    expect(ai.balance).toBe(5)
  })
})

describe('rédiger toutes les leçons vides', () => {
  const lessons = [1, 2, 3].map(i => ({ key: `0:${i}`, sectionTitle: 'S', lessonTitle: `Leçon ${i}`, otherLessons: [] }))
  const mountBatch = () => mount(AiBatchLessonsDialog, {
    props: { open: true, course: { title: 'Les psaumes' }, lessons },
    global: { stubs: STUBS },
  })
  const ok = (balance: number) => ({ data: { action: 'course_lesson', credits_spent: 2, balance, result: { content_body: '<p>T</p>', duration: '' } } })

  it('says how many lessons the balance allows', () => {
    ready({ balance: 5 })
    expect(flat(mountBatch().text())).toContain('Votre solde (5 crédits) permet d’en rédiger 2')
  })

  it('stops cleanly when the credits run out (402 in the middle)', async () => {
    ready({ balance: 10 })
    http.post
      .mockResolvedValueOnce(ok(8))
      .mockRejectedValueOnce(httpError(402, { detail: 'Il vous faut 2 crédits, il vous en reste 1.', code: 'INSUFFICIENT_CREDITS', needed: 2, balance: 1 }))
    const wrapper = mountBatch()
    await buttonByText(wrapper, 'Rédiger les 3 leçons')!.trigger('click')
    await flushPromises()
    expect(http.post).toHaveBeenCalledTimes(2)
    expect(wrapper.emitted('written')!.map(e => (e[0] as any).key)).toEqual(['0:1'])
    expect(flat(wrapper.get('[role="status"].ai-alert').text())).toContain('1 leçon rédigée sur 3. Rédaction arrêtée : votre solde ne suffit plus.')
    expect(ai.balance).toBe(1)
  })

  it('does not call Claude once the balance is below the cost', async () => {
    ready({ balance: 4 })
    http.post.mockResolvedValueOnce(ok(2)).mockResolvedValueOnce(ok(0))
    const wrapper = mountBatch()
    await buttonByText(wrapper, 'Rédiger les 3 leçons')!.trigger('click')
    await flushPromises()
    expect(http.post).toHaveBeenCalledTimes(2)
    expect(flat(wrapper.text())).toContain('2 leçons rédigées sur 3. Rédaction arrêtée : votre solde ne suffit plus.')
  })

  it('stops after the current lesson on « Arrêter »', async () => {
    ready({ balance: 20 })
    let resolve!: (v: unknown) => void
    http.post.mockReturnValueOnce(new Promise(r => { resolve = r }) as any)
    const wrapper = mountBatch()
    await buttonByText(wrapper, 'Rédiger les 3 leçons')!.trigger('click')
    expect(flat(wrapper.text())).toContain('Leçon 1 sur 3')
    await buttonByText(wrapper, 'Arrêter')!.trigger('click')
    expect(flat(wrapper.text())).toContain('Arrêt après la leçon en cours…')
    resolve(ok(18))
    await flushPromises()
    expect(http.post).toHaveBeenCalledTimes(1)
    expect(flat(wrapper.text())).toContain('1 leçon rédigée sur 3. Rédaction arrêtée à votre demande.')
  })
})

describe('plan du cours dans le formulaire', () => {
  const plan: CoursePlanResult = {
    title: 'Les psaumes', short_description: 'Court', description: 'Long', objectives: ['Prier'], prerequisites: ['Lire'],
    level: 'intermediate', category: 'Bible',
    sections: [{ title: 'Nouvelle', description: 'A < B', lessons: [{ title: 'L1', duration: '10 min' }] }],
  }
  const blank = (s: any) => !s.id && !s.title?.trim() && !(s.lessons ?? []).some((l: any) => l.title?.trim())
  const form = (): CourseFormLike => ({
    title: 'Mon titre', short_description: '', description: '', category: '', level: 'beginner', objectives: [''], prerequisites: [],
    sections: [
      { id: 7, title: 'Déjà là', lessons: [{ title: 'Ancienne', type: 'text', content: '<p>x</p>' }] },
      { title: '', lessons: [{ title: '', type: 'text', content: '' }] },
    ],
  })

  it('fills only the empty fields and never deletes a started section', () => {
    const f = form()
    applyCoursePlan(f, plan, { replaceInfo: false, categories: ['Bible'], isBlankSection: blank })
    expect(f.title).toBe('Mon titre')
    expect(f.short_description).toBe('Court')
    expect(f.objectives).toEqual(['Prier'])
    expect(f.level).toBe('beginner')
    expect(f.category).toBe('Bible')
    expect(f.sections.map(s => s.title)).toEqual(['Déjà là', 'Nouvelle'])
    expect(f.sections[0].lessons[0].content).toBe('<p>x</p>')
    expect(f.sections[1].text_content).toBe('<p>A &lt; B</p>')
    expect(f.sections[1].lessons[0]).toMatchObject({ title: 'L1', type: 'text', content: '' })
    expect(f.sections.map(s => s.order)).toEqual([0, 1])
  })

  it('replaces the filled fields only when asked', () => {
    const f = form()
    applyCoursePlan(f, plan, { replaceInfo: true, categories: [], isBlankSection: blank })
    expect(f.title).toBe('Les psaumes')
    expect(f.level).toBe('intermediate')
    expect(f.category).toBe('') // catégorie inconnue de l'éditeur : ignorée
  })

  it('lists the empty text lessons that have a title', () => {
    const f = form()
    applyCoursePlan(f, plan, { replaceInfo: false, categories: [], isBlankSection: blank })
    expect(emptyTextLessons(f).map(l => [l.key, l.lessonTitle])).toEqual([['1:0', 'L1']])
  })
})
