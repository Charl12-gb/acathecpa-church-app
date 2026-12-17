// Création de cours : enregistrement automatique du brouillon (serveur + copie
// sur l'appareil), reprise d'un brouillon retrouvé, bouton « + » des catégories,
// et progression affichée pendant que Claude travaille.
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises, type VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import CourseEditorPage from '../../src/views/dashboard/professor/CourseEditorPage.vue'
import NewCategoryDialog from '../../src/components/NewCategoryDialog.vue'
import AiProgress from '../../src/components/ai/AiProgress.vue'
import * as course from '../../src/services/api/course'
import * as category from '../../src/services/api/category'
import { confirmAction, notifySuccess } from '../../src/services/ui/feedback'
import { useAuthStore } from '../../src/stores/auth'
import { makeRouter } from './helpers'

vi.mock('../../src/services/api', () => ({ default: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() } }))
vi.mock('../../src/services/ui/feedback', () => ({
  confirmAction: vi.fn(async () => true), notifySuccess: vi.fn(), notifyError: vi.fn(), notifyInfo: vi.fn(),
}))
vi.mock('../../src/services/api/category', () => ({
  getCategories: vi.fn(async () => [{ id: 1, name: 'Apologétique' }, { id: 2, name: 'Discipulat' }]),
  createCategory: vi.fn(),
}))
vi.mock('../../src/services/api/course', async (importOriginal) => {
  const real = await importOriginal<typeof import('../../src/services/api/course')>()
  return {
    ...real,
    getCourseById: vi.fn(), createCourse: vi.fn(), updateCourse: vi.fn(), publishCourse: vi.fn(),
    createCourseSection: vi.fn(), updateCourseSection: vi.fn(), deleteCourseSection: vi.fn(),
    createCourseLesson: vi.fn(), updateCourseLesson: vi.fn(), deleteCourseLesson: vi.fn(),
  }
})

const api = vi.mocked(course)
const categories = vi.mocked(category)
const KEY_NEW = 'acathecpa.brouillon.v1.cours.3.nouveau'
const KEY_9 = 'acathecpa.brouillon.v1.cours.3.9'
const stubs = { ContentEditor: true, FileUploader: true, PageLoader: true }

const existing = () => ({
  id: 9, title: 'Les Psaumes', description: '', price: 0, is_free: true, short_description: null, image_url: null,
  objectives: ['Prier'], prerequisites: [], status: 'draft', points_required_for_certificate: null,
  category: 'Apologétique', level: 'beginner', instructor_id: 3,
  sections: [{
    id: 21, title: 'Louange', order: 0, content_type: 'text', video_url: null, text_content: '<p>Texte</p>', test: { id: 5, questions: [{}] },
    lessons: [{ id: 31, title: 'Psaume 1', type: 'text', duration: '', content_body: '<p>Heureux</p>', order: 0 }],
  }],
})

const loginAs = (role: 'professor' | 'admin') => {
  const auth = useAuthStore()
  auth.user = { id: 3, email: 'prof@acathecpa.test', name: 'Aminata Diallo', role: { name: role } } as any
  ;(auth as any).token = 'x'
}

let mounted: VueWrapper | null = null
const mountAt = async (path: string) => {
  const router = await makeRouter(CourseEditorPage, [{ path: '/course-editor/:id?' }, { path: '/manage-courses' }], path)
  mounted = mount(CourseEditorPage, { global: { plugins: [router], stubs } })
  await flushPromises()
  return { wrapper: mounted, router, vm: mounted.vm as any }
}

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  vi.clearAllMocks()
  window.scrollTo = (() => undefined) as any
  api.updateCourse.mockResolvedValue({} as any)
  api.updateCourseSection.mockResolvedValue({} as any)
  api.updateCourseLesson.mockResolvedValue({} as any)
})
afterEach(() => {
  mounted?.unmount()
  mounted = null
  vi.useRealTimers()
})

