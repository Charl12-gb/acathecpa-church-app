<template>
  <div class="container-fluid py-4 course-students-page">
    <RouterLink to="/manage-courses" class="small text-decoration-none">
      <i class="bi bi-arrow-left me-1"></i>Mes cours
    </RouterLink>
    <h2 class="mt-2 mb-1 text-break">Étudiants{{ course ? ` · ${course.title}` : '' }}</h2>
    <p class="text-muted mb-4">Progression, résultats aux quiz, réponses libres et certificats de chaque inscrit.</p>

    <div v-if="loading" class="text-center py-5">
      <div class="spinner-border text-primary" role="status"><span class="visually-hidden">Chargement...</span></div>
    </div>
    <div v-else-if="error" class="alert alert-danger">{{ error }}</div>
    <div v-else-if="!students.length" class="alert alert-info">Aucun étudiant inscrit à ce cours pour le moment.</div>

    <template v-else>
      <div class="row g-3 mb-4">
        <div v-for="tile in tiles" :key="tile.label" class="col-6 col-md-3">
          <div class="card border-0 shadow-sm h-100">
            <div class="card-body">
              <div class="text-muted small">{{ tile.label }}</div>
              <div class="fs-4 fw-semibold">{{ tile.value }}</div>
            </div>
          </div>
        </div>
      </div>

      <div class="d-flex flex-wrap gap-2 align-items-center mb-3">
        <label for="student-search" class="visually-hidden">Rechercher un étudiant</label>
        <input id="student-search" v-model.trim="search" class="form-control filter-input"
          placeholder="Rechercher un nom ou un email">
        <select id="student-filter" v-model="status" class="form-select filter-select" aria-label="Filtrer par état">
          <option value="all">Tous les étudiants</option>
          <option value="not_started">Pas encore commencé</option>
          <option value="in_progress">En cours</option>
          <option value="completed">Terminé (100 %)</option>
        </select>
      </div>

      <!-- Wide screens: a table (scrolls inside its card if needed);
           phones: one card per student (see the styles below). -->
      <div class="card border-0 shadow-sm students-card">
       <div class="table-responsive">
        <table class="table align-middle mb-0 students-table">
          <thead class="table-light">
            <tr>
              <th class="col-student">Étudiant</th>
              <th>Inscrit le</th>
              <th class="col-progress">Progression</th>
              <th v-for="q in quizTitles" :key="q.id" class="col-quiz"><span class="quiz-head" :title="q.title">{{ q.title }}</span></th>
              <th>Dernière activité</th>
              <th>Certificat</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="s in visible" :key="s.user_id">
              <tr class="student-row">
                <td data-label="Étudiant">
                  <div class="fw-semibold">{{ s.name }}</div>
                  <small class="text-muted text-break d-block">{{ s.email }}</small>
                  <button v-if="hasAttempts(s)" type="button" class="btn btn-sm btn-link p-0 detail-toggle"
                    :aria-expanded="expanded === s.user_id" @click="expanded = expanded === s.user_id ? null : s.user_id">
                    {{ expanded === s.user_id ? 'Masquer les tentatives' : 'Voir les tentatives' }}
                  </button>
                </td>
                <td data-label="Inscrit le" class="text-nowrap">{{ formatDate(s.enrolled_at) }}</td>
                <td data-label="Progression">
                  <div class="progress-cell">
                    <div class="progress" style="height: 8px" role="progressbar" :aria-valuenow="s.progress_percentage" aria-valuemin="0" aria-valuemax="100">
                      <div class="progress-bar" :class="isFinished(s) ? 'bg-success' : ''" :style="{ width: Math.min(100, s.progress_percentage) + '%' }"></div>
                    </div>
                    <small class="text-muted">{{ percent(s.progress_percentage) }} · {{ plural(s.completed_lessons, 'leçon') }}</small>
                    <div><span class="badge state-badge" :class="`state-${stateOf(s)}`">{{ STATE_LABELS[stateOf(s)] }}</span></div>
                  </div>
                </td>
                <td v-for="q in s.quizzes" :key="q.test_id" :data-label="q.title" class="quiz-cell">
                  <span v-if="!q.attempts && !q.in_progress" class="text-muted">—</span>
                  <template v-else>
                    <span v-if="q.attempts" :class="q.passed ? 'text-success' : 'text-danger'">
                      {{ percent(q.best_score) }} <small class="text-muted">({{ plural(q.attempts, 'essai') }})</small>
                    </span>
                    <small v-if="q.in_progress" class="d-block text-muted">Tentative en cours</small>
                    <small v-if="q.extra_attempts" class="d-block text-muted">{{ plural(q.extra_attempts, 'tentative accordée', 'tentatives accordées') }}</small>
                  </template>
                  <button v-if="q.can_grant_attempt" type="button" class="btn btn-sm btn-outline-primary grant-btn"
                    :disabled="granting === `${s.user_id}-${q.test_id}`" @click="grantAttempt(s, q)">
                    <span v-if="granting === `${s.user_id}-${q.test_id}`" class="spinner-border spinner-border-sm me-1" role="status"></span>
                    Accorder une tentative
                  </button>
                </td>
                <td data-label="Dernière activité" class="text-nowrap">{{ formatDate(s.last_activity) }}</td>
                <td data-label="Certificat">
                  <RouterLink v-if="s.certificate_code" :to="`/certificates/verify/${s.certificate_code}`" class="small">
                    <i class="bi bi-patch-check-fill text-success me-1"></i>Certificat obtenu
                    <span class="d-block text-muted">{{ s.certificate_code }}</span>
                  </RouterLink>
                  <span v-else-if="isFinished(s)" class="small text-muted">Certificat pas encore demandé</span>
                  <span v-else class="text-muted small">—</span>
                </td>
              </tr>
              <!-- Détail des tentatives : scores, temps écoulé, réponses libres -->
              <tr v-if="expanded === s.user_id" class="attempts-row">
                <td :colspan="5 + quizTitles.length">
                  <div v-for="q in s.quizzes.filter(item => item.attempt_details?.length)" :key="q.test_id" class="attempts-quiz">
                    <h3 class="attempts-title">{{ q.title }}</h3>
                    <ul class="attempts-list">
                      <li v-for="a in q.attempt_details" :key="a.attempt_number">
                        <div class="attempt-head">
                          <strong>Tentative n° {{ a.attempt_number }}</strong>
                          <span class="text-muted">{{ formatDateTime(a.attempted_at) }}</span>
                          <span v-if="a.points_possible" :class="a.passed ? 'text-success' : 'text-danger'">
                            {{ percent(a.score) }} ({{ pointsLabel(a.points_earned, a.points_possible) }} points) · {{ a.passed ? 'Réussi' : 'Échoué' }}
                          </span>
                          <span v-else class="text-success">Envoyé</span>
                          <span v-if="a.timed_out" class="badge text-bg-light">Temps écoulé</span>
                        </div>
                        <div v-for="answer in a.open_answers" :key="answer.question_id" class="open-answer">
                          <div class="small text-muted">{{ answer.question_text }}</div>
                          <p class="mb-0">{{ answer.answer }}</p>
                        </div>
                      </li>
                    </ul>
                  </div>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
       </div>
      </div>
      <p v-if="!visible.length" class="text-muted mt-3">Aucun étudiant ne correspond à ces critères.</p>
    </template>
  </div>
