<template>
  <div class="container-fluid py-4 py-lg-5 lesson-viewer">
    <div v-if="loading" class="text-center py-5">
      <div class="spinner-border text-primary" role="status">
        <span class="visually-hidden">Chargement...</span>
      </div>
    </div>

    <!-- Formation inexistante, supprimée ou retirée du catalogue -->
    <div v-else-if="notFound" class="viewer-missing text-center py-5">
      <i class="bi bi-journal-x" aria-hidden="true"></i>
      <h2 class="h4 mt-3">Cette formation n'existe pas ou n'est plus disponible.</h2>
      <p class="text-muted">Le lien est peut-être ancien, ou la formation a été retirée du catalogue.</p>
      <RouterLink to="/browse-courses" class="btn btn-primary">
        <i class="bi bi-grid me-1" aria-hidden="true"></i>Voir le catalogue
      </RouterLink>
    </div>

    <div v-else-if="error" class="alert alert-danger" role="alert">
      {{ error }}
      <div v-if="notEnrolled && course" class="mt-2">
        <RouterLink :to="`/course/${course.id}`" class="btn btn-sm btn-primary">Voir le cours et s'inscrire</RouterLink>
      </div>
    </div>

    <template v-else-if="course && currentStep">
      <!-- Barre du haut : titre du cours (coupé s'il est long), progression, étapes -->
      <div class="viewer-bar shadow-sm mb-4">
        <RouterLink :to="`/course/${course.id}`" class="viewer-back" :title="course.title">
          <i class="bi bi-arrow-left" aria-hidden="true"></i>
          <span class="viewer-title">{{ course.title }}</span>
        </RouterLink>

        <div class="viewer-tools">
          <div class="viewer-progress">
            <div class="progress" style="height: 8px;">
              <div class="progress-bar" role="progressbar" :style="{ width: progressPercent + '%' }"
                :aria-valuenow="progressPercent" aria-valuemin="0" aria-valuemax="100"></div>
            </div>
            <small class="text-muted">{{ percent(progressPercent) }} complété</small>
          </div>

          <div class="btn-group viewer-nav">
            <button class="btn btn-outline-primary" @click="goToStep(stepIndex - 1)" :disabled="stepIndex <= 0" aria-label="Étape précédente">
              <i class="bi bi-chevron-left"></i>
            </button>
            <button class="btn btn-outline-primary" @click="goToStep(stepIndex + 1)" :disabled="stepIndex >= steps.length - 1" aria-label="Étape suivante">
              <i class="bi bi-chevron-right"></i>
            </button>
          </div>
        </div>
      </div>

      <div class="row">
        <!-- Step Content -->
        <div class="col-lg-8 col-xxl-9">
          <div class="card border-0 shadow-sm mb-4">
            <div class="card-body">
              <p class="text-muted small mb-1">{{ currentStep.section.title }}</p>

              <!-- Section introduction (its own text or video) -->
              <template v-if="currentStep.kind === 'intro'">
                <h2 class="mb-4">{{ currentStep.section.title }}</h2>
                <LessonVideo v-if="currentStep.section.video_url" :url="currentStep.section.video_url" :title="currentStep.section.title" />
                <div v-if="currentStep.section.text_content" class="lesson-content" v-html="safeLessonHtml(currentStep.section.text_content)"></div>
                <div class="mt-5 pt-4 border-top text-center">
                  <button class="btn btn-primary btn-lg" @click="goToStep(stepIndex + 1)" :disabled="stepIndex >= steps.length - 1">
                    Continuer
                  </button>
                </div>
              </template>

              <!-- Lesson -->
              <template v-else-if="currentStep.kind === 'lesson' && currentStep.lesson">
                <h2 class="mb-4">{{ currentStep.lesson.title }}</h2>
                <LessonVideo v-if="currentStep.lesson.video_url" :url="currentStep.lesson.video_url" :title="currentStep.lesson.title" />
                <div v-if="currentStep.lesson.content_body" class="lesson-content" v-html="safeLessonHtml(currentStep.lesson.content_body)"></div>
                <p v-if="!currentStep.lesson.video_url && !currentStep.lesson.content_body" class="text-muted">
                  Cette leçon n'a pas encore de contenu.
                </p>

                <div class="mt-5 pt-4 border-top text-center">
                  <button v-if="!isStepDone(currentStep, progress)" class="btn btn-primary btn-lg" @click="completeLesson" :disabled="isCompleting">
                    <span v-if="isCompleting" class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>
                    Marquer la leçon comme terminée et continuer
                  </button>
                  <template v-else>
                    <button class="btn btn-success btn-lg me-2" disabled>
                      <i class="bi bi-check-circle me-2"></i>Leçon terminée
                    </button>
                    <button v-if="stepIndex < steps.length - 1" class="btn btn-outline-primary btn-lg" @click="goToStep(stepIndex + 1)">
                      Étape suivante
                    </button>
                  </template>
                </div>
              </template>

              <!-- Quiz -->
              <template v-else-if="currentStep.kind === 'quiz'">
                <h2 class="mb-2">{{ quizLabel(currentStep.section.test?.title) }}</h2>
                <p v-if="currentStep.section.test?.description" class="text-muted">{{ currentStep.section.test.description }}</p>

                <div v-if="isLoadingQuiz" class="text-center py-3">
                  <div class="spinner-border spinner-border-sm" role="status">
                    <span class="visually-hidden">Chargement du quiz...</span>
                  </div>
                </div>

                <template v-else-if="quiz">
                  <ul class="list-unstyled text-muted small mb-4">
                    <li>{{ plural(questionTotal, 'question') }}</li>
                    <li v-if="quiz.duration_minutes">Durée : {{ quiz.duration_minutes }} min</li>
                    <li v-if="hasGradedQuestions">Score requis : {{ percent(quiz.passing_score ?? 70) }}</li>
                    <li v-if="attemptsAllowed">Tentatives : {{ quizAttempts.length }} / {{ attemptsAllowed }}</li>
                  </ul>

                  <!-- Last result -->
                  <div v-if="lastAttempt && !quizInProgress" class="quiz-results mb-4" :class="lastAttempt.passed ? 'border-success' : 'border-danger'">
                    <h5>Résultat de votre tentative n° {{ lastAttempt.attempt_number }}</h5>
                    <p v-if="lastAttempt.points_possible" class="mb-1">
                      Score : {{ percent(lastAttempt.score) }} ({{ pointsLabel(lastAttempt.points_earned, lastAttempt.points_possible) }} points)
                    </p>
                    <p v-else class="mb-1">Quiz envoyé : vos réponses libres seront lues par votre formateur.</p>
                    <p v-if="lastAttempt.timed_out" class="small text-muted mb-1">
                      <i class="bi bi-stopwatch me-1" aria-hidden="true"></i>Temps écoulé : seules les réponses enregistrées avant la fin du temps ont été comptées.
                    </p>
                    <p :class="lastAttempt.passed ? 'text-success fw-bold' : 'text-danger fw-bold'" class="mb-0">
                      {{ lastAttempt.passed ? 'Réussi' : 'Échoué' }}
                    </p>
                  </div>

                  <!-- Correction de la dernière tentative -->
                  <div v-if="lastAttempt && !quizInProgress && quiz.questions?.length" class="quiz-correction mb-4">
                    <h5 class="mb-3">Correction</h5>
                    <p v-if="!correction && hasGradedQuestions" class="small text-muted">
                      Les bonnes réponses s'afficheront une fois le quiz réussi ou toutes vos tentatives utilisées.
                    </p>
                    <div v-for="(question, qIndex) in quiz.questions" :key="question.id" class="quiz-question">
                      <p class="mb-2">
                        <i v-if="questionResult(question.id) === true" class="bi bi-check-circle-fill text-success me-1" aria-label="Bonne réponse"></i>
                        <i v-else-if="questionResult(question.id) === false" class="bi bi-x-circle-fill text-danger me-1" aria-label="Mauvaise réponse"></i>
                        <strong>{{ qIndex + 1 }}. {{ question.question_text }}</strong>
                      </p>
                      <template v-if="isOpenQuestion(question)">
                        <p v-if="openAnswerOf(question.id)" class="open-answer small mb-1">
                          <span class="text-muted">Votre réponse :</span> {{ openAnswerOf(question.id) }}
                        </p>
                        <p class="text-muted small mb-0">{{ OPEN_QUESTION_NOTE }}</p>
                      </template>
                      <ul v-else class="list-unstyled mb-0 small">
                        <li v-for="(option, optIndex) in question.options" :key="optIndex" class="correction-option"
                          :class="optionClass(question.id, optIndex)">
                          <i class="bi me-1" :class="optionIcon(question.id, optIndex)"></i>{{ option.text }}
                          <span v-if="chosenOption(question.id) === optIndex" class="text-muted"> (votre réponse)</span>
                        </li>
                      </ul>
                    </div>
                  </div>

                  <div v-if="quizError" class="alert alert-warning">{{ quizError }}</div>

                  <!-- Questions -->
                  <div v-if="quizInProgress && remainingSeconds !== null" class="quiz-timer" :class="{ urgent: remainingSeconds <= 60 }" role="timer" aria-live="polite">
                    <i class="bi bi-stopwatch me-1"></i>Temps restant : <strong>{{ remainingLabel }}</strong>
                  </div>
                  <form v-if="quizInProgress" @submit.prevent="handleQuizSubmit()">
                    <p class="small text-muted">
                      Votre tentative a commencé : elle compte même si vous quittez la page.
                      <template v-if="quiz.duration_minutes">Le temps continue de s'écouler si vous rechargez la page.</template>
                    </p>
                    <div v-for="(question, qIndex) in quiz.questions" :key="question.id" class="quiz-question">
                      <p><strong>{{ qIndex + 1 }}. {{ question.question_text }}</strong>
                        <template v-if="!isOpenQuestion(question)"> ({{ plural(question.points, 'point') }})</template>
                      </p>
                      <template v-if="isOpenQuestion(question)">
                        <label :for="`answer-${question.id}`" class="visually-hidden">Votre réponse</label>
                        <textarea :id="`answer-${question.id}`" v-model="userAnswers[question.id]" class="form-control"
                          rows="4" maxlength="5000" placeholder="Écrivez votre réponse ici"></textarea>
                        <p class="text-muted small mt-1 mb-0">{{ OPEN_QUESTION_NOTE }}</p>
                      </template>
                      <div v-else class="quiz-options">
                        <div v-for="(option, optIndex) in question.options" :key="optIndex" class="form-check">
                          <input class="form-check-input" type="radio" :name="`question-${question.id}`"
                            :id="`option-${question.id}-${optIndex}`" :value="optIndex" v-model="userAnswers[question.id]">
                          <label class="form-check-label" :for="`option-${question.id}-${optIndex}`">{{ option.text }}</label>
                        </div>
                      </div>
                    </div>
                    <p v-if="unansweredCount > 0" class="text-muted small">
                      {{ plural(unansweredCount, 'question') }} sans réponse.
                    </p>
                    <button type="submit" class="btn btn-success" :disabled="isSubmittingQuiz">
                      <span v-if="isSubmittingQuiz" class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>
                      Envoyer mes réponses
                    </button>
                    <button type="button" class="btn btn-link quiz-later" @click="pauseQuiz">Continuer plus tard</button>
                  </form>

                  <template v-else>
                    <template v-if="!quizPassed && (canAttemptQuiz || pendingQuiz)">
                      <p v-if="pendingQuiz && quiz.duration_minutes" class="small text-muted mb-2">
                        Quiz commencé : le temps continue de s'écouler.
                      </p>
                      <p v-else-if="quiz.duration_minutes" class="small text-muted mb-2">
                        Le chronomètre démarre dès que vous commencez et continue même si vous quittez ou rechargez la page.
                        Une tentative commencée compte.
                      </p>
                      <button class="btn btn-primary" :disabled="isStartingQuiz" @click="startQuiz()">
                        <span v-if="isStartingQuiz" class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>
                        <i v-else class="bi bi-play-circle me-2"></i>{{ startLabel }}
                      </button>
                    </template>
                    <p v-else-if="!quizPassed" class="alert alert-info mb-0">
                      <i class="bi bi-info-circle me-1" aria-hidden="true"></i>{{ NO_ATTEMPT_LEFT }}
                    </p>
                    <p v-else class="text-success mb-2"><i class="bi bi-check-circle-fill me-1"></i>Quiz réussi.</p>
                    <button v-if="quizPassed && stepIndex < steps.length - 1" class="btn btn-outline-primary ms-2" @click="goToStep(stepIndex + 1)">
                      Étape suivante
                    </button>
                  </template>
                </template>
              </template>

              <!-- End of course -->
              <div v-if="progressPercent >= 100" class="alert alert-success mt-4 mb-0 d-flex flex-wrap align-items-center gap-2">
                <span class="me-auto"><i class="bi bi-trophy me-2"></i>Félicitations, vous avez terminé ce cours !</span>
                <RouterLink v-if="certificateReady" to="/certificates" class="btn btn-success btn-sm">
                  <i class="bi bi-award me-1"></i>Voir mon certificat
                </RouterLink>
                <button v-else class="btn btn-success btn-sm" :disabled="claimingCertificate" @click="claimCertificate">
                  <span v-if="claimingCertificate" class="spinner-border spinner-border-sm me-1" role="status"></span>
                  <i v-else class="bi bi-award me-1"></i>Obtenir mon certificat
                </button>
                <div v-if="certificateError" class="w-100 small text-danger">{{ certificateError }}</div>
              </div>
            </div>
          </div>
        </div>

        <!-- Course Outline -->
        <div class="col-lg-4 col-xxl-3">
          <div class="card border-0 shadow-sm course-outline">
            <div class="card-header bg-white py-3">
              <h5 class="mb-0">Plan du cours</h5>
            </div>
            <div class="card-body p-0">
              <div class="list-group list-group-flush">
                <template v-for="section in course.sections" :key="section.id">
                  <div class="list-group-item bg-light">
                    <strong>{{ section.title }}</strong>
                    <small class="text-muted d-block">
                      <template v-if="section.lessons.length">
                        {{ completedLessonsIn(section) }}/{{ section.lessons.length }} {{ pluralWord(section.lessons.length, 'leçon') }}
                      </template>
                      <template v-if="hasQuiz(section)">{{ section.lessons.length ? ' · ' : '' }}quiz</template>
                      <span v-if="isSectionDone(section)" class="text-success"> · terminée</span>
                    </small>
                  </div>
                  <button v-for="step in stepsOf(section)" :key="step.key" type="button"
                    class="list-group-item list-group-item-action"
                    :class="{ active: step.key === currentStep.key }"
                    @click="goToStep(steps.findIndex(s => s.key === step.key))">
                    <div class="d-flex align-items-center">
                      <i class="bi me-2" :class="isStepDone(step, progress) ? 'bi-check-circle-fill' : stepIcon(step)"></i>
                      <div>
                        <div class="small">{{ stepLabel(step) }}</div>
                        <small v-if="step.lesson?.duration" class="text-muted">{{ step.lesson.duration }}</small>
                      </div>
                    </div>
                  </button>
                </template>
              </div>
            </div>
          </div>
        </div>
      </div>
    </template>

    <div v-else-if="course" class="alert alert-info">Ce cours ne contient encore aucune leçon.</div>
  </div>
</template>

<script setup lang="ts">
import { percent } from '../../../services/ui/percent';
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import axios from 'axios';
import {
    getCourseById,
    fetchFullCourseTest,
    markStudentLessonCompleted,
    getMyCourseEnrollmentProgress,
    getMyCertificateForCourse,
    triggerStudentCertificateCheck,
} from '../../../services/api/course';
import { getTestCorrection, type TestCorrection } from '../../../services/api/quiz';
import {
    startQuiz as apiStartQuiz,
    saveQuizDraft,
    submitQuiz,
    type QuizAnswer,
    type QuizAttempt,
    type QuizState,
    type StudentProgress,
} from '../../../services/api/enrollment';
import { getApiErrorMessage } from '../../../services/api/errors';
import { notifySuccess } from '../../../services/ui/feedback';
import { plural, pluralWord } from '../../../services/ui/plural';
import { safeLessonHtml } from '../../../services/course/lessonHtml';
import {
    type Step, hasQuiz, stepsOf, courseSteps, stepPath, isStepDone, lessonIcon, pointsLabel, quizLabel,
} from '../../../services/course/steps';
import LessonVideo from '../../../components/course/LessonVideo.vue';
import type { Course, CourseSection, CourseTest, TestQuestion } from '../../../types/api';

/**
 * The course is walked as a flat list of steps (services/course/steps.ts).
 *
 * Routes: /lesson/:courseId/:lessonId            -> a lesson
 *         /lesson/:courseId/section/:sectionId    -> a section's intro
 *         /lesson/:courseId/section/:sectionId/quiz -> a section's quiz
 */
const OPEN_QUESTION_NOTE = "Réponse libre : elle n'est pas notée, votre formateur pourra la lire.";
const NO_ATTEMPT_LEFT =
  'Vous avez utilisé toutes vos tentatives. Contactez votre formateur : il peut vous en accorder une de plus.';
const TIME_UP = 'Temps écoulé : vos réponses ont été envoyées automatiquement.';

const route = useRoute();
const router = useRouter();

const course = ref<Course | null>(null);
const progress = ref<StudentProgress | null>(null);
const loading = ref(true);
const error = ref<string | null>(null);
const notFound = ref(false);
const notEnrolled = ref(false);
const isCompleting = ref(false);

// Quiz state
const quiz = ref<CourseTest | null>(null);
const isLoadingQuiz = ref(false);
const quizInProgress = ref(false);
const isStartingQuiz = ref(false);
const isSubmittingQuiz = ref(false);
const quizError = ref<string | null>(null);
const userAnswers = ref<Record<number, QuizAnswer | undefined>>({});
// Réponses de la tentative qui vient d'être envoyée (sinon : celles gardées par le serveur).
const submittedAnswers = ref<Record<number, QuizAnswer | undefined>>({});
const correction = ref<TestCorrection | null>(null);

// Chrono du quiz : l'heure de fin vient du serveur (un rechargement ne le remet pas à zéro).
const remainingSeconds = ref<number | null>(null);
let timerHandle: ReturnType<typeof setInterval> | undefined;
let localDeadline = 0;
let draftHandle: ReturnType<typeof setTimeout> | undefined;
/** Enregistrement automatique en cours d'envoi : attendu avant d'envoyer la tentative. */
let draftInFlight: Promise<unknown> | null = null;

// Certificat
const certificateReady = ref(false);
const claimingCertificate = ref(false);
const certificateError = ref<string | null>(null);

// --------------------------------------------------------------------------- //
// Steps
// --------------------------------------------------------------------------- //
const steps = computed<Step[]>(() => courseSteps(course.value?.sections));

const currentKey = computed(() => {
  if (route.params.sectionId) {
    return `${route.params.part === 'quiz' ? 'q' : 's'}${route.params.sectionId}`;
  }
  return `l${route.params.lessonId}`;
});

const stepIndex = computed(() => {
  const i = steps.value.findIndex(s => s.key === currentKey.value);
  return i === -1 ? 0 : i;
});
const currentStep = computed<Step | null>(() => steps.value[stepIndex.value] ?? null);

const goToStep = (index: number) => {
  const step = steps.value[index];
  if (step && course.value) router.push(stepPath(course.value.id, step));
};

const stepLabel = (step: Step) =>
  step.kind === 'lesson' ? step.lesson!.title : step.kind === 'quiz' ? quizLabel(step.section.test?.title) : 'Introduction';

const stepIcon = (step: Step) => {
  if (step.kind === 'quiz') return 'bi-question-circle';
  if (step.kind === 'intro') return 'bi-info-circle';
  return lessonIcon(step.lesson?.type);
};

// --------------------------------------------------------------------------- //
// Progress
// --------------------------------------------------------------------------- //
const progressPercent = computed(() => Math.round(progress.value?.progress_percentage ?? 0));

const attemptsFor = (testId?: number): QuizAttempt[] =>
  (progress.value?.test_attempts ?? []).filter(a => a.test_id === testId);

const completedLessonsIn = (section: CourseSection) =>
  section.lessons.filter(l => progress.value?.completed_lessons.includes(l.id)).length;

const isSectionDone = (section: CourseSection) => !!progress.value?.completed_sections.includes(section.id);

// --------------------------------------------------------------------------- //
// Quiz
// --------------------------------------------------------------------------- //
const isOpenQuestion = (question: TestQuestion) =>
  question.question_type === 'essay' || !question.options?.length;

const quizAttempts = computed(() => attemptsFor(quiz.value?.id));
const lastAttempt = computed(() => quizAttempts.value[quizAttempts.value.length - 1] ?? null);
const quizPassed = computed(() => quizAttempts.value.some(a => a.passed));
// Quiz chronométré pas encore commencé : l'API ne donne que le nombre de questions
// (elles arrivent avec le démarrage du chronomètre), on suppose alors un quiz noté.
const questionsLocked = computed(() => !!quiz.value && !quiz.value.questions);
const questionTotal = computed(() => quiz.value?.questions?.length ?? quiz.value?.question_count ?? 0);
const hasGradedQuestions = computed(() =>
  questionsLocked.value || (quiz.value?.questions ?? []).some(q => !isOpenQuestion(q)));
const pendingQuiz = computed(() =>
  (quiz.value ? progress.value?.quizzes_in_progress?.[String(quiz.value.id)] : undefined) ?? null);
// Tentatives permises, y compris celles accordées par le formateur.
const attemptsAllowed = computed(() => {
  if (!quiz.value?.max_attempts) return null;
  return quiz.value.max_attempts + (progress.value?.extra_attempts?.[String(quiz.value.id)] ?? 0);
});
const canAttemptQuiz = computed(() =>
  !!quiz.value && (attemptsAllowed.value === null || quizAttempts.value.length < attemptsAllowed.value));
const startLabel = computed(() => {
  if (pendingQuiz.value) return 'Reprendre le quiz';
  return quizAttempts.value.length ? 'Repasser le quiz' : 'Commencer le quiz';
});
const unansweredCount = computed(() =>
  (quiz.value?.questions ?? []).filter(q => {
    const answer = userAnswers.value[q.id];
    return answer === undefined || answer === null || (typeof answer === 'string' && !answer.trim());
  }).length);

const stopTimer = () => {
  clearInterval(timerHandle);
  timerHandle = undefined;
  remainingSeconds.value = null;
};

const remainingLabel = computed(() => {
  const total = Math.max(0, remainingSeconds.value ?? 0);
  const minutes = Math.floor(total / 60);
  const seconds = total % 60;
  return `${minutes}:${String(seconds).padStart(2, '0')}`;
});

/** Compte à rebours à partir du temps restant donné par le serveur. */
const startTimer = (seconds: number | null) => {
  stopTimer();
  if (seconds === null || seconds === undefined) return;
  localDeadline = Date.now() + seconds * 1000;
  const tick = () => {
    remainingSeconds.value = Math.max(0, Math.ceil((localDeadline - Date.now()) / 1000));
    if (remainingSeconds.value <= 0) {
      stopTimer();
      quizError.value = TIME_UP;
      void handleQuizSubmit(true);
    }
  };
  tick();
  if (remainingSeconds.value !== null) timerHandle = setInterval(tick, 1000);
};

/** Reprend l'état renvoyé par le serveur : réponses enregistrées et temps restant. */
const applyQuizState = (state: QuizState) => {
  const answers: Record<number, QuizAnswer | undefined> = {};
  for (const [questionId, answer] of Object.entries(state.answers ?? {})) answers[Number(questionId)] = answer;
  userAnswers.value = answers;
  quizInProgress.value = true;
  if (progress.value && quiz.value) {
    progress.value = {
      ...progress.value,
      quizzes_in_progress: {
        ...(progress.value.quizzes_in_progress ?? {}),
        [String(quiz.value.id)]: {
          started_at: state.started_at, deadline: state.deadline,
          remaining_seconds: state.remaining_seconds, answers: state.answers,
        },
      },
    };
  }
  startTimer(state.remaining_seconds);
};

const reloadProgress = async () => {
  if (!course.value) return;
  try {
    progress.value = (await getMyCourseEnrollmentProgress(course.value.id)) as StudentProgress;
  } catch {
    /* la page garde l'état connu */
  }
};

/** Codes renvoyés par le serveur quand le temps est écoulé ou la tentative refusée. */
const apiCode = (err: unknown): string | undefined =>
  axios.isAxiosError(err) ? (err.response?.data as { code?: string } | undefined)?.code : undefined;

/** Commence le quiz, ou reprend la tentative en cours sans jamais en ouvrir une autre. */
const startQuiz = async () => {
  if (!quiz.value || !course.value) return;
  isStartingQuiz.value = true;
  quizError.value = null;
  try {
    const state = await apiStartQuiz(course.value.id, quiz.value.id, !!pendingQuiz.value);
    // Les questions d'un quiz chronométré arrivent avec le démarrage.
    if (state.questions && quiz.value) quiz.value = { ...quiz.value, questions: state.questions };
    applyQuizState(state);
  } catch (err) {
    quizError.value = getApiErrorMessage(err, "Le quiz n'a pas pu commencer. Réessayez dans un instant.");
    await reloadProgress();
    await loadCorrection();
  } finally {
    isStartingQuiz.value = false;
  }
};

/**
 * Enregistre les réponses au fil de l'eau (elles comptent si le temps s'écoule).
 * Un seul envoi à la fois, dans l'ordre : un enregistrement plus ancien, resté
 * lent, ne doit jamais arriver après un plus récent et effacer des réponses.
 */
const saveDraftNow = async () => {
  clearTimeout(draftHandle);
  draftHandle = undefined;
  if (!quizInProgress.value || !quiz.value || !course.value) return;
  const courseId = course.value.id;
  const testId = quiz.value.id;
  const previous = draftInFlight;
  const request = (async () => {
    if (previous) await previous.catch(() => undefined);
    // Tentative envoyée ou temps écoulé entre-temps : plus rien à enregistrer.
    if (!quizInProgress.value || isSubmittingQuiz.value) return undefined;
    return saveQuizDraft(courseId, testId, { ...userAnswers.value });
  })();
  draftInFlight = request;
  try {
    await request;
  } catch (err) {
    if (apiCode(err) === 'TimeUp') {
      stopTimer();
      quizInProgress.value = false;
      quizError.value = 'Temps écoulé : votre tentative a été enregistrée avec les réponses reçues à temps.';
      await reloadProgress();
      await loadCorrection();
    }
  } finally {
    if (draftInFlight === request) draftInFlight = null;
  }
};

watch(userAnswers, () => {
  if (!quizInProgress.value || isSubmittingQuiz.value) return;
  clearTimeout(draftHandle);
  draftHandle = setTimeout(() => { void saveDraftNow(); }, 800);
}, { deep: true });

const pauseQuiz = async () => {
  await saveDraftNow();
  stopTimer();
  quizInProgress.value = false;
};

const quizExhausted = computed(() =>
  attemptsAllowed.value !== null && quizAttempts.value.length >= attemptsAllowed.value && !pendingQuiz.value);

/** Charge les bonnes réponses quand le serveur les donne (quiz réussi ou tentatives épuisées). */
const loadCorrection = async () => {
  correction.value = null;
  if (!course.value || !quiz.value || !(quizPassed.value || quizExhausted.value)) return;
  try {
    correction.value = await getTestCorrection(course.value.id, quiz.value.id);
  } catch {
    correction.value = null;
  }
};

const questionResult = (questionId: number): boolean | null => {
  const row = lastAttempt.value?.questions_summary?.find(q => q.question_id === questionId);
  return row ? row.is_correct : null;
};

/** Option choisie à la dernière tentative : gardée par le serveur, même après un rechargement. */
const chosenOption = (questionId: number): number | null => {
  const sent = submittedAnswers.value[questionId];
  if (typeof sent === 'number') return sent;
  const row = lastAttempt.value?.questions_summary?.find(q => q.question_id === questionId);
  return typeof row?.chosen_option === 'number' ? row.chosen_option : null;
};

const openAnswerOf = (questionId: number): string =>
  lastAttempt.value?.open_answers?.find(a => a.question_id === questionId)?.answer ?? '';

const correctOptions = (questionId: number) =>
  correction.value?.questions.find(q => q.question_id === questionId)?.correct_options ?? [];

const optionClass = (questionId: number, optIndex: number) => {
  if (correctOptions(questionId).includes(optIndex)) return 'is-correct';
  if (chosenOption(questionId) === optIndex) {
    return questionResult(questionId) === true ? 'is-correct' : 'is-wrong';
  }
  return '';
};

const optionIcon = (questionId: number, optIndex: number) => {
  const cls = optionClass(questionId, optIndex);
  if (cls === 'is-correct') return 'bi-check-lg text-success';
  if (cls === 'is-wrong') return 'bi-x-lg text-danger';
  return 'bi-dot text-muted';
};

const loadQuiz = async () => {
  stopTimer();
  clearTimeout(draftHandle);
  quiz.value = null;
  correction.value = null;
  submittedAnswers.value = {};
  quizInProgress.value = false;
  quizError.value = null;
  const testId = currentStep.value?.kind === 'quiz' ? currentStep.value.section.test?.id : undefined;
  if (!testId) return;
  isLoadingQuiz.value = true;
  try {
    quiz.value = await fetchFullCourseTest(testId);
  } catch (err) {
    quizError.value = getApiErrorMessage(err, 'Impossible de charger le quiz.');
  } finally {
    isLoadingQuiz.value = false;
  }
  // Page rechargée pendant le quiz : on reprend la même tentative, au même chronomètre.
  if (pendingQuiz.value) await startQuiz();
  await loadCorrection();
};

const handleQuizSubmit = async (timeUp = false) => {
  if (!quiz.value || !course.value) return;
  if (isSubmittingQuiz.value) return;
  stopTimer();
  // L'enregistrement automatique prévu est annulé, celui déjà parti est attendu :
  // il ne doit jamais arriver au serveur après l'envoi de la tentative.
  clearTimeout(draftHandle);
  draftHandle = undefined;
  isSubmittingQuiz.value = true;
  if (!timeUp) quizError.value = null;
  const answers = { ...userAnswers.value };
  try {
    if (draftInFlight) await draftInFlight.catch(() => undefined);
    progress.value = await submitQuiz(course.value.id, quiz.value.id, answers);
    submittedAnswers.value = answers;
    quizInProgress.value = false;
    if (lastAttempt.value?.timed_out) {
      quizError.value = 'Temps écoulé : seules les réponses enregistrées avant la fin du temps ont été comptées.';
    }
    await loadCorrection();
  } catch (err) {
    quizError.value = getApiErrorMessage(err, "Vos réponses n'ont pas pu être envoyées. Réessayez.");
    if (['TimeUp', 'QuizNotStarted', 'MaxAttemptsReached'].includes(apiCode(err) ?? '')) {
      quizInProgress.value = false;
      await reloadProgress();
      await loadCorrection();
    }
  } finally {
    isSubmittingQuiz.value = false;
  }
};

// --------------------------------------------------------------------------- //
// Certificate (directly from the last step)
// --------------------------------------------------------------------------- //
const checkExistingCertificate = async () => {
  certificateReady.value = false;
  if (!course.value || progressPercent.value < 100) return;
  try {
    certificateReady.value = !!(await getMyCertificateForCourse(course.value.id));
  } catch {
    certificateReady.value = false;
  }
};

const claimCertificate = async () => {
  if (!course.value) return;
  claimingCertificate.value = true;
  certificateError.value = null;
  try {
    const result = await triggerStudentCertificateCheck(course.value.id);
    if (result && typeof result === 'object') {
      certificateReady.value = true;
      notifySuccess('Votre certificat est prêt.');
    } else {
      certificateError.value = "Les conditions pour obtenir le certificat ne sont pas encore remplies.";
    }
  } catch (err) {
    certificateError.value = getApiErrorMessage(err, "Le certificat n'a pas pu être délivré.");
  } finally {
    claimingCertificate.value = false;
  }
};

// --------------------------------------------------------------------------- //
// Lessons
// --------------------------------------------------------------------------- //
const completeLesson = async () => {
  const step = currentStep.value;
  if (!course.value || !step?.lesson) return;
  isCompleting.value = true;
  try {
    progress.value = (await markStudentLessonCompleted(course.value.id, step.lesson.id)) as StudentProgress;
    if (stepIndex.value < steps.value.length - 1) goToStep(stepIndex.value + 1);
  } catch (err: any) {
    error.value = getApiErrorMessage(err, "Impossible d'enregistrer la leçon.");
  } finally {
    isCompleting.value = false;
  }
};


// --------------------------------------------------------------------------- //
// Loading
// --------------------------------------------------------------------------- //
const loadCourse = async () => {
  loading.value = true;
  error.value = null;
  notFound.value = false;
  notEnrolled.value = false;
  const courseId = Number(route.params.courseId);
  if (!courseId) {
    notFound.value = true;
    loading.value = false;
    return;
  }
  try {
    course.value = await getCourseById(courseId);
    try {
      progress.value = (await getMyCourseEnrollmentProgress(courseId)) as StudentProgress;
    } catch {
      notEnrolled.value = true;
      error.value = "Vous n'êtes pas inscrit à ce cours.";
    }
  } catch (err) {
    if (axios.isAxiosError(err) && err.response?.status === 404) notFound.value = true;
    else error.value = getApiErrorMessage(err, 'Erreur lors du chargement du cours.');
  } finally {
    loading.value = false;
  }
  // Adresse d'une étape qui n'existe plus dans ce cours : première étape
  // (le changement d'adresse recharge alors le quiz s'il y en a un).
  if (course.value && !error.value && !notFound.value && steps.value.length
      && !steps.value.some(s => s.key === currentKey.value)) {
    await router.replace(stepPath(course.value.id, steps.value[0]));
    await checkExistingCertificate();
    return;
  }
  await Promise.all([loadQuiz(), checkExistingCertificate()]);
};

watch(() => route.params.courseId, (id, oldId) => { if (id && id !== oldId) loadCourse(); });
watch(currentKey, () => loadQuiz());

watch(progressPercent, (value, old) => { if (value >= 100 && old < 100) checkExistingCertificate(); });

onMounted(loadCourse);
onBeforeUnmount(() => {
  stopTimer();
  if (draftHandle) void saveDraftNow();
});
</script>

<style scoped>
.lesson-viewer { min-width: 0; }

/* Barre du haut : le titre se coupe au lieu de déborder sur téléphone. */
.viewer-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.75rem 1.25rem;
  padding: 0.75rem 1rem;
  background: #fff;
  border-radius: 0.5rem;
}
.viewer-back {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex: 1 1 260px;
  min-width: 0;
  color: inherit;
  font-size: 1.1rem;
  font-weight: 600;
  text-decoration: none;
}
.viewer-back:hover { color: var(--bs-primary); }
/* Flèches d'étape et lien « Continuer plus tard » : style.css donne un fond
   plein à tous les .btn, on rétablit ici un contour et un simple lien. */
