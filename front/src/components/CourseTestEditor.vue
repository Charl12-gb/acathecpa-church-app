<template>
  <!-- Displayed by Vue (no Bootstrap JS): closing it always restores the page
       (no leftover backdrop, body padding or horizontal scroll). -->
  <Teleport to="body">
  <div
    class="modal fade show d-block course-test-modal"
    :id="modalId"
    ref="modalElement"
    tabindex="-1"
    role="dialog"
    aria-modal="true"
    aria-labelledby="testModalLabel"
    @click.self="close"
    @keydown.esc="close"
  >
    <div class="modal-dialog modal-xl modal-dialog-scrollable">
      <div class="modal-content">
        <div class="modal-header">
          <h5 class="modal-title" id="testModalLabel">
            {{ test.id ? 'Modifier le quiz' : 'Créer un quiz' }}
          </h5>
          <button type="button" class="btn-close" aria-label="Fermer" @click="close"></button>
        </div>
        
        <div class="modal-body">
          <div v-if="isLoading && !test.id" class="text-center py-5">
            <div class="spinner-border text-primary" role="status">
              <span class="visually-hidden">Chargement du test...</span>
            </div>
            <p>Chargement du test...</p>
          </div>

          <div v-if="error" class="alert alert-danger" role="alert">
            {{ error }}
          </div>

          <div class="row" v-if="(!(isLoading && !test.id))">
            <div class="col-lg-4">
              <div class="card border-0 shadow-sm">
                <div class="card-header bg-white py-3">
                  <h6 class="mb-0">Paramètres du test</h6>
                </div>
                <div class="card-body">
                  <div class="mb-3">
                    <label class="form-label">Titre du quiz</label>
                    <input type="text" class="form-control" v-model="test.title" placeholder="Ex : Quiz sur le livre de la Genèse" required>
                  </div>
                  <div class="mb-3">
                    <label class="form-label">Description</label>
                    <textarea class="form-control" v-model="test.description" rows="3" placeholder="Consignes données aux étudiants"></textarea>
                  </div>
                  <div class="mb-3">
                    <label class="form-label" for="quiz-duration">Durée (minutes)</label>
                    <input id="quiz-duration" type="number" class="form-control" :class="{ 'is-invalid': fieldErrors.duration_minutes }"
                      v-model.number="test.duration_minutes" min="1" step="1" placeholder="Sans limite">
                    <div v-if="fieldErrors.duration_minutes" class="invalid-feedback">{{ fieldErrors.duration_minutes }}</div>
                    <div v-else class="form-text">Laissez vide pour ne pas limiter le temps.</div>
                  </div>
                  <div class="mb-3">
                    <label class="form-label" for="quiz-passing-score">Score minimum (%)</label>
                    <input id="quiz-passing-score" type="number" class="form-control" :class="{ 'is-invalid': fieldErrors.passing_score }"
                      v-model.number="test.passing_score" min="0" max="100" step="1" required>
                    <div v-if="fieldErrors.passing_score" class="invalid-feedback">{{ fieldErrors.passing_score }}</div>
                    <div v-else class="form-text">De 0 à 100 %.</div>
                  </div>
                  <div class="mb-3">
                    <label class="form-label" for="quiz-max-attempts">Nombre de tentatives maximum</label>
                    <input id="quiz-max-attempts" type="number" class="form-control" :class="{ 'is-invalid': fieldErrors.max_attempts }"
                      v-model.number="test.max_attempts" min="1" step="1" placeholder="Illimité">
                    <div v-if="fieldErrors.max_attempts" class="invalid-feedback">{{ fieldErrors.max_attempts }}</div>
                    <div v-else class="form-text">Laissez vide pour des tentatives illimitées.</div>
                  </div>
                </div>
              </div>
            </div>
            <div class="col-lg-8">
              <div class="card border-0 shadow-sm mb-4">
                <div class="card-header bg-white py-3">
                  <div class="d-flex flex-wrap justify-content-between align-items-center gap-2">
                    <h6 class="mb-0">Questions</h6>
                    <div class="d-flex flex-wrap align-items-start gap-2">
                    <AiButton v-if="aiSources" action="course_quiz" label="Proposer des questions avec Claude" size="sm"
                      :disabled-reason="isLoading ? 'Patientez pendant l’enregistrement du quiz.' : null"
                      @click="aiQuizOpen = true" />
                    <div class="dropdown">
                      <button class="btn btn-outline-primary btn-sm dropdown-toggle" type="button" data-bs-toggle="dropdown" :disabled="isLoading">
                        <i class="bi bi-plus-circle me-2"></i>Ajouter une question
                      </button>
                      <ul class="dropdown-menu">
                        <li><button class="dropdown-item" @click="addQuestion('multiple_choice')"><i class="bi bi-list-check me-2"></i>Choix multiple</button></li>
                        <li><button class="dropdown-item" @click="addQuestion('true-false')"><i class="bi bi-check2-circle me-2"></i>Vrai/Faux</button></li>
                        <li><button class="dropdown-item" @click="addQuestion('essay')"><i class="bi bi-text-paragraph me-2"></i>Réponse libre</button></li>
                      </ul>
                    </div>
                    </div>
                  </div>
                </div>
                <div class="card-body">
                  <div v-if="test.questions?.length === 0" class="text-center text-muted py-3">
                    Aucune question ajoutée pour le moment.
                  </div>
                  
                  <div v-for="(question, index) in test.questions" :key="question.id || `new-${index}`" class="mb-4 p-3 border rounded">
                    <div class="d-flex justify-content-between align-items-start mb-3">
                      <h6 class="mb-0">Question {{ index + 1 }} ({{ getQuestionTypeLabel(question.question_type) }})</h6>
                      <button class="btn btn-outline-danger btn-sm" @click="removeQuestion(index, question?.id)" :disabled="isLoading">
                        <i class="bi bi-trash"></i>
                      </button>
                    </div>
                    
                    <div class="mb-3">
                      <label class="form-label">Texte de la question</label>
                      <textarea class="form-control" v-model="question.question_text" rows="2" placeholder="Saisissez votre question" required></textarea>
                    </div>

                    <!-- Multiple Choice Options -->
                    <div v-if="question.question_type === 'multiple_choice'" class="mb-3">
                      <label class="form-label d-block mb-2">Options de réponse :</label>
                      <div v-for="(option, optIndex) in question.options" :key="optIndex" class="d-flex align-items-center mb-2">
                        <input 
                          type="text" 
                          class="form-control me-2" 
                          v-model="option.text" 
                          :placeholder="'Option ' + (optIndex + 1)"
                          required
                        >
                        <div class="form-check me-2">
                          <input 
                            class="form-check-input" 
                            type="checkbox" 
                            v-model="option.is_correct" 
                            :id="`q_${index}_opt_${optIndex}_correct`"
                          >
                          <label class="form-check-label" :for="`q_${index}_opt_${optIndex}_correct`">
                            Correcte
                          </label>
                        </div>
                        <button 
                          class="btn btn-outline-danger btn-sm" 
                          @click="removeOptionFromQuestion(index, optIndex)" 
                          :disabled="isLoading || (question.options && question.options.length <= 2)"
                        >
                          <i class="bi bi-trash"></i>
                        </button>
                      </div>
                      <button class="btn btn-sm btn-outline-secondary mt-2" @click="addOptionToQuestion(index)" :disabled="isLoading">
                        Ajouter une option
                      </button>
                    </div>

                    <!-- True/False Options -->
                    <div v-if="question.question_type === 'true-false'" class="mb-3">
                      <label class="form-label d-block mb-2">Réponse correcte :</label>
                      <div class="form-check mb-2">
                        <input 
                          class="form-check-input" 
                          type="radio" 
                          :name="`true_false_${index}`" 
                          :id="`q_${index}_true`"
                          :value="true"
                          v-model="question.correct_answer"
                        >
                        <label class="form-check-label" :for="`q_${index}_true`">
                          Vrai
                        </label>
                      </div>
                      <div class="form-check">
                        <input 
                          class="form-check-input" 
                          type="radio" 
                          :name="`true_false_${index}`" 
                          :id="`q_${index}_false`"
                          :value="false"
                          v-model="question.correct_answer"
                        >
                        <label class="form-check-label" :for="`q_${index}_false`">
                          Faux
                        </label>
                      </div>
                    </div>

                    <!-- Essay Question Info -->
                    <div v-if="question.question_type === 'essay'" class="mb-3">
                      <div class="alert alert-info">
                        <i class="bi bi-info-circle me-2"></i>
                        Réponse libre : l'étudiant écrit sa réponse, elle n'entre pas dans la note.
                        Vous pourrez la lire dans la page Étudiants du cours.
                      </div>
                    </div>

                    <!-- A free answer is not graded: no points to give. -->
                    <div v-if="question.question_type !== 'essay'" class="row g-3">
                      <div class="col-md-6">
                        <label class="form-label">Points</label>
                        <input type="number" class="form-control" v-model.number="question.points" min="1" required>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div class="modal-footer">
          <button
            v-if="test.id"
            type="button"
            class="btn btn-outline-danger me-auto"
            :disabled="isLoading || saving"
            @click="deleteQuiz"
          >
            <i class="bi bi-trash me-2"></i>Supprimer le quiz
          </button>
          <button type="button" class="btn btn-secondary" :disabled="saving" @click="close">
            Annuler
          </button>
          <button type="button" class="btn btn-primary" @click="saveTest" :disabled="isLoading">
            <span v-if="isLoading" class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>
            <i v-else class="bi bi-save me-2"></i>
            {{ isLoading ? 'Enregistrement...' : (test.id ? 'Mettre à jour' : 'Enregistrer') }}
          </button>
        </div>
      </div>
    </div>
  </div>
  <div class="modal-backdrop fade show"></div>
  </Teleport>
  <AiQuizDialog
    v-if="aiSources"
    :open="aiQuizOpen"
    :course-title="aiCourseTitle || test.title"
    :sources="aiSources"
    :save-label="saveLabel"
    @close="aiQuizOpen = false"
    @apply="addAiQuestions"
  />
