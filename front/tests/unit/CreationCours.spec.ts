// Recette du 15/12 : création de cours (téléversements, éditeur de cours, quiz).
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { RouterView } from 'vue-router'
import { createPinia, setActivePinia } from 'pinia'
import FileUploader from '../../src/components/FileUploader.vue'
import CourseTestEditor from '../../src/components/CourseTestEditor.vue'
import CourseEditorPage from '../../src/views/dashboard/professor/CourseEditorPage.vue'
import * as upload from '../../src/services/api/upload'
import * as course from '../../src/services/api/course'
import { confirmAction } from '../../src/services/ui/feedback'
import { useAuthStore } from '../../src/stores/auth'
import { makeRouter } from './helpers'

vi.mock('../../src/services/api', () => ({ default: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() } }))
vi.mock('../../src/services/ui/feedback', () => ({
  confirmAction: vi.fn(async () => true), notifySuccess: vi.fn(), notifyError: vi.fn(), notifyInfo: vi.fn(),
}))
vi.mock('../../src/services/api/category', () => ({ getCategories: vi.fn(async () => []), createCategory: vi.fn() }))
vi.mock('../../src/services/api/course', async (importOriginal) => {
  const real = await importOriginal<typeof import('../../src/services/api/course')>()
  return {
    ...real,
    getCourseById: vi.fn(), createCourse: vi.fn(), updateCourse: vi.fn(), publishCourse: vi.fn(),
    createCourseSection: vi.fn(), updateCourseSection: vi.fn(), deleteCourseSection: vi.fn(),
    createCourseLesson: vi.fn(), updateCourseLesson: vi.fn(), deleteCourseLesson: vi.fn(),
    getCourseTestBySectionId: vi.fn(), createCourseTest: vi.fn(), updateCourseTest: vi.fn(),
    deleteCourseTest: vi.fn(), createTestQuestion: vi.fn(), updateTestQuestion: vi.fn(), deleteTestQuestion: vi.fn(),
  }
})
vi.mock('../../src/services/api/upload', async (importOriginal) => {
  const real = await importOriginal<typeof import('../../src/services/api/upload')>()
  return { ...real, getUploadRules: vi.fn(), uploadFile: vi.fn() }
})

const RULES = {
  image: { label: 'une image', formats: 'PNG, JPG, WebP, GIF, AVIF',
    extensions: ['png', 'jpg', 'jpeg', 'webp', 'gif', 'avif'], max_size: 10 * 1024 * 1024, max_size_label: '10 Mo' },
  video: { label: 'une vidéo', formats: 'MP4, WebM, MOV, M4V, OGG, AVI',
    extensions: ['mp4', 'webm', 'mov', 'm4v', 'ogg', 'avi'], max_size: 500 * 1024 * 1024, max_size_label: '500 Mo' },
  audio: { label: 'un fichier audio', formats: 'MP3', extensions: ['mp3'], max_size: 1, max_size_label: '1 Ko' },
  document: { label: 'un document', formats: 'PDF, DOC, DOCX, PPT, PPTX, XLS, XLSX, TXT',
    extensions: ['pdf', 'doc', 'docx', 'ppt', 'pptx', 'xls', 'xlsx', 'txt'], max_size: 50 * 1024 * 1024, max_size_label: '50 Mo' },
}
const api = vi.mocked(course)
const uploads = vi.mocked(upload)
const axiosError = (status: number, data: unknown) => ({ isAxiosError: true, response: { status, data } })

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  window.scrollTo = (() => undefined) as any
  uploads.getUploadRules.mockResolvedValue(RULES as any)
})

