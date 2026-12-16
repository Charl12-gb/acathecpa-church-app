// Inscription, désinscription et quiz côté étudiant, tentatives accordées par le formateur.
import apiClient from './index'
import type { Course, CourseStudentRow, EnrollmentProgress, TestAttemptResult, TestQuestion } from '../../types/api'

/** Ce que l'utilisateur connecté a le droit de faire (les boutons inutiles sont masqués). */
export interface EnrollmentRights {
  can_enroll: boolean
  can_unenroll: boolean
}

export const getEnrollmentRights = async (): Promise<EnrollmentRights> =>
  (await apiClient.get<EnrollmentRights>('/courses/me/enrollment-rights')).data

/** Formation gratuite uniquement : la progression est effacée. */
export const unenrollFromCourse = async (courseId: number): Promise<{ detail: string }> =>
  (await apiClient.post<{ detail: string }>(`/courses/${courseId}/unenroll`)).data

/** Activité de l'étudiant sur un cours suivi (GET /courses/me/enrolled). */
export interface EnrollmentActivity {
  enrolled_at: string
  last_activity_at: string | null
  progress_percentage: number
  completed_at: string | null
  certificate_id: number | null
}

export type EnrolledCourse = Course & { enrollment?: EnrollmentActivity }

export const getMyEnrolledCoursesWithActivity = async (): Promise<EnrolledCourse[]> =>
  (await apiClient.get<EnrolledCourse[]>('/courses/me/enrolled')).data

// ── Quiz ────────────────────────────────────────────────────────────────────
/** Réponse : index de l'option choisie, ou texte d'une réponse libre. */
export type QuizAnswer = number | string | null

/** Tentative en cours d'un quiz : le chronomètre est tenu par le serveur. */
export interface QuizState {
  test_id: number
  in_progress: boolean
  started_at: string | null
  deadline: string | null
  remaining_seconds: number | null
  /** Réponses déjà enregistrées (clés : identifiant de la question). */
  answers: Record<string, QuizAnswer>
  attempts_used: number
  attempts_allowed: number | null
  extra_attempts: number
  /** Questions du quiz, sans les bonnes réponses. Un quiz chronométré ne les
   *  montre qu'à partir du démarrage (avant : seulement `question_count`). */
  questions?: TestQuestion[]
}

/** Tentative telle que la renvoie le serveur, avec les champs ajoutés pour la recette. */
export type QuizAttempt = Omit<TestAttemptResult, 'questions_summary'> & {
  timed_out?: boolean
  started_at?: string
  open_answers?: Array<{ question_id: number; answer: string }>
  questions_summary: Array<{ question_id: number; is_correct: boolean; points_earned: number; chosen_option?: number | null }>
}

export type StudentProgress = Omit<EnrollmentProgress, 'test_attempts'> & {
  test_attempts: QuizAttempt[]
  last_activity_at?: string | null
  quizzes_in_progress?: Record<string, Pick<QuizState, 'started_at' | 'deadline' | 'remaining_seconds' | 'answers'>>
  extra_attempts?: Record<string, number>
}

const answersPayload = (answers: Record<number, QuizAnswer | undefined>) => ({
  answers: Object.entries(answers).map(([questionId, answer]) => ({
    question_id: Number(questionId),
    answer: answer ?? null,
  })),
})

/**
 * Commence le quiz, ou reprend la tentative en cours (même compte à rebours).
 * `resume` : reprendre seulement ; si le temps est écoulé entre-temps, le serveur
 * refuse (409) au lieu de commencer une nouvelle tentative.
 */
export const startQuiz = async (courseId: number, testId: number, resume = false): Promise<QuizState> =>
  (await apiClient.post<QuizState>(`/courses/${courseId}/tests/${testId}/start`, resume ? { resume: true } : {})).data

/** Enregistre les réponses au fil du quiz (elles comptent si le temps s'écoule). */
export const saveQuizDraft = async (
  courseId: number, testId: number, answers: Record<number, QuizAnswer | undefined>,
): Promise<QuizState> =>
  (await apiClient.put<QuizState>(`/courses/${courseId}/tests/${testId}/draft`, answersPayload(answers))).data

export const submitQuiz = async (
  courseId: number, testId: number, answers: Record<number, QuizAnswer | undefined>,
): Promise<StudentProgress> =>
  (await apiClient.post<StudentProgress>(`/courses/${courseId}/tests/${testId}/attempt`, answersPayload(answers))).data

// ── Page Étudiants du formateur ─────────────────────────────────────────────
export interface AttemptDetail {
  attempt_number: number
  score: number
  passed: boolean
  points_earned: number
  points_possible: number
  attempted_at: string
  timed_out: boolean
  open_answers: Array<{ question_id: number; question_text: string; answer: string }>
}

export type StudentQuizRow = CourseStudentRow['quizzes'][number] & {
  attempts_allowed?: number | null
  extra_attempts?: number
  in_progress?: boolean
  can_grant_attempt?: boolean
  attempt_details?: AttemptDetail[]
}

export type StudentRow = Omit<CourseStudentRow, 'quizzes'> & {
  is_finished?: boolean
  quizzes: StudentQuizRow[]
}

/** Le formateur du cours (ou un admin) accorde une tentative de plus. */
export const grantExtraAttempt = async (
  courseId: number, testId: number, userId: number,
): Promise<{ detail: string; attempts_allowed: number }> =>
  (await apiClient.post(`/courses/${courseId}/tests/${testId}/students/${userId}/extra-attempt`)).data