describe('enregistrement automatique du brouillon', () => {
  it('creates the draft once step 1 is filled, a few seconds after the last change', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval', 'Date'] })
    loginAs('professor')
    api.createCourse.mockResolvedValue({ id: 40, status: 'draft' } as any)
    const { vm, router, wrapper } = await mountAt('/course-editor')

    vm.courseForm.title = 'Les Psaumes'
    await flushPromises()
    await vi.advanceTimersByTimeAsync(3500)
    expect(api.createCourse).not.toHaveBeenCalled() // pas encore de catégorie ni de prix
    expect(JSON.parse(localStorage.getItem(KEY_NEW)!).data.form.title).toBe('Les Psaumes') // mais gardé sur l'appareil
    expect(wrapper.get('.autosave-chip').text()).toContain('Gardé sur cet appareil')

    Object.assign(vm.courseForm, { category: 'Apologétique', is_free: true })
    await flushPromises()
    await vi.advanceTimersByTimeAsync(1000)
    expect(api.createCourse).not.toHaveBeenCalled() // on attend la fin de la saisie
    await vi.advanceTimersByTimeAsync(2500)
    await flushPromises()
    expect(api.createCourse).toHaveBeenCalledTimes(1)
    expect(api.createCourse).toHaveBeenCalledWith(expect.objectContaining({ title: 'Les Psaumes', status: 'draft' }))
    expect(router.currentRoute.value.fullPath).toBe('/course-editor/40')
    expect(notifySuccess).toHaveBeenCalledWith('Votre cours est enregistré en brouillon : vous le retrouverez dans « Mes cours ».')
    expect(localStorage.getItem(KEY_NEW)).toBeNull()
    expect(wrapper.get('.autosave-chip').text()).toMatch(/^Brouillon enregistré à \d+ h \d\d/)

    // Une autre modification met à jour le même cours.
    vm.courseForm.title = 'Les Psaumes de David'
    await flushPromises()
    await vi.advanceTimersByTimeAsync(3500)
    await flushPromises()
    expect(api.createCourse).toHaveBeenCalledTimes(1)
    expect(api.updateCourse).toHaveBeenCalledWith(40, expect.objectContaining({ title: 'Les Psaumes de David' }))
  })

  it('saves at each step, and sends only what changed', async () => {
    loginAs('professor')
    api.getCourseById.mockResolvedValue(existing() as any)
    const { vm } = await mountAt('/course-editor/9')

    vm.courseForm.sections[0].lessons[0].title = 'Psaume 1 : les deux chemins'
    await vm.nextStep()
    await flushPromises()
    expect(api.updateCourseLesson).toHaveBeenCalledTimes(1)
    expect(api.updateCourseLesson).toHaveBeenCalledWith(31, expect.objectContaining({ title: 'Psaume 1 : les deux chemins' }))
    expect(api.updateCourse).not.toHaveBeenCalled()
    expect(api.updateCourseSection).not.toHaveBeenCalled()
    expect(localStorage.getItem(KEY_9)).toBeNull() // tout est sur le serveur
  })

  it('skips an unfinished lesson, says so, and keeps it on the device', async () => {
    loginAs('professor')
    api.getCourseById.mockResolvedValue(existing() as any)
    api.createCourseLesson.mockResolvedValue({ id: 32 } as any)
    const { vm, wrapper } = await mountAt('/course-editor/9')

    vm.courseForm.sections[0].lessons.push(
      { title: '', type: 'text', duration: '', content: '<p>Sans titre</p>', order: 1 },
      { title: 'Psaume 2', type: 'text', duration: '', content: '<p>Pourquoi</p>', order: 2 },
    )
    await vm.flushAutosave()
    await flushPromises()
    expect(api.createCourseLesson).toHaveBeenCalledTimes(1)
    expect(api.createCourseLesson).toHaveBeenCalledWith(21, expect.objectContaining({ title: 'Psaume 2' }))
    expect(wrapper.get('.autosave-chip').text()).toContain('Brouillon enregistré en partie')
    expect(wrapper.get('.autosave-chip').attributes('title')).toContain('la leçon 2 de la section 1 (titre manquant)')
    expect(localStorage.getItem(KEY_9)).not.toBeNull()
  })

  it('never changes a published course on its own', async () => {
    loginAs('professor')
    api.getCourseById.mockResolvedValue({ ...existing(), status: 'published' } as any)
    const { vm } = await mountAt('/course-editor/9')
    vm.courseForm.title = 'Nouveau titre'
    await vm.flushAutosave()
    await vm.nextStep()
    await flushPromises()
    expect(api.updateCourse).not.toHaveBeenCalled()
    expect(api.updateCourseLesson).not.toHaveBeenCalled()
  })

  it('shows the failure, keeps the copy, and retries on demand', async () => {
    loginAs('professor')
    api.getCourseById.mockResolvedValue(existing() as any)
    api.updateCourse.mockRejectedValueOnce({ isAxiosError: true, response: { status: 500, data: {} } })
    const { vm, wrapper } = await mountAt('/course-editor/9')
    vm.courseForm.title = 'Les Psaumes de David'
    await vm.flushAutosave()
    await flushPromises()
    expect(wrapper.get('.autosave-chip').text()).toContain('Brouillon non enregistré')
    expect(JSON.parse(localStorage.getItem(KEY_9)!).data.form.title).toBe('Les Psaumes de David')

    await wrapper.get('.autosave-retry').trigger('click')
    await flushPromises()
    expect(api.updateCourse).toHaveBeenCalledTimes(2)
    expect(wrapper.get('.autosave-chip').text()).toContain('Brouillon enregistré à')
    expect(localStorage.getItem(KEY_9)).toBeNull()
  })

  it('« Enregistrer le cours » waits for the automatic save: nothing is created twice', async () => {
    loginAs('professor')
    let finish!: (v: unknown) => void
    api.createCourse.mockReturnValue(new Promise(r => { finish = r }) as any)
    api.getCourseById.mockResolvedValue({ ...existing(), id: 40, sections: [] } as any)
    const { vm } = await mountAt('/course-editor')
    Object.assign(vm.courseForm, { title: 'Les Psaumes', category: 'Apologétique', is_free: true })
    const auto = vm.flushAutosave()
    const manual = vm.saveCourse()
    finish({ id: 40, status: 'draft' })
    await auto
    await manual
    await flushPromises()
    expect(api.createCourse).toHaveBeenCalledTimes(1)
    expect(api.updateCourse).toHaveBeenCalledWith(40, expect.objectContaining({ title: 'Les Psaumes', status: 'draft' }))
    // Premier enregistrement d'un cours créé ici : on reste pour créer les quiz.
    expect(notifySuccess).toHaveBeenCalledWith('Cours enregistré. Vous pouvez maintenant créer les quiz de vos sections.')
  })
})