// ─── 1-2. Téléversements ─────────────────────────────────────────────────────
describe('FileUploader', () => {
  const fileOf = (name: string, size: number) => {
    const file = new File(['x'], name)
    Object.defineProperty(file, 'size', { value: size })
    return file
  }
  const choose = async (wrapper: ReturnType<typeof mount>, file: File) => {
    const input = wrapper.get('input[type=file]')
    Object.defineProperty(input.element, 'files', { value: [file], configurable: true })
    await input.trigger('change')
    await flushPromises()
  }

  it('shows the formats and the file filter of the server list, whatever the page passes', async () => {
    const wrapper = mount(FileUploader, { props: { modelValue: null, category: 'document', accept: 'application/pdf', helpText: 'PDF (max 50 Mo)' } })
    await flushPromises()
    expect(wrapper.get('.file-uploader__label span').text()).toBe('PDF, DOC, DOCX, PPT, PPTX, XLS, XLSX, TXT (50 Mo maximum)')
    expect(wrapper.get('input[type=file]').attributes('accept')).toBe('.pdf,.doc,.docx,.ppt,.pptx,.xls,.xlsx,.txt')
  })

  it('refuses a wrong format or a too large file before sending it, in clear words', async () => {
    const wrapper = mount(FileUploader, { props: { modelValue: null, category: 'image' } })
    await flushPromises()
    await choose(wrapper, fileOf('programme.pdf', 2000))
    expect(wrapper.get('.file-uploader__error').text()).toBe(
      'Ce type de fichier n\'est pas accepté pour une image. Formats acceptés : PNG, JPG, WebP, GIF, AVIF.')
    await choose(wrapper, fileOf('logo.svg', 2000)) // plus de SVG : il peut contenir un script
    expect(wrapper.get('.file-uploader__error').text()).toBe(
      'Ce type de fichier n\'est pas accepté pour une image. Formats acceptés : PNG, JPG, WebP, GIF, AVIF.')
    expect(wrapper.get('input[type=file]').attributes('accept')).toBe('.png,.jpg,.jpeg,.webp,.gif,.avif')
    await choose(wrapper, fileOf('affiche.png', 11534336))
    expect(wrapper.get('.file-uploader__error').text()).toBe('Fichier trop lourd (11 Mo). Taille maximale pour une image : 10 Mo.')
    expect(uploads.uploadFile).not.toHaveBeenCalled()
  })

  it('sends an accepted file', async () => {
    uploads.uploadFile.mockResolvedValue({ url: 'http://api/media/uploads/image/a.png', filename: 'a.png' } as any)
    const wrapper = mount(FileUploader, { props: { modelValue: null, category: 'image' } })
    await flushPromises()
    await choose(wrapper, fileOf('affiche.PNG', 2048))
    expect(uploads.uploadFile).toHaveBeenCalled()
    expect(wrapper.emitted('update:modelValue')![0]).toEqual(['http://api/media/uploads/image/a.png'])
  })

  it('writes sizes in French units', () => {
    expect(upload.humanSize(11534336)).toBe('11 Mo')
    expect(upload.humanSize(1572864)).toBe('1,5 Mo')
    expect(upload.humanSize(10 * 1024 * 1024 + 1)).toBe('10,1 Mo')
    expect(upload.humanSize(2 * 1024 ** 3)).toBe('2 Go')
  })
})