</template>

<script lang="ts">
export default {
  name: 'CourseTestEditor',
};
</script>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, computed, nextTick, watch } from 'vue';
import {
  getCourseTestBySectionId,
  createCourseTest,
  updateCourseTest,
  deleteCourseTest,
  createTestQuestion,
  updateTestQuestion,
  deleteTestQuestion
} from '../services/api/course';
import type {
  CourseTest,
  TestQuestion,
} from '../types/api';
import { confirmAction, notifyError, notifySuccess } from '../services/ui/feedback';
import { getApiErrorMessage } from '../services/api/errors';
import AiButton from './ai/AiButton.vue';
import AiQuizDialog, { type QuizSource } from './ai/AiQuizDialog.vue';
import type { AiQuizQuestion } from '../services/api/ai';

// Props
interface Props {
  sectionId: number | null;
  modalId?: string;
  /** Assistant IA : titre du cours et textes des leçons, pour proposer des questions. */
  aiCourseTitle?: string;
  aiSources?: QuizSource[];
}

const props = withDefaults(defineProps<Props>(), {
  modalId: 'testEditorModal',
  aiCourseTitle: '',
  aiSources: undefined,
});

// `saved` / `deleted` let the course editor refresh its summary of this
// section's quiz; `close` asks it to remove the window.
const emit = defineEmits<{ (e: 'saved', test: CourseTest): void; (e: 'deleted'): void; (e: 'close'): void }>();