describe('brouillon retrouvé sur l’appareil', () => {
  const backup = (key: string, form: any, step = 2) =>
    localStorage.setItem(key, JSON.stringify({ savedAt: '2026-12-17T17:42:00Z', data: { form, step } }))

  it('offers the changes of a course, and takes them back on « Reprendre »', async () => {
    loginAs('professor')
    api.getCourseById.mockResolvedValue(existing() as any)
    const form = { ...existing(), title: 'Les Psaumes de David' } as any
    form.sections = [{ ...form.sections[0], id: 21, test: null, lessons: [{ id: 31, title: 'Psaume 1', type: 'text', content: '<p>Heureux l’homme</p>', order: 0 }] },
      { id: 99, title: 'Section supprimée ailleurs', content_type: 'text', text_content: '', lessons: [{ id: 98, title: 'X', type: 'text', content: 'y' }] }]
    backup(KEY_9, form, 3)
    const { vm, wrapper } = await mountAt('/course-editor/9')

    expect(wrapper.get('.restore-banner').text()).toContain('Des modifications non enregistrées ont été retrouvées')
    expect(wrapper.get('.autosave-chip').text()).toContain('Enregistrement automatique en attente')
    expect(vm.courseForm.title).toBe('Les Psaumes') // rien n'est remplacé sans accord

    await wrapper.get('.btn-restore').trigger('click')
    expect(wrapper.find('.restore-banner').exists()).toBe(false)
    expect(vm.courseForm.title).toBe('Les Psaumes de David')
    expect(vm.currentStep).toBe(3)
    expect(vm.courseForm.sections[0].id).toBe(21)
    expect(vm.courseForm.sections[0].test).toEqual({ id: 5, questions: [{}] }) // le quiz du serveur
    expect(vm.courseForm.sections[1].id).toBeUndefined() // n'existe plus : sera recréée
    expect(vm.courseForm.sections[1].lessons[0].id).toBeUndefined()
  })

  it('offers an unsaved new course on « Créer un cours », and erases it only after confirmation', async () => {
    loginAs('professor')
    backup(KEY_NEW, { title: 'Les Proverbes', description: '', category: '', level: 'beginner', price: null, is_free: false,
      short_description: null, image_url: null, objectives: [''], prerequisites: [''], status: 'draft',
      points_required_for_certificate: null, sections: [] }, 1)
    const { wrapper } = await mountAt('/course-editor')
    expect(wrapper.get('.restore-banner').text()).toContain('Un cours que vous aviez commencé n’a pas été enregistré')
    expect(wrapper.get('.restore-banner').text()).toContain('« Les Proverbes », gardé sur cet appareil le 17/12/2026')

    vi.mocked(confirmAction).mockResolvedValueOnce(false)
    await wrapper.get('.btn-restore-dismiss').trigger('click')
    await flushPromises()
    expect(localStorage.getItem(KEY_NEW)).not.toBeNull() // « Garder »
    await wrapper.get('.btn-restore-dismiss').trigger('click')
    await flushPromises()
    expect(localStorage.getItem(KEY_NEW)).toBeNull()
    expect(wrapper.find('.restore-banner').exists()).toBe(false)
  })

  it('does not offer a copy identical to what is saved', async () => {
    loginAs('professor')
    api.getCourseById.mockResolvedValue(existing() as any)
    const { vm: first } = await mountAt('/course-editor/9')
    backup(KEY_9, JSON.parse(JSON.stringify(first.courseForm)))
    mounted?.unmount()
    const { wrapper } = await mountAt('/course-editor/9')
    expect(wrapper.find('.restore-banner').exists()).toBe(false)
    expect(localStorage.getItem(KEY_9)).toBeNull()
  })
})