.viewer-nav .btn {
  padding: 0.375rem 0.75rem;
  border: 1px solid var(--bs-primary);
  background: #fff;
  color: var(--bs-primary);
}
.viewer-nav .btn:hover:not(:disabled) { background: var(--bs-primary); color: #fff; }
.viewer-nav .btn:disabled { border-color: #ced4da; color: #adb5bd; opacity: 1; }
.quiz-later.btn {
  margin-left: 0.5rem;
  background: transparent;
  color: var(--bs-primary);
  text-decoration: underline;
}
.quiz-later.btn:hover { background: transparent; box-shadow: none; color: var(--bs-secondary); }
.viewer-title {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.viewer-tools {
  display: flex;
  align-items: center;
  gap: 1rem;
  margin-left: auto;
}
.viewer-progress .progress { width: 180px; }
@media (max-width: 575.98px) {
  .viewer-tools { width: 100%; margin-left: 0; }
  .viewer-progress { flex: 1; min-width: 0; }
  .viewer-progress .progress { width: 100%; }
}

.viewer-missing > .bi { font-size: 3rem; color: var(--bs-primary); }

.quiz-question {
  margin-bottom: 1.5rem;
  padding: 1rem;
  background-color: #f8f9fa;
  border-radius: 0.25rem;
}
.open-answer { white-space: pre-line; }
.quiz-timer {
  position: sticky;
  top: 0.5rem;
  z-index: 2;
  display: inline-block;
  margin-bottom: 1rem;
  padding: 0.4rem 0.9rem;
  border-radius: 999px;
  background: #eaf2ff;
  color: #1a3f8a;
  font-size: 0.9rem;
}
.quiz-timer.urgent {
  background: #fdecea;
  color: #b42318;
}
.correction-option {
  padding: 0.25rem 0.5rem;
  border-radius: 6px;
}
.correction-option.is-correct { background: #e8f6ee; }
.correction-option.is-wrong { background: #fdecea; }
@media (min-width: 992px) {
  .course-outline {
    position: sticky;
    top: 1rem;
    max-height: calc(100vh - 2rem);
    overflow-y: auto;
  }
}
.quiz-results {
  padding: 1rem;
  border: 1px solid #ccc;
  border-radius: 0.25rem;
}
.progress-bar {
  background-color: var(--bs-primary);
}

.lesson-content {
  font-size: 1.1rem;
  line-height: 1.8;
  overflow-wrap: anywhere;
}

.lesson-content :deep(table) {
  width: 100%;
  border-collapse: collapse;
  margin: 1rem 0;
  display: block;
  overflow-x: auto;
}
.lesson-content :deep(th),
.lesson-content :deep(td) {
  border: 1px solid #cbd5e1;
  padding: 8px 10px;
  vertical-align: top;
}
.lesson-content :deep(th) { background: #f4f7fb; font-weight: 700; text-align: left; }
.lesson-content :deep(td p),
.lesson-content :deep(th p) { margin: 0; }

.lesson-content :deep(img) {
  max-width: 100%;
  height: auto;
  margin: 1rem 0;
}
.lesson-content :deep(iframe) {
  width: 100%;
  max-width: 100%;
  aspect-ratio: 16 / 9;
  height: auto;
  border: 0;
}

.list-group-item.active {
  background-color: var(--bs-primary);
  border-color: var(--bs-primary);
}

.list-group-item:not(.active):hover {
  background-color: var(--bs-light);
}
</style>