</template>

<script setup lang="ts">
import { plural } from '../../../services/ui/plural'
import { percent } from '../../../services/ui/percent'
import { computed, onMounted, ref } from 'vue';
import { useRoute } from 'vue-router';
import { getCourseById, getCourseStudents } from '../../../services/api/course';
import { grantExtraAttempt, type StudentQuizRow, type StudentRow } from '../../../services/api/enrollment';
import type { Course } from '../../../types/api';
import { getApiErrorMessage } from '../../../services/api/errors';
import { confirmAction, notifyError, notifySuccess } from '../../../services/ui/feedback';
import { pointsLabel } from '../../../services/course/steps';

type State = 'not_started' | 'in_progress' | 'completed';
const STATE_LABELS: Record<State, string> = {
  not_started: 'Pas encore commencé',
  in_progress: 'En cours',
  completed: 'Terminé',
};

const route = useRoute();
const courseId = Number(route.params.id);

const course = ref<Course | null>(null);
const students = ref<StudentRow[]>([]);
const loading = ref(true);
const error = ref<string | null>(null);
const search = ref('');
const status = ref<'all' | State>('all');
const expanded = ref<number | null>(null);
const granting = ref<string | null>(null);

/** « Terminé » dès 100 % ; le certificat est indiqué à part. */
const isFinished = (s: StudentRow) => s.is_finished ?? (!!s.completed_at || s.progress_percentage >= 100);
const stateOf = (s: StudentRow): State =>
  isFinished(s) ? 'completed' : s.progress_percentage > 0 || s.quizzes.some(q => q.attempts) ? 'in_progress' : 'not_started';
const hasAttempts = (s: StudentRow) => s.quizzes.some(q => q.attempt_details?.length);

const visible = computed(() => {
  const q = search.value.toLowerCase();
  return students.value.filter(s =>
    (status.value === 'all' || stateOf(s) === status.value)
    && (!q || s.name.toLowerCase().includes(q) || s.email.toLowerCase().includes(q)));
});

const quizTitles = computed(() =>
  (students.value[0]?.quizzes ?? []).map(q => ({ id: q.test_id, title: q.title })));

const tiles = computed(() => {
  const n = students.value.length;
  const avg = n ? students.value.reduce((t, s) => t + s.progress_percentage, 0) / n : 0;
  return [
    { label: 'Inscrits', value: n },
    { label: 'Progression moyenne', value: percent(avg) },
    { label: 'Ont terminé', value: students.value.filter(isFinished).length },
    { label: 'Certificats', value: students.value.filter(s => s.certificate_code).length },
  ];
});