describe('bouton « + » des catégories', () => {
  it('is shown to administrators only', async () => {
    loginAs('professor')
    const prof = await mountAt('/course-editor')
    expect(prof.wrapper.find('.btn-add-category').exists()).toBe(false)
    expect(prof.wrapper.text()).toContain('Catégorie absente ? Demandez-la à l\'administration.')
    mounted?.unmount()
    setActivePinia(createPinia())
    loginAs('admin')
    const admin = await mountAt('/course-editor')
    expect(admin.wrapper.find('.btn-add-category').exists()).toBe(true)
  })

  it('creates the category, adds it to the list and chooses it', async () => {
    loginAs('admin')
    categories.createCategory.mockResolvedValue({ id: 3, name: 'Psaumes et poésie' } as any)
    const { wrapper, vm } = await mountAt('/course-editor')
    await wrapper.get('.btn-add-category').trigger('click')
    const dialog = wrapper.findComponent(NewCategoryDialog)
    expect(dialog.props('open')).toBe(true)
    const body = document.body
    ;(body.querySelector('#ncat-name') as HTMLInputElement).value = '  Psaumes   et poésie '
    body.querySelector('#ncat-name')!.dispatchEvent(new Event('input'))
    ;(body.querySelector('#ncat-description') as HTMLTextAreaElement).value = 'Lire et prier les psaumes'
    body.querySelector('#ncat-description')!.dispatchEvent(new Event('input'))
    body.querySelector('form.ncat-body')!.dispatchEvent(new Event('submit'))
    await flushPromises()
    expect(categories.createCategory).toHaveBeenCalledWith({ name: 'Psaumes et poésie', description: 'Lire et prier les psaumes' })
    expect(vm.courseForm.category).toBe('Psaumes et poésie')
    expect(vm.categories).toEqual(['Apologétique', 'Discipulat', 'Psaumes et poésie'])
    expect(notifySuccess).toHaveBeenCalledWith('Catégorie « Psaumes et poésie » créée et choisie pour ce cours.')
  })
})