// Closing is always possible, except while the quiz is being saved.
const saving = ref(false);
const close = () => {
  if (!saving.value) emit('close');
};

// Reactive state
const isLoading = ref(false);
const error = ref<string | null>(null);
const modalElement = ref<HTMLElement>();

interface FormTestQuestion {
  id?: number;
  question_text: string;
  question_type: 'multiple_choice' | 'true-false' | 'essay';
  options?: Array<{ text: string; is_correct: boolean }>;
  points: number;
  correct_answer?: boolean;
}

// Empty duration: no time limit. Empty attempts: unlimited (same meaning as the API).
type FormNumber = number | null | '';
const test = ref<{
  id?: number;
  title: string;
  description: string;
  duration_minutes: FormNumber;
  passing_score: FormNumber;
  max_attempts: FormNumber;
  questions: FormTestQuestion[];
}>({
  title: 'Nouveau Quiz',
  description: '',
  duration_minutes: 60,
  passing_score: 70,
  max_attempts: 3,
  questions: [],
});

const isEmpty = (value: FormNumber) => value === null || value === '' || value === undefined;

// Bounds of the quiz settings (the API checks the same ones).
const fieldErrors = computed(() => {
  const errors: Record<string, string> = {};
  const { duration_minutes: duration, passing_score: score, max_attempts: attempts } = test.value;
  if (!isEmpty(duration) && !(Number.isInteger(duration) && (duration as number) >= 1)) {
    errors.duration_minutes = 'Au moins 1 minute, ou laissez vide pour ne pas limiter le temps.';
  }
  if (isEmpty(score) || !(Number.isInteger(score) && (score as number) >= 0 && (score as number) <= 100)) {
    errors.passing_score = 'Indiquez un score entre 0 et 100 %.';
  }
  if (!isEmpty(attempts) && !(Number.isInteger(attempts) && (attempts as number) >= 1)) {
    errors.max_attempts = 'Au moins 1 tentative, ou laissez vide pour des tentatives illimitées.';
  }
  return errors;
});