const formatDate = (iso: string) => new Date(iso).toLocaleDateString('fr-FR', { dateStyle: 'medium' });
// Heure de l'académie (Porto-Novo), comme partout ailleurs.
const formatDateTime = (iso: string) =>
  new Date(iso).toLocaleString('fr-FR', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Africa/Porto-Novo' });

const loadStudents = async () => {
  students.value = (await getCourseStudents(courseId)) as unknown as StudentRow[];
};

/** Une tentative de plus pour un étudiant qui a tout utilisé sans réussir. */
const grantAttempt = async (s: StudentRow, q: StudentQuizRow) => {
  const ok = await confirmAction({
    title: 'Accorder une tentative ?',
    text: `${s.name} pourra repasser le quiz « ${q.title} » une fois de plus. `
      + 'Ses tentatives étant épuisées, il a déjà pu voir les bonnes réponses de ce quiz.',
    confirmText: 'Accorder une tentative',
  });
  if (!ok) return;
  granting.value = `${s.user_id}-${q.test_id}`;
  try {
    const result = await grantExtraAttempt(courseId, q.test_id, s.user_id);
    notifySuccess(result.detail);
    await loadStudents();
  } catch (err) {
    notifyError(getApiErrorMessage(err, "La tentative n'a pas pu être accordée. Réessayez dans un instant."));
  } finally {
    granting.value = null;
  }
};

onMounted(async () => {
  try {
    const [loaded] = await Promise.all([getCourseById(courseId), loadStudents()]);
    course.value = loaded;
  } catch (err) {
    error.value = getApiErrorMessage(err, 'Impossible de charger les étudiants de ce cours.');
  } finally {
    loading.value = false;
  }
});
</script>

<style scoped>
.course-students-page { min-width: 0; }
.filter-input { max-width: 280px; }
.filter-select { max-width: 220px; }
.students-card { max-width: 100%; overflow: hidden; }
.col-progress { min-width: 150px; }
.col-student { min-width: 200px; }
.col-quiz { min-width: 150px; max-width: 220px; }
/* Un long titre de quiz tient sur deux lignes (titre complet au survol). */
.quiz-head {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.quiz-cell { white-space: nowrap; }
.grant-btn { display: block; margin-top: 0.35rem; white-space: nowrap; }
/* style.css donne un fond plein à tous les .btn : ici, un simple lien. */
.detail-toggle.btn,
.detail-toggle.btn:hover {
  background: transparent;
  box-shadow: none;
  transform: none;
  color: var(--bs-primary);
  text-decoration: underline;
  margin-top: 0.25rem;
}

.state-badge { font-weight: 600; margin-top: 0.25rem; }
.state-not_started { background: #f3f4f6; color: #4b5563; }
.state-in_progress { background: #eaf2ff; color: #1a3f8a; }
.state-completed { background: #e8f6ee; color: #136c3a; }

.attempts-row > td { background: #f8fafc; }
.attempts-quiz + .attempts-quiz { margin-top: 1rem; }
.attempts-title { font-size: 0.95rem; font-weight: 700; margin-bottom: 0.5rem; }
.attempts-list { margin: 0; padding-left: 0; list-style: none; }
.attempts-list > li + li { margin-top: 0.75rem; }
.attempt-head { display: flex; flex-wrap: wrap; align-items: center; gap: 0.25rem 0.75rem; font-size: 0.875rem; }
.open-answer {
  margin-top: 0.5rem;
  padding: 0.5rem 0.75rem;
  border-left: 3px solid #cbd5e1;
  background: #fff;
  white-space: pre-line;
  overflow-wrap: anywhere;
}

/* Phones and small tablets: each student becomes a small card with labels. */
@media (max-width: 767.98px) {
  .filter-input, .filter-select { max-width: none; }
  .students-table thead { display: none; }
  .students-table, .students-table tbody, .students-table tr, .students-table td { display: block; width: 100%; }
  .students-table tr { padding: 0.75rem 1rem; border-bottom: 1px solid #e7edf5; }
  .students-table tr.student-row:has(+ .attempts-row) { border-bottom: 0; }
  .students-table tr:last-child { border-bottom: 0; }
  .students-table td {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 1rem;
    border: 0;
    padding: 0.3rem 0;
    white-space: normal;
    text-align: right;
  }
  /* Le libellé (titre du quiz parfois long) va à la ligne au lieu de passer sous le score. */
  .students-table td::before {
    content: attr(data-label);
    flex: 0 1 50%;
    min-width: 0;
    overflow-wrap: anywhere;
    font-weight: 600;
    color: #6b7280;
    font-size: 0.8rem;
    text-align: left;
  }
  .students-table td > * { min-width: 0; }
  .students-table td.quiz-cell { flex-wrap: wrap; }
  .students-table td.quiz-cell > span,
  .students-table td.quiz-cell > small { flex: 1 1 40%; }
  .grant-btn { margin-left: auto; }
  .students-table td:first-child { display: block; text-align: left; }
  .students-table td:first-child::before { content: none; }
  .students-table .attempts-row td { display: block; text-align: left; padding: 0.5rem 0; }
  .students-table .attempts-row td::before { content: none; }
  .students-table td > .progress-cell { flex: 1 1 50%; }
  .students-table td .progress { width: 100%; max-width: 140px; margin-left: auto; }
}
</style>