describe('fenêtre « Nouvelle catégorie »', () => {
  const mountDialog = () => mount(NewCategoryDialog, {
    props: { open: false, existing: ['Apologétique'] }, attachTo: document.body,
  })

  it('chooses an existing category written differently, without creating it', async () => {
    const wrapper = mountDialog()
    await wrapper.setProps({ open: true })
    const input = document.body.querySelector('#ncat-name') as HTMLInputElement
    input.value = 'apologétique'
    input.dispatchEvent(new Event('input'))
    document.body.querySelector('form.ncat-body')!.dispatchEvent(new Event('submit'))
    await flushPromises()
    expect(categories.createCategory).not.toHaveBeenCalled()
    expect(wrapper.emitted('created')).toEqual([[{ name: 'Apologétique' }, true]])
    wrapper.unmount()
  })

  it('asks for a name, and shows the server’s answer', async () => {
    categories.createCategory.mockRejectedValue({ isAxiosError: true, response: { status: 400, data: { name: ['Le nom ne peut pas contenir les caractères < ou >.'] } } })
    const wrapper = mountDialog()
    await wrapper.setProps({ open: true })
    document.body.querySelector('form.ncat-body')!.dispatchEvent(new Event('submit'))
    await flushPromises()
    expect(document.body.querySelector('.ncat-error')!.textContent).toBe('Indiquez le nom de la catégorie.')
    const input = document.body.querySelector('#ncat-name') as HTMLInputElement
    input.value = '<b>'
    input.dispatchEvent(new Event('input'))
    document.body.querySelector('form.ncat-body')!.dispatchEvent(new Event('submit'))
    await flushPromises()
    expect(document.body.querySelector('.ncat-error')!.textContent).toBe('Le nom ne peut pas contenir les caractères < ou >.')
    wrapper.unmount()
  })
})

describe('progression pendant que Claude travaille', () => {
  it('moves through the steps with time, never reaches the end, and restarts for the next request', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] })
    const wrapper = mount(AiProgress, { props: { action: 'course_plan', hint: 'Gardez cette fenêtre ouverte.' } })
    const phase = () => wrapper.get('.ai-progress-phase').text()
    const percent = () => Number(wrapper.get('[role="progressbar"]').attributes('aria-valuenow'))
    expect(phase()).toBe('Envoi de votre demande à Claude…')
    expect(wrapper.text()).toContain('Gardez cette fenêtre ouverte.')

    await vi.advanceTimersByTimeAsync(10_000)
    expect(phase()).toBe('Claude construit le plan : titre, objectifs, sections et leçons…')
    expect(wrapper.get('.ai-progress-time').text()).toBe('10 s')
    const early = percent()

    await vi.advanceTimersByTimeAsync(30_000)
    expect(phase()).toBe('Claude relit et met en forme sa proposition…')
    expect(percent()).toBeGreaterThan(early)

    await vi.advanceTimersByTimeAsync(60_000)
    expect(phase()).toBe('C’est un peu plus long que d’habitude : Claude termine, merci de patienter.')
    expect(wrapper.get('.ai-progress-time').text()).toBe('1 min 40 s')
    expect(percent()).toBeLessThanOrEqual(95)

    await wrapper.setProps({ runKey: 1 })
    expect(phase()).toBe('Envoi de votre demande à Claude…')
    expect(percent()).toBeLessThan(10)
    wrapper.unmount()
  })
})