// A « Vrai/Faux » question is stored as a choice between « Vrai » and « Faux »:
// recognised as such when the quiz is opened again.
const norm = (text: string | undefined) => (text || '').trim().toLowerCase();
const trueFalseAnswer = (q: TestQuestion): boolean | null => {
  const options = q.options || [];
  if (q.question_type !== 'multiple_choice' || options.length !== 2) return null;
  const yes = options.find(o => ['vrai', 'true'].includes(norm(o.text)));
  const no = options.find(o => ['faux', 'false'].includes(norm(o.text)));
  if (!yes || !no || yes.is_correct === no.is_correct) return null;
  return !!yes.is_correct;
};

const isFormValid = computed(() => {
  if (!test.value.title.trim()) return false;
  if (test.value.questions.length === 0) return false;
  
  return test.value.questions.every(question => {
    if (!question.question_text.trim()) return false;
    if (question.points < 1) return false;
    
    if (question.question_type === 'multiple_choice') {
      if (!question.options || question.options.length < 2) return false;
      if (!question.options.some(opt => opt.is_correct)) return false;
      if (!question.options.every(opt => opt.text.trim())) return false;
    }
    
    if (question.question_type === 'true-false') {
      if (question.correct_answer === undefined) return false;
    }
    
    return true;
  });
});

const loadTest = async () => {
  if (!props.sectionId) return;
  isLoading.value = true;
  error.value = null;
  
  try {
    const fetchedTest: CourseTest = await getCourseTestBySectionId(props.sectionId);

    if (!fetchedTest || !fetchedTest.id) {
      test.value = {
        title: 'Nouveau Quiz',
        description: '',
        duration_minutes: 60,
        passing_score: 70,
        max_attempts: 3,
        questions: [],
      };
      return;
    }
    
    // The saved values, as saved: 0 % stays 0 %, empty stays empty.
    test.value = {
      id: fetchedTest.id,
      title: fetchedTest.title,
      description: fetchedTest.description ?? '',
      duration_minutes: fetchedTest.duration_minutes || null,
      passing_score: fetchedTest.passing_score ?? 70,
      max_attempts: fetchedTest.max_attempts || null,
      questions: (fetchedTest.questions || []).map((q: TestQuestion) => {
        const trueFalse = trueFalseAnswer(q);
        const formQuestion: FormTestQuestion = {
          id: q.id,
          question_text: q.question_text,
          question_type: trueFalse !== null ? 'true-false' : q.question_type === 'multiple_choice' ? 'multiple_choice' : 'essay',
          points: q.points || 1,
        };

        if (trueFalse !== null) {
          formQuestion.correct_answer = trueFalse;
        } else if (formQuestion.question_type === 'multiple_choice') {
          formQuestion.options = q.options && q.options.length > 0
            ? q.options.map(opt => ({ text: opt.text, is_correct: opt.is_correct }))
            : [{ text: '', is_correct: false }, { text: '', is_correct: false }];
        }

        return formQuestion;
      }),
    };
  } catch (err) {
    console.error('Error loading test:', err);
    error.value = getApiErrorMessage(err, 'Le quiz n’a pas pu être chargé. Fermez la fenêtre puis réessayez.');
  } finally {
    isLoading.value = false;
  }
};

// Watch pour surveiller les changements de sectionId
watch(() => props.sectionId, () => {
  loadTest();
}, { immediate: true });

