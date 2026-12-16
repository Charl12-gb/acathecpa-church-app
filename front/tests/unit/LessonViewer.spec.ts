import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import LessonViewer from '../../src/views/dashboard/student/LessonViewer.vue'
import * as api from '../../src/services/api/course'
import * as enrollmentApi from '../../src/services/api/enrollment'
import { makeRouter } from './helpers'

vi.mock('../../src/services/api/course', () => ({
  getCourseById: vi.fn(),
  fetchFullCourseTest: vi.fn(),
  markStudentLessonCompleted: vi.fn(),
  getMyCourseEnrollmentProgress: vi.fn(),
  getMyCertificateForCourse: vi.fn().mockResolvedValue(null),
  triggerStudentCertificateCheck: vi.fn(),
}))

vi.mock('../../src/services/api/enrollment', () => ({
  startQuiz: vi.fn(),
  saveQuizDraft: vi.fn(),
  submitQuiz: vi.fn(),
}))

vi.mock('../../src/services/api/quiz', () => ({
  getTestCorrection: vi.fn().mockRejectedValue(new Error('locked')),
}))

const mocked = vi.mocked(api)
const quizApi = vi.mocked(enrollmentApi)

const quizState = (over: Record<string, unknown> = {}) => ({
  test_id: 7, in_progress: true, started_at: '2026-10-17T09:00:00Z', deadline: null, remaining_seconds: null,
  answers: {}, attempts_used: 0, attempts_allowed: 2, extra_attempts: 0, ...over,
})

// What the API sends to an enrolled student: content, but no quiz answers.
const course = {
  id: 1,
  title: 'Comptabilité OHADA',
  sections: [
    {
      id: 1, title: 'Bases', order: 1, content_type: 'text',
      text_content: '<p>Présentation de la section</p>', video_url: null, test: null,
      lessons: [
        { id: 101, title: 'Le plan comptable', type: 'text', content_body: '<p>Classes 1 à 9</p>', video_url: null },
        { id: 102, title: 'Les journaux', type: 'text', content_body: '<p>Journal général</p>', video_url: null },
      ],
    },
    {
      id: 2, title: 'Bilan', order: 2, content_type: 'quiz', text_content: null, video_url: null,
      test: { id: 7, title: 'Quiz bilan' },
      lessons: [],
    },
  ],
}

const quiz = {
  id: 7, title: 'Quiz bilan', passing_score: 70, max_attempts: 2,
  questions: [
    { id: 71, question_text: "L'actif est à…", question_type: 'multiple_choice', points: 1,
      options: [{ text: 'gauche' }, { text: 'droite' }] },
    { id: 72, question_text: 'Le capital est un…', question_type: 'multiple_choice', points: 2,
      options: [{ text: 'Vrai' }, { text: 'Faux' }] },
  ],
}

const progress = (over: Record<string, unknown> = {}) => ({
  user_id: 5, course_id: 1, enrolled_at: '2026-10-01T10:00:00Z',
  progress_percentage: 0, completed_lessons: [], completed_sections: [],
  test_attempts: [], test_scores: [], ...over,
})

const routes = [
  { path: '/lesson/:courseId/:lessonId', name: 'lesson-viewer' },
  { path: '/lesson/:courseId/section/:sectionId/:part?', name: 'section-viewer' },
]