// ─── 10-13. Éditeur de quiz ──────────────────────────────────────────────────
describe('CourseTestEditor', () => {
  const savedQuiz = {
    id: 7, title: 'Quiz des Psaumes', description: '', duration_minutes: null, passing_score: 0, max_attempts: null,
    questions: [
      { id: 1, question_text: 'David a écrit tous les psaumes.', question_type: 'multiple_choice', points: 1,
        options: [{ text: 'Vrai', is_correct: false }, { text: 'Faux', is_correct: true }] },
      { id: 2, question_text: 'Combien de psaumes ?', question_type: 'multiple_choice', points: 2,
        options: [{ text: '100', is_correct: false }, { text: '150', is_correct: true }] },
      { id: 3, question_text: 'Quel psaume vous touche ?', question_type: 'essay', points: 1, options: [] },
    ],
  }
  const mountEditor = async () => {
    api.getCourseTestBySectionId.mockResolvedValue(structuredClone(savedQuiz) as any)
    const wrapper = mount(CourseTestEditor, { props: { sectionId: 4 }, attachTo: document.body })
    await flushPromises()
    return wrapper
  }
  const modal = () => document.body.querySelector('.course-test-modal')!

  it('opens a saved quiz as it was saved: Vrai/Faux, 0 %, unlimited attempts, no time limit', async () => {
    const wrapper = await mountEditor()
    const titles = [...modal().querySelectorAll('h6')].map(h => h.textContent)
    expect(titles).toContain('Question 1 (Vrai/Faux)')
    expect(titles).toContain('Question 2 (Choix multiple)')
    expect(titles).toContain('Question 3 (Réponse libre)')
    expect((modal().querySelector('#q_0_false') as HTMLInputElement).checked).toBe(true)
    expect((modal().querySelector('#quiz-passing-score') as HTMLInputElement).value).toBe('0')
    expect((modal().querySelector('#quiz-max-attempts') as HTMLInputElement).value).toBe('')
    expect((modal().querySelector('#quiz-duration') as HTMLInputElement).value).toBe('')
    expect(modal().textContent).toContain(
      'Réponse libre : l\'étudiant écrit sa réponse, elle n\'entre pas dans la note. Vous pourrez la lire dans la page Étudiants du cours.')
    expect(modal().textContent).not.toContain('évaluée manuellement')
    wrapper.unmount()
  })

  it('saves a Vrai/Faux question as the choice between Vrai and Faux, and empty limits as null', async () => {
    api.updateCourseTest.mockResolvedValue({ ...savedQuiz } as any)
    api.updateTestQuestion.mockResolvedValue({} as any)
    const wrapper = await mountEditor()
    ;(modal().querySelector('.modal-footer .btn-primary') as HTMLButtonElement).click()
    await flushPromises()
    expect(api.updateCourseTest).toHaveBeenCalledWith(7, expect.objectContaining({ passing_score: 0, max_attempts: null, duration_minutes: null }))
    expect(api.updateTestQuestion).toHaveBeenCalledWith(1, expect.objectContaining({
      question_type: 'multiple_choice',
      options: [{ text: 'Vrai', is_correct: false }, { text: 'Faux', is_correct: true }],
    }))
    wrapper.unmount()
  })

  it('refuses out-of-range settings before saving', async () => {
    const wrapper = await mountEditor()
    const set = async (selector: string, value: string) => {
      const input = modal().querySelector(selector) as HTMLInputElement
      input.value = value
      input.dispatchEvent(new Event('input'))
      await flushPromises()
    }
    await set('#quiz-passing-score', '120')
    await set('#quiz-max-attempts', '0')
    await set('#quiz-duration', '-5')
    ;(modal().querySelector('.modal-footer .btn-primary') as HTMLButtonElement).click()
    await flushPromises()
    const feedback = [...modal().querySelectorAll('.invalid-feedback')].map(e => e.textContent?.trim())
    expect(feedback).toEqual([
      'Au moins 1 minute, ou laissez vide pour ne pas limiter le temps.',
      'Indiquez un score entre 0 et 100 %.',
      'Au moins 1 tentative, ou laissez vide pour des tentatives illimitées.',
    ])
    expect(api.updateCourseTest).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('deletes the whole quiz after confirmation', async () => {
    api.deleteCourseTest.mockResolvedValue({} as any)
    const wrapper = await mountEditor()
    const button = [...modal().querySelectorAll('button')].find(b => b.textContent?.includes('Supprimer le quiz'))!
    button.click()
    await flushPromises()
    expect(confirmAction).toHaveBeenCalledWith(expect.objectContaining({ title: 'Supprimer ce quiz ?', danger: true }))
    expect(api.deleteCourseTest).toHaveBeenCalledWith(7)
    expect(wrapper.emitted('deleted')).toHaveLength(1)
    expect(wrapper.emitted('close')).toHaveLength(1)
    wrapper.unmount()
  })
})

// ─── 3, 5, 7, 9. Éditeur de cours ────────────────────────────────────────────
describe('CourseEditorPage', () => {
  const stubs = { ContentEditor: true, FileUploader: true, PageLoader: true }
  const professor = () => {
    const auth = useAuthStore()
    auth.user = { id: 3, email: 'prof@acathecpa.test', name: 'Aminata Diallo', role: { name: 'professor' } } as any
    ;(auth as any).token = 'x'
  }
  const existing = {
    id: 9, title: 'Les Psaumes', description: '', price: 0, is_free: true, short_description: null, image_url: null,
    objectives: ['Prier'], prerequisites: [], status: 'draft', points_required_for_certificate: null,
    category: 'Apologétique', level: 'beginner', instructor_id: 3,
    sections: [{ id: 21, title: 'Louange', order: 0, content_type: 'text', video_url: null, text_content: '<p>Texte</p>', test: null, lessons: [] }],
  }
  const mountAt = async (path: string, history: string[] = []) => {
    const router = await makeRouter(CourseEditorPage, [{ path: '/course-editor/:id?' }, { path: '/manage-courses' }, { path: '/all-courses' }], history[0] ?? path)
    for (const p of history.slice(1)) await router.push(p)
    if (history.length) await router.push(path)
    const wrapper = mount(CourseEditorPage, { global: { plugins: [router], stubs } })
    await flushPromises()
    return { wrapper, router }
  }

  it('shows « Formation introuvable » without the editor for a missing course', async () => {
    professor()
    api.getCourseById.mockRejectedValue(axiosError(404, { detail: 'Ce cours est introuvable : il a peut-être été supprimé.' }))
    const { wrapper } = await mountAt('/course-editor/9999')
    expect(wrapper.get('.not-found-card h1').text()).toBe('Formation introuvable')
    expect(wrapper.find('.toolbar-stepper').exists()).toBe(false)
    expect(wrapper.find('.stat-chip').exists()).toBe(false)
    expect(wrapper.find('.editor-grid').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('No Course matches')
  })

  it('never creates a section twice when a save is retried after an error', async () => {
    professor()
    api.getCourseById.mockResolvedValue(structuredClone(existing) as any)
    api.updateCourse.mockResolvedValue({} as any)
    api.updateCourseSection.mockResolvedValue({} as any)
    api.createCourseSection.mockResolvedValue({ id: 22 } as any)
    api.createCourseLesson
      .mockRejectedValueOnce(axiosError(400, { title: ['Erreur simulée.'] }))
      .mockResolvedValue({ id: 31 } as any)
    const { wrapper } = await mountAt('/course-editor/9')
    const vm = wrapper.vm as any
    vm.courseForm.sections.push({
      title: 'Lamentation', order: 1, content_type: 'text', video_url: null, text_content: '', test: null,
      lessons: [{ title: 'Psaume 22', type: 'text', duration: '', content: '<p>Pourquoi ?</p>', order: 0 }],
    })
    await vm.saveCourse()
    await flushPromises()
    expect(wrapper.get('.error-banner').text()).toContain('la leçon 1 « Psaume 22 » de la section 2 n’a pas pu être enregistrée')
    expect(wrapper.get('.error-banner').text()).toContain('rien ne sera créé en double')

    await vm.saveCourse()
    await flushPromises()
    expect(api.createCourseSection).toHaveBeenCalledTimes(1)
    expect(api.createCourseLesson).toHaveBeenCalledTimes(2) // the failed one, then the retry
    expect(api.updateCourseSection).toHaveBeenCalledWith(22, expect.objectContaining({ title: 'Lamentation' }))
  })

  it('a new course is created once, even if a section fails', async () => {
    professor()
    api.createCourse.mockResolvedValue({ id: 40, status: 'draft' } as any)
    api.updateCourse.mockResolvedValue({} as any)
    api.createCourseSection.mockRejectedValueOnce(axiosError(400, { title: ['Erreur simulée.'] })).mockResolvedValue({ id: 41 } as any)
    api.getCourseById.mockResolvedValue({ ...structuredClone(existing), id: 40 } as any)
    const { wrapper, router } = await mountAt('/course-editor')
    const vm = wrapper.vm as any
    Object.assign(vm.courseForm, { title: 'Les Psaumes', category: 'Apologétique', is_free: true })
    vm.courseForm.sections[0].title = 'Louange'
    await vm.saveCourse()
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/course-editor/40')
    await vm.saveCourse()
    await flushPromises()
    expect(api.createCourse).toHaveBeenCalledTimes(1)
    expect(api.updateCourse).toHaveBeenCalledWith(40, expect.anything())
    expect(api.createCourseSection).toHaveBeenCalledTimes(2)
  })

  it('a draft is saved on leaving; a published course asks first and keeps a copy', async () => {
    professor()
    api.getCourseById.mockResolvedValue(structuredClone(existing) as any)
    api.updateCourse.mockResolvedValue({} as any)
    vi.mocked(confirmAction).mockResolvedValue(false)
    // The leave guard needs the page shown by a <router-view>, as in the app.
    const router = await makeRouter(CourseEditorPage, [{ path: '/course-editor/:id?' }], '/course-editor/9') // other pages: a stub
    const App = defineComponent({ render: () => h(RouterView) })
    const wrapper = mount(App, { global: { plugins: [router], stubs }, attachTo: document.body })
    await flushPromises()

    await router.push('/manage-courses')
    expect(confirmAction).not.toHaveBeenCalled() // nothing changed: no question
    expect(api.updateCourse).not.toHaveBeenCalled()
    expect(router.currentRoute.value.path).toBe('/manage-courses')

    // Brouillon : enregistré en partant, sans question.
    await router.push('/course-editor/9')
    await flushPromises()
    await wrapper.get('#course-title').setValue('Les Psaumes de David')
    await router.push('/manage-courses')
    await flushPromises()
    expect(api.updateCourse).toHaveBeenCalledWith(9, expect.objectContaining({ title: 'Les Psaumes de David' }))
    expect(api.updateCourse.mock.calls[0][1]).not.toHaveProperty('status') // never published or unpublished on its own
    expect(confirmAction).not.toHaveBeenCalled()
    expect(router.currentRoute.value.path).toBe('/manage-courses')

    // Cours publié : jamais modifié en ligne sans clic ; on demande, la copie reste.
    api.updateCourse.mockClear()
    api.getCourseById.mockResolvedValue({ ...structuredClone(existing), status: 'published' } as any)
    await router.push('/course-editor/9')
    await flushPromises()
    await wrapper.get('#course-title').setValue('Les Psaumes de David')
    await router.push('/manage-courses')
    await flushPromises()
    expect(api.updateCourse).not.toHaveBeenCalled()
    expect(confirmAction).toHaveBeenCalledWith(expect.objectContaining({
      title: 'Quitter sans enregistrer ?',
      text: expect.stringContaining('Elles restent gardées sur cet appareil'),
    }))
    expect(router.currentRoute.value.path).toBe('/course-editor/9') // « Rester sur la page »
    expect(JSON.parse(localStorage.getItem('acathecpa.brouillon.v1.cours.3.9')!).data.form.title).toBe('Les Psaumes de David')
    const event = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(event)
    expect(event.defaultPrevented).toBe(true)
    wrapper.unmount()
  })

  it('the back arrow returns to the page the editor was opened from', async () => {
    professor()
    api.getCourseById.mockResolvedValue(structuredClone(existing) as any)
    const { wrapper, router } = await mountAt('/course-editor/9', ['/all-courses'])
    const back = vi.spyOn(router, 'back').mockImplementation(() => undefined)
    const push = vi.spyOn(router, 'push')
    window.history.replaceState({ ...window.history.state, back: '/all-courses' }, '')
    await wrapper.get('.btn-back').trigger('click')
    expect(back).toHaveBeenCalled()
    window.history.replaceState({ ...window.history.state, back: null }, '')
    await wrapper.get('.btn-back').trigger('click')
    expect(push).toHaveBeenCalledWith('/manage-courses')
  })
})

// ─── 14-17. Tableau de bord du professeur ───────────────────────────────────
vi.mock('../../src/services/api/professorDashboardService', () => ({
  fetchProfessorDashboardStats: vi.fn(async () => ({
    published_courses_count: 2, total_students_count: 4, certificates_count: 2, revenue: 45000, total_questions_count: 6,
  })),
  fetchProfessorPublishedCourses: vi.fn(async () => [
    { id: 1, title: 'Les Psaumes', image_url: 'http://api/media/uploads/image/psaumes.png', students_count: 1, average_progress: 72.5, last_updated: '2026-12-14T10:00:00Z' },
    { id: 2, title: 'Sans image', image_url: null, students_count: 0, average_progress: 0, last_updated: '2026-12-14T10:00:00Z' },
  ]),
  fetchProfessorStudentEngagement: vi.fn(async () => []),
  fetchProfessorStudentDistribution: vi.fn(async () => null),
  fetchProfessorRecentActivities: vi.fn(async () => [
    { id: 'enroll-1', student_name: 'Koffi Mensah', course_name: 'Les Psaumes', activity_type: 'enrollment', content: 'Inscription au cours', timestamp: '2026-12-14T10:00:00Z' },
  ]),
}))

describe('ProfessorDashboard', () => {
  it('shows each course with its own picture and percentages in French', async () => {
    const { default: ProfessorDashboard } = await import('../../src/views/dashboard/professor/ProfessorDashboard.vue')
    const router = await makeRouter(ProfessorDashboard, [{ path: '/dashboard' }], '/dashboard')
    const wrapper = mount(ProfessorDashboard, { global: { plugins: [router], stubs: { Doughnut: true, Bar: true } } })
    await flushPromises()
    const images = wrapper.findAll('.course-thumb').map(i => i.attributes('src'))
    expect(images).toEqual(['http://api/media/uploads/image/psaumes.png', '/images/placeholder-course.svg'])
    expect(wrapper.text()).toMatch(/73\s%/)
    expect(wrapper.text()).toContain('Certificats délivrés')
    expect(wrapper.text()).toContain('Inscription au cours')
    expect(wrapper.text()).not.toContain('N/A')
  })
})