const getQuestionTypeLabel = (type: string) => {
  const labels = {
    'multiple_choice': 'Choix multiple',
    'true-false': 'Vrai/Faux',
    'essay': 'Réponse libre'
  };
  return labels[type as keyof typeof labels] || type;
};

// Questions proposées par Claude (déjà cochées dans l'aperçu) : ajoutées au quiz,
// enregistrées ensuite avec le bouton habituel « Enregistrer ».
const aiQuizOpen = ref(false);
const addAiQuestions = (questions: AiQuizQuestion[]) => {
  for (const q of questions) {
    if (q.question_type === 'essay') {
      test.value.questions.push({ question_text: q.question_text, question_type: 'essay', points: 1 });
      continue;
    }
    const options = (q.options || []).map(opt => ({ text: opt.text, is_correct: !!opt.is_correct }));
    const trueFalse = trueFalseAnswer({ question_type: 'multiple_choice', options } as TestQuestion);
    test.value.questions.push(trueFalse !== null
      ? { question_text: q.question_text, question_type: 'true-false', correct_answer: trueFalse, points: q.points || 1 }
      : { question_text: q.question_text, question_type: 'multiple_choice', options, points: q.points || 1 });
  }
  notifySuccess(questions.length > 1
    ? `${questions.length} questions ajoutées. Relisez-les, puis cliquez sur « ${saveLabel.value} ».`
    : `Question ajoutée. Relisez-la, puis cliquez sur « ${saveLabel.value} ».`);
};

// Libellé du bouton d'enregistrement du quiz, repris dans les messages de Claude.
const saveLabel = computed(() => (test.value.id ? 'Mettre à jour' : 'Enregistrer'));

const addQuestion = (type: 'multiple_choice' | 'true-false' | 'essay') => {
  const newQuestion: FormTestQuestion = {
    question_text: '',
    question_type: type,
    points: 1,
  };
  
  if (type === 'multiple_choice') {
    newQuestion.options = [
      { text: '', is_correct: false },
      { text: '', is_correct: false },
      { text: '', is_correct: false },
      { text: '', is_correct: false }
    ];
  } else if (type === 'true-false') {
    newQuestion.correct_answer = true;
  }
  
  test.value.questions.push(newQuestion);
};

const removeQuestion = async (index: number, questionId: number | null = null) => {
  if (!questionId) {
    test.value.questions.splice(index, 1);
    return;
  }
  const confirmed = await confirmAction({
    title: 'Supprimer cette question ?',
    text: 'Elle est retirée du quiz immédiatement.',
    confirmText: 'Supprimer',
    danger: true,
  });
  if (!confirmed) return;
  try {
    await deleteTestQuestion(questionId);
    const current = test.value.questions.findIndex(q => q.id === questionId);
    if (current !== -1) test.value.questions.splice(current, 1);
  } catch (err) {
    notifyError(getApiErrorMessage(err, 'La question n’a pas pu être supprimée.'));
  }
};

const addOptionToQuestion = (questionIndex: number) => {
  const question = test.value.questions[questionIndex];
  if (question.question_type === 'multiple_choice') {
    if (!question.options) {
      question.options = [];
    }
    question.options.push({ text: '', is_correct: false });
  }
};

const removeOptionFromQuestion = (questionIndex: number, optionIndex: number) => {
  const question = test.value.questions[questionIndex];
  if (question.options && question.options.length > 2) {
    question.options.splice(optionIndex, 1);
  }
};

const prepareQuestionForAPI = (question: FormTestQuestion) => {
  const baseQuestion = {
    question_text: question.question_text,
    points: question.points,
  };
  
  if (question.question_type === 'true-false') {
    return {
      ...baseQuestion,
      question_type: 'multiple_choice',
      options: [
        { text: 'Vrai', is_correct: question.correct_answer === true },
        { text: 'Faux', is_correct: question.correct_answer === false }
      ]
    };
  } else if (question.question_type === 'multiple_choice') {
    return {
      ...baseQuestion,
      question_type: 'multiple_choice',
      options: question.options || []
    };
  } else {
    return {
      ...baseQuestion,
      question_type: 'essay',
      options: []
    };
  }
};