async function mountAt(path: string) {
  const router = await makeRouter(LessonViewer, routes, path)
  const wrapper = mount(LessonViewer, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

beforeEach(() => {
  mocked.getCourseById.mockResolvedValue(course as any)
  mocked.getMyCourseEnrollmentProgress.mockResolvedValue(progress() as any)
  mocked.fetchFullCourseTest.mockResolvedValue(quiz as any)
  quizApi.startQuiz.mockResolvedValue(quizState() as any)
  quizApi.saveQuizDraft.mockResolvedValue(quizState() as any)
})

describe('LessonViewer', () => {
  it('lists the course as intro, lessons then quiz, and shows the lesson body', async () => {
    const { wrapper } = await mountAt('/lesson/1/101')

    const outline = wrapper.findAll('.list-group-item-action').map(b => b.text())
    expect(outline).toEqual(['Introduction', 'Le plan comptable', 'Les journaux', 'Quiz bilan'])  // pas de « Quiz : Quiz bilan »
    expect(wrapper.find('h2').text()).toBe('Le plan comptable')
    // The lesson body is shown, not the section text.
    expect(wrapper.html()).toContain('Classes 1 à 9')
    expect(wrapper.html()).not.toContain('Présentation de la section')
  })

  it('shows the section introduction on its own step', async () => {
    const { wrapper } = await mountAt('/lesson/1/section/1')
    expect(wrapper.html()).toContain('Présentation de la section')
  })

  it('marks a lesson as done and moves to the next step', async () => {
    mocked.markStudentLessonCompleted.mockResolvedValue(
      progress({ completed_lessons: [101], progress_percentage: 33.3 }) as any,
    )
    const { wrapper, router } = await mountAt('/lesson/1/101')

    await wrapper.get('.card-body .btn-primary.btn-lg').trigger('click')
    await flushPromises()

    expect(mocked.markStudentLessonCompleted).toHaveBeenCalledWith(1, 101)
    expect(router.currentRoute.value.fullPath).toBe('/lesson/1/102')
    expect(wrapper.text()).toContain('33\u00a0% complété')
    expect(wrapper.find('.list-group-item-action .bi-check-circle-fill').exists()).toBe(true)
  })

  it('reaches a quiz that has no lessons and sends only the chosen options', async () => {
    quizApi.submitQuiz.mockResolvedValue(progress({
      test_attempts: [{ test_id: 7, attempt_number: 1, score: 33.33, passed: false,
        points_earned: 1, points_possible: 3, attempted_at: '2026-10-17T09:00:00Z', questions_summary: [] }],
    }) as any)
    const { wrapper } = await mountAt('/lesson/1/section/2/quiz')

    expect(mocked.fetchFullCourseTest).toHaveBeenCalledWith(7)
    expect(wrapper.text()).toContain('Tentatives : 0 / 2')

    await wrapper.get('button.btn-primary').trigger('click') // Commencer le quiz
    await flushPromises()
    expect(quizApi.startQuiz).toHaveBeenCalledWith(1, 7, false)
    await wrapper.get('#option-71-0').setValue(true)
    expect(wrapper.text()).toContain('1 question sans réponse.')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(quizApi.submitQuiz).toHaveBeenCalledWith(1, 7, { 71: 0 })
    // Score et points écrits à la française.
    expect(wrapper.text()).toContain('Score : 33\u00a0% (1/3 points)')
    expect(wrapper.text()).toContain('Échoué')
    expect(wrapper.text()).toContain('Repasser le quiz')
  })

  it('stops offering the quiz once the attempts are used up and says who to contact', async () => {
    const failed = { test_id: 7, score: 0, passed: false, points_earned: 0, points_possible: 3,
      attempted_at: '2026-10-17T09:00:00Z', questions_summary: [] }
    mocked.getMyCourseEnrollmentProgress.mockResolvedValue(progress({
      test_attempts: [{ ...failed, attempt_number: 1 }, { ...failed, attempt_number: 2 }],
    }) as any)
    const { wrapper } = await mountAt('/lesson/1/section/2/quiz')

    expect(wrapper.text()).toContain(
      'Vous avez utilisé toutes vos tentatives. Contactez votre formateur : il peut vous en accorder une de plus.')
    expect(wrapper.text()).not.toContain('Repasser le quiz')
  })

  it('offers the quiz again when the instructor granted one more attempt', async () => {
    const failed = { test_id: 7, score: 0, passed: false, points_earned: 0, points_possible: 3,
      attempted_at: '2026-10-17T09:00:00Z', questions_summary: [] }
    mocked.getMyCourseEnrollmentProgress.mockResolvedValue(progress({
      test_attempts: [{ ...failed, attempt_number: 1 }, { ...failed, attempt_number: 2 }],
      extra_attempts: { 7: 1 },
    }) as any)
    const { wrapper } = await mountAt('/lesson/1/section/2/quiz')
    expect(wrapper.text()).toContain('Tentatives : 2 / 3')
    expect(wrapper.text()).toContain('Repasser le quiz')
  })

  it('shows the server error when the quiz is refused', async () => {
    quizApi.submitQuiz.mockRejectedValue({
      isAxiosError: true,
      response: { status: 400, data: { detail: 'Commencez le quiz avant d’envoyer vos réponses.' } },
    })
    const { wrapper } = await mountAt('/lesson/1/section/2/quiz')
    await wrapper.get('button.btn-primary').trigger('click')
    await flushPromises()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('.alert-warning').text()).toBe('Commencez le quiz avant d’envoyer vos réponses.')
  })

  it('resumes a quiz in progress after a reload, with the same countdown and saved answers', async () => {
    mocked.getMyCourseEnrollmentProgress.mockResolvedValue(progress({
      quizzes_in_progress: { 7: { started_at: '2026-10-17T09:00:00Z', deadline: '2026-10-17T09:10:00Z',
        remaining_seconds: 240, answers: { 71: 1 } } },
    }) as any)
    quizApi.startQuiz.mockResolvedValue(quizState({ remaining_seconds: 240, answers: { 71: 1 } }) as any)
    const { wrapper } = await mountAt('/lesson/1/section/2/quiz')

    // Reprise seulement : jamais une nouvelle tentative en douce.
    expect(quizApi.startQuiz).toHaveBeenCalledWith(1, 7, true)
    expect(wrapper.get('.quiz-timer').text()).toContain('4:00')
    expect((wrapper.get('#option-71-1').element as HTMLInputElement).checked).toBe(true)
    wrapper.unmount()
  })

  it('shows only the number of questions of a timed quiz, then the questions sent with the start', async () => {
    // Avant le démarrage, l'API ne donne que le nombre de questions et les réglages.
    const { questions, ...locked } = { ...quiz, duration_minutes: 10 }
    mocked.fetchFullCourseTest.mockResolvedValue({ ...locked, question_count: 2, questions_locked: true } as any)
    quizApi.startQuiz.mockResolvedValue(quizState({ remaining_seconds: 600, questions }) as any)
    const { wrapper } = await mountAt('/lesson/1/section/2/quiz')

    expect(wrapper.text()).toContain('2 questions')
    expect(wrapper.text()).toContain('Durée : 10 min')
    expect(wrapper.text()).toMatch(/Score requis : 70\s%/)
    expect(wrapper.text()).not.toContain("L'actif est à")

    await wrapper.findAll('button').find(b => b.text().includes('Commencer le quiz'))!.trigger('click')
    await flushPromises()
    expect(quizApi.startQuiz).toHaveBeenCalledWith(1, 7, false)
    expect(wrapper.text()).toContain("L'actif est à")
    expect(wrapper.find('#option-72-1').exists()).toBe(true)
    expect(wrapper.get('.quiz-timer').text()).toContain('10:00')
    wrapper.unmount()
  })

  it('never lets an automatic save reach the server after the attempt is sent', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval'] })
    try {
      const order: string[] = []
      let finishDraft: () => void = () => {}
      quizApi.saveQuizDraft.mockImplementation(() => {
        order.push('brouillon envoyé')
        return new Promise(resolve => { finishDraft = () => { order.push('brouillon terminé'); resolve(quizState() as any) } })
      })
      quizApi.submitQuiz.mockImplementation(async () => {
        order.push('tentative envoyée')
        return progress({ test_attempts: [{ test_id: 7, attempt_number: 1, score: 100, passed: true,
          points_earned: 3, points_possible: 3, questions_summary: [] }] }) as any
      })
      const { wrapper } = await mountAt('/lesson/1/section/2/quiz')
      await wrapper.findAll('button').find(b => b.text().includes('Commencer le quiz'))!.trigger('click')
      await flushPromises()

      await wrapper.get('#option-71-0').setValue(true)
      await vi.advanceTimersByTimeAsync(900)          // l'enregistrement automatique part…
      await wrapper.get('#option-72-0').setValue(true) // … puis une autre réponse, enregistrement prévu
      await wrapper.get('form').trigger('submit')
      await flushPromises()
      expect(quizApi.submitQuiz).not.toHaveBeenCalled() // attend le brouillon déjà parti

      finishDraft()
      await flushPromises()
      await vi.advanceTimersByTimeAsync(2000)
      expect(order).toEqual(['brouillon envoyé', 'brouillon terminé', 'tentative envoyée'])
      expect(quizApi.saveQuizDraft).toHaveBeenCalledTimes(1) // le brouillon prévu a été annulé
      wrapper.unmount()
    } finally {
      vi.useRealTimers()
    }
  })

  it('sends automatic saves one at a time, so an older one never overwrites newer answers', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval'] })
    try {
      const finish: Array<() => void> = []
      quizApi.saveQuizDraft.mockImplementation(() =>
        new Promise(resolve => { finish.push(() => resolve(quizState() as any)) }))
      const { wrapper } = await mountAt('/lesson/1/section/2/quiz')
      await wrapper.findAll('button').find(b => b.text().includes('Commencer le quiz'))!.trigger('click')
      await flushPromises()

      await wrapper.get('#option-71-0').setValue(true)
      await vi.advanceTimersByTimeAsync(900)           // 1er enregistrement parti, réponse lente
      await wrapper.get('#option-72-1').setValue(true)
      await vi.advanceTimersByTimeAsync(900)           // le 2e attend la fin du 1er
      expect(quizApi.saveQuizDraft).toHaveBeenCalledTimes(1)

      finish[0]()
      await flushPromises()
      expect(quizApi.saveQuizDraft).toHaveBeenCalledTimes(2)
      expect(quizApi.saveQuizDraft.mock.calls[1][2]).toEqual({ 71: 0, 72: 1 })
      finish[1]()
      await flushPromises()
      wrapper.unmount()
    } finally {
      vi.useRealTimers()
    }
  })

  it('lets the student write an open answer, not graded, and shows it again after a reload', async () => {
    const withOpen = { ...quiz, questions: [
      ...quiz.questions,
      { id: 73, question_text: 'Expliquez le principe de prudence.', question_type: 'essay', points: 1, options: [] },
    ] }
    mocked.fetchFullCourseTest.mockResolvedValue(withOpen as any)
    quizApi.submitQuiz.mockResolvedValue(progress({ test_attempts: [{
      test_id: 7, attempt_number: 1, score: 100, passed: true, points_earned: 3, points_possible: 3,
      attempted_at: '2026-10-17T09:00:00Z',
      questions_summary: [
        { question_id: 71, is_correct: true, points_earned: 1, chosen_option: 0 },
        { question_id: 72, is_correct: true, points_earned: 2, chosen_option: 1 },
      ],
      open_answers: [{ question_id: 73, answer: 'Ne pas surévaluer les actifs.' }],
    }] }) as any)
    const { wrapper } = await mountAt('/lesson/1/section/2/quiz')
    await wrapper.get('button.btn-primary').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain("Réponse libre : elle n'est pas notée, votre formateur pourra la lire.")
    await wrapper.get('#option-71-0').setValue(true)
    await wrapper.get('#option-72-1').setValue(true)
    await wrapper.get('#answer-73').setValue('Ne pas surévaluer les actifs.')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(quizApi.submitQuiz).toHaveBeenCalledWith(1, 7, { 71: 0, 72: 1, 73: 'Ne pas surévaluer les actifs.' })
    expect(wrapper.text()).toContain('Votre réponse : Ne pas surévaluer les actifs.')
  })

  it('keeps « (votre réponse) » after a reload, from the last attempt kept by the server', async () => {
    mocked.getMyCourseEnrollmentProgress.mockResolvedValue(progress({ test_attempts: [{
      test_id: 7, attempt_number: 1, score: 0, passed: false, points_earned: 0, points_possible: 3,
      attempted_at: '2026-10-17T09:00:00Z',
      questions_summary: [{ question_id: 71, is_correct: false, points_earned: 0, chosen_option: 1 }],
    }] }) as any)
    const { wrapper } = await mountAt('/lesson/1/section/2/quiz')
    const options = wrapper.findAll('.correction-option')
    expect(options[1].text()).toMatch(/droite\s+\(votre réponse\)/)
    expect(options[1].classes()).toContain('is-wrong')
  })

  it('removes scripts and event handlers from the lesson content', async () => {
    const unsafe = { ...course, sections: [{ ...course.sections[0], lessons: [{
      id: 101, title: 'Le plan comptable', type: 'text', video_url: null,
      content_body: '<h3>Titre</h3><p>Texte <a href="https://ohada.org" target="_blank">lien</a></p>'
        + '<script>alert(1)</script><img src="x.png" onerror="alert(2)">'
        + '<iframe src="https://www.youtube.com/embed/abc123"></iframe><iframe src="https://pirate.example/x"></iframe>'
        + '<table><tr><td>Classe 1</td></tr></table>',
    }] }, course.sections[1]] }
    mocked.getCourseById.mockResolvedValue(unsafe as any)
    const { wrapper } = await mountAt('/lesson/1/101')
    const html = wrapper.get('.lesson-content').html()

    expect(html).not.toContain('<script')
    expect(html).not.toContain('onerror')
    expect(html).not.toContain('pirate.example')
    // La mise en forme et la vidéo YouTube restent.
    expect(html).toContain('<h3>Titre</h3>')
    expect(html).toContain('<table>')
    expect(html).toContain('<img src="x.png">')
    expect(html).toContain('https://www.youtube.com/embed/abc123')
    expect(html).toContain('rel="noopener noreferrer"')
  })

  it('shows a clear page for a course that does not exist', async () => {
    mocked.getCourseById.mockRejectedValue({ isAxiosError: true, response: { status: 404, data: { detail: 'Not found.' } } })
    const { wrapper } = await mountAt('/lesson/99999/1')
    expect(wrapper.text()).toContain("Cette formation n'existe pas ou n'est plus disponible.")
    expect(wrapper.get('a.btn-primary').attributes('href')).toBe('/browse-courses')
  })

  it('uses an icon matching the lesson type in the outline', async () => {
    const mixed = { ...course, sections: [{ ...course.sections[0], lessons: [
      { ...course.sections[0].lessons[0], type: 'video' }, course.sections[0].lessons[1],
    ] }, course.sections[1]] }
    mocked.getCourseById.mockResolvedValue(mixed as any)
    const { wrapper } = await mountAt('/lesson/1/101')
    const icons = wrapper.findAll('.list-group-item-action i.bi').map(i => i.classes())
    expect(icons[1]).toContain('bi-play-circle')
    expect(icons[2]).toContain('bi-file-text')
  })

  it('points to the certificate when the course is finished', async () => {
    mocked.getMyCourseEnrollmentProgress.mockResolvedValue(
      progress({ progress_percentage: 100, completed_lessons: [101, 102] }) as any,
    )
    const { wrapper } = await mountAt('/lesson/1/102')
    expect(wrapper.text()).toContain('Obtenir mon certificat')
  })

  it('asks a visitor who is not enrolled to enroll', async () => {
    mocked.getMyCourseEnrollmentProgress.mockRejectedValue({ response: { status: 404 } })
    const { wrapper } = await mountAt('/lesson/1/101')
    expect(wrapper.text()).toContain("Vous n'êtes pas inscrit à ce cours.")
    expect(wrapper.get('a.btn-primary').attributes('href')).toBe('/course/1')
  })
})