// Empty fields are sent as null: no time limit, unlimited attempts.
const settingsPayload = () => ({
  duration_minutes: isEmpty(test.value.duration_minutes) ? null : test.value.duration_minutes,
  passing_score: test.value.passing_score,
  max_attempts: isEmpty(test.value.max_attempts) ? null : test.value.max_attempts,
});

// The whole quiz, with its questions. Students' progress is recalculated by the server.
const deleteQuiz = async () => {
  if (!test.value.id) return;
  const confirmed = await confirmAction({
    title: 'Supprimer ce quiz ?',
    text: 'Le quiz et toutes ses questions seront supprimés définitivement. La progression des étudiants inscrits sera recalculée sans ce quiz.',
    confirmText: 'Supprimer le quiz',
    danger: true,
  });
  if (!confirmed) return;
  saving.value = true;
  error.value = null;
  try {
    await deleteCourseTest(test.value.id);
    notifySuccess('Quiz supprimé.');
    emit('deleted');
    saving.value = false;
    emit('close');
  } catch (err) {
    error.value = getApiErrorMessage(err, 'Le quiz n’a pas pu être supprimé. Réessayez dans un instant.');
  } finally {
    saving.value = false;
  }
};

const saveTest = async () => {
  if (!props.sectionId) {
    error.value = 'Enregistrez d’abord le cours pour pouvoir créer le quiz de cette section.';
    return;
  }

  if (Object.keys(fieldErrors.value).length) {
    error.value = 'Corrigez les paramètres du quiz signalés en rouge.';
    return;
  }
  if (!isFormValid.value) {
    error.value = test.value.questions.length === 0
      ? 'Ajoutez au moins une question.'
      : 'Complétez le titre et chaque question (texte, options et au moins une bonne réponse).';
    return;
  }

  isLoading.value = true;
  saving.value = true;
  error.value = null;

  try {
    let savedTest: CourseTest;

    if (test.value.id) {
      const testPayload: any = {
        title: test.value.title,
        description: test.value.description as string | undefined,
        ...settingsPayload(),
      };

      savedTest = await updateCourseTest(test.value.id, testPayload);

      for (const [index, q] of test.value.questions.entries()) {
        const questionPayload = prepareQuestionForAPI(q);

        if (q.id) {
          await updateTestQuestion(q.id, questionPayload as any);
        } else {
          const newQ = await createTestQuestion(test.value.id!, {
            ...questionPayload,
            test_id: test.value.id!,
          } as any);
          test.value.questions[index].id = newQ.id;
        }
      }

    } else {
      const testPayload: any = {
        title: test.value.title,
        description: test.value.description || undefined,
        ...settingsPayload(),
        section_id: props.sectionId,
        questions: [],
      };

      savedTest = await createCourseTest(props.sectionId, testPayload);
      test.value.id = savedTest.id;

      // Crée les questions
      for (const [index, q] of test.value.questions.entries()) {
        const questionPayload = prepareQuestionForAPI(q);
        const newQ = await createTestQuestion(savedTest.id!, {
          ...questionPayload,
          test_id: savedTest.id!,
        } as any);
        test.value.questions[index].id = newQ.id;
      }
    }

    emit('saved', { ...savedTest, questions: test.value.questions as any });
    notifySuccess('Quiz enregistré.');
    isLoading.value = false;
    saving.value = false;
    emit('close');

  } catch (err) {
    console.error('Error saving test:', err);
    error.value = getApiErrorMessage(err, "Le quiz n'a pas pu être enregistré.", {
      question_text: 'Question', options: 'Options', passing_score: 'Score minimum',
      max_attempts: 'Tentatives', duration_minutes: 'Durée',
    });
  } finally {
    isLoading.value = false;
    saving.value = false;
  }
};

// The page behind does not scroll while the window is open; restored on close.
let previousOverflow = '';
onMounted(async () => {
  previousOverflow = document.body.style.overflow;
  document.body.style.overflow = 'hidden';
  await nextTick();
  modalElement.value?.focus();
});
onBeforeUnmount(() => {
  document.body.style.overflow = previousOverflow;
});
</script>

<style scoped>
.modal-xl {
  max-width: 1200px;
}

.card {
  transition: transform 0.2s;
}

.card:hover {
  transform: translateY(-2px);
}

.form-check-input:checked {
  background-color: #0d6efd;
  border-color: #0d6efd;
}

.alert {
  border-radius: 0.375rem;
}
</style>