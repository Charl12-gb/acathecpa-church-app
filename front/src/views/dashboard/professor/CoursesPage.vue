<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import SearchableSelect from '../../../components/ui/SearchableSelect.vue'
// Chart.js components are registered but not actively used in the provided course list part.
import { Chart as ChartJS, ArcElement, Tooltip, Legend, CategoryScale, LinearScale, PointElement, LineElement, Title } from 'chart.js'
// import { Line } from 'vue-chartjs'
import {
  getInstructorCourses,
  deleteCourse as apiDeleteCourse,
  publishCourse, // Added
  updateCourse   // Added
} from '../../../services/api/course'
import type { Course, CourseStatus } from '../../../types/api' // Added CourseStatus
import { confirmAction, notifySuccess } from '../../../services/ui/feedback'
import { getApiErrorMessage } from '../../../services/api/errors'
import { fallbackImage, imageOrPlaceholder } from '../../../services/ui/media'
import { plural, pluralWord } from '../../../services/ui/plural'

// ChartJS.register(ArcElement, Tooltip, Legend, CategoryScale, LinearScale, PointElement, LineElement, Title)

// Register Chart.js components
ChartJS.register(ArcElement, Tooltip, Legend, CategoryScale, LinearScale, PointElement, LineElement, Title)

const courses = ref<Course[]>([])
const isLoading = ref(true) // list loading, shown from the first render
const statusSaving = ref(false) // a status change keeps the list on screen
const error = ref<string | null>(null)
// Action feedback (refused publication or deletion), shown above the list.
const route = useRoute()
const notice = ref<string | null>((route.query.notice as string) || null)
const apiMessage = (err: unknown, fallback: string) => getApiErrorMessage(err, fallback)
const onImageError = fallbackImage('course')

// Filters
const filters = ref({
  search: '', // part of the title
  status: 'all', // all, published, draft
  sort: 'recent' // recent, students, revenue
})

// Title search: no difference between capitals and accents (« genese » finds « Genèse »).
const fold = (text: string) => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()

const fetchCourses = async () => {
  isLoading.value = true
  error.value = null
  try {
    // Assuming getInstructorCourses returns courses structured similarly to the old sample data for now.
    // Adjustments might be needed based on the actual API response structure.
    const fetchedCourses = await getInstructorCourses()
    courses.value = fetchedCourses || [];
  } catch (err) {
    console.error('Failed to fetch courses:', err)
    error.value = getApiErrorMessage(err, 'Impossible de charger vos cours. Vérifiez votre connexion puis réessayez.')
  } finally {
    isLoading.value = false
  }
}

onMounted(() => {
  fetchCourses()
})

// Computed filtered courses
const filteredCourses = computed(() => {
  let filtered = [...courses.value]

  const search = fold(filters.value.search.trim())
  if (search) filtered = filtered.filter(course => fold(course.title || '').includes(search))

  // Status filter
  if (filters.value.status !== 'all') {
    // Ensure course.status matches the enum values if it's an enum
    filtered = filtered.filter(course => course.status === filters.value.status)
  }
  
  // Sorting - Adjust based on available fields in Course type
  switch (filters.value.sort) {
    case 'students':
      filtered.sort((a, b) => (b.students_count || 0) - (a.students_count || 0))
      break
    case 'revenue':
      filtered.sort((a, b) => (b.revenue || 0) - (a.revenue || 0))
      break
    default: // recent (using updated_at or created_at)
      filtered.sort((a, b) => new Date(b.updated_at || b.created_at).getTime() - new Date(a.updated_at || a.created_at).getTime())
  }
  
  return filtered
})

// students_count and revenue come from GET /courses/instructor/me. The chip counts
// distinct students: one student in two courses is one student (as on the dashboard).
const totalStudents = computed(() => {
  const distinct = (courses.value[0] as (Course & { instructor_students_count?: number | null }) | undefined)
    ?.instructor_students_count
  if (typeof distinct === 'number') return distinct
  return courses.value.reduce((sum, course) => sum + (course.students_count || 0), 0)
})

const totalRevenue = computed(() =>
  courses.value.reduce((sum, course) => sum + (course.revenue || 0), 0).toLocaleString('fr-FR')
)

const setCourseStatus = (courseId: number, value: string | number | boolean | null) => {
  updateCourseStatus(courseId, value as CourseStatus)
}

// Chart data for enrollments
// const getEnrollmentChartData = (course: any) => {
//   return {
//     labels: ['Jan', 'Fev', 'Mar', 'Avr', 'Mai', 'Juin'],
//     datasets: [
//       {
//         label: 'Inscriptions',
//         data: course.monthlyEnrollments || [0,0,0,0,0,0],
//         borderColor: '#3498db',
//         backgroundColor: 'rgba(52, 152, 219, 0.1)',
//         tension: 0.4,
//         fill: true
//       }
//     ]
//   }
// }

// const chartOptions = {
//   responsive: true,
//   maintainAspectRatio: false,
//   plugins: {
//     legend: {
//       display: false
//     }
//   },
//   scales: {
//     y: {
//       beginAtZero: true
//     }
//   }
// }

const updateCourseStatus = async (courseId: number, newStatus: CourseStatus) => {
  const course = courses.value.find(c => c.id === courseId);
  if (!course || course.status === newStatus) return;
  // A message from an earlier action no longer applies.
  notice.value = null;
  statusSaving.value = true;
  try {
    if (newStatus === 'published') { // Assuming CourseStatus.PUBLISHED is 'published'
      await publishCourse(courseId);
    } else if (newStatus === 'draft') { // Assuming CourseStatus.DRAFT is 'draft'
      await updateCourse(courseId, { status: newStatus });
    }
    // Update local data to reflect the change immediately
    course.status = newStatus;
    notifySuccess(newStatus === 'published'
      ? `« ${course.title} » est publié : il est visible dans le catalogue.`
      : `« ${course.title} » est repassé en brouillon : il n’est plus visible dans le catalogue.`);
  } catch (err: any) {
    console.error('Failed to update course status:', err);
    notice.value = apiMessage(err, 'Le statut du cours n\'a pas pu être modifié.');
    // Optionally, revert local change or show specific error to user
  } finally {
    statusSaving.value = false;
  }
};

const deleteCourse = async (courseId: number) => {
  const ok = await confirmAction({
    title: 'Supprimer ce cours ?',
    text: 'Ses sections, leçons et quiz seront supprimés définitivement.',
    confirmText: 'Supprimer',
    danger: true,
  })
  if (!ok) return
  notice.value = null
  try {
    await apiDeleteCourse(courseId) // Using aliased import
    courses.value = courses.value.filter(course => course.id !== courseId)
    notifySuccess('Cours supprimé.')
  } catch (err) {
    console.error('Failed to delete course:', err)
    notice.value = apiMessage(err, 'Erreur lors de la suppression du cours.')
  }
}
</script>

<template>
  <div class="professor-courses-page">
    <!-- Toolbar : Header + Filters unified -->
    <div class="toolbar">
      <div class="toolbar-top">
        <div class="toolbar-title">
          <h1>Mes Cours</h1>
          <span class="result-count">
            <strong>{{ filteredCourses.length }}</strong> cours
          </span>
        </div>
        <RouterLink to="/course-editor" class="btn-create">
          <i class="bi bi-plus-lg"></i> Créer un cours
        </RouterLink>
      </div>

      <!-- Stats Strip -->
      <div class="stats-strip">
        <div class="stat-chip">
          <i class="bi bi-book" style="color: #2453a7;"></i>
          <span><strong>{{ courses.length }}</strong> cours</span>
        </div>
        <div class="stat-chip">
          <i class="bi bi-people" style="color: #18794e;"></i>
          <span><strong>{{ totalStudents }}</strong> {{ pluralWord(totalStudents, 'étudiant') }}</span>
        </div>
        <div class="stat-chip">
          <i class="bi bi-cash-coin" style="color: #6b7280;"></i>
          <span><strong>{{ totalRevenue }}</strong> XOF</span>
        </div>
      </div>

      <div class="toolbar-bottom">
        <div class="toolbar-search" role="search">
          <label for="course-search" class="visually-hidden">Rechercher un cours par son titre</label>
          <i class="bi bi-search" aria-hidden="true"></i>
          <input
            id="course-search"
            v-model="filters.search"
            type="search"
            placeholder="Rechercher un cours par son titre"
            autocomplete="off"
          >
          <button v-if="filters.search" type="button" class="search-clear" aria-label="Effacer la recherche" @click="filters.search = ''">
            <i class="bi bi-x-lg"></i>
          </button>
        </div>
        <div class="toolbar-selects">
          <SearchableSelect
            v-model="filters.status"
            class="toolbar-select"
            :searchable="false"
            :options="[
              { value: 'all', label: 'Tous les statuts' },
              { value: 'published', label: 'Publiés' },
              { value: 'draft', label: 'Brouillons' },
            ]"
          />
          <SearchableSelect
            v-model="filters.sort"
            class="toolbar-select"
            :searchable="false"
            :options="[
              { value: 'recent', label: 'Plus récents' },
              { value: 'students', label: 'Nombre d\'étudiants' },
              { value: 'revenue', label: 'Revenus' },
            ]"
          />
        </div>
      </div>
    </div>

    <!-- Loading -->
    <div v-if="isLoading" class="loading-state">
      <div class="spinner"></div>
      <p>Chargement des cours…</p>
    </div>

    <!-- Error -->
    <div v-else-if="error" class="error-banner">
      <i class="bi bi-exclamation-triangle-fill"></i>
      <span>{{ error }}</span>
      <button @click="fetchCourses">Réessayer</button>
    </div>

    <div v-if="notice" class="notice-banner" role="status">
      <i class="bi bi-info-circle-fill"></i>
      <span>{{ notice }}</span>
      <button type="button" @click="notice = null" aria-label="Fermer"><i class="bi bi-x-lg"></i></button>
    </div>

    <!-- Course List -->
    <div v-if="!isLoading && !error && filteredCourses.length > 0" class="course-list">
      <article v-for="course in filteredCourses" :key="course.id" class="course-card">
        <!-- Thumbnail -->
        <div class="card-thumb">
          <img
            :src="imageOrPlaceholder(course.image_url, 'course')"
            :alt="course.title"
            @error="onImageError"
          >
          <span
            class="thumb-badge"
            :class="course.status === 'published' ? 'published' : 'draft'"
          >
            {{ course.status === 'published' ? 'Publié' : 'Brouillon' }}
          </span>
        </div>

        <!-- Body -->
        <div class="card-body">
          <div class="card-header-row">
            <span v-if="course.is_free" class="price-badge free">Gratuit</span>
            <span v-else-if="course.price != null && course.price > 0" class="price-badge">{{ course.price.toLocaleString('fr-FR') }} XOF</span>
            <span v-else class="price-badge">Prix à définir</span>
            <span class="card-date">
              <i class="bi bi-clock"></i> {{ new Date(course.updated_at || course.created_at).toLocaleDateString('fr-FR') }}
            </span>
          </div>

          <h3 class="card-title">{{ course.title }}</h3>
          <p class="card-desc">{{ course.short_description || (course.description ? course.description.substring(0, 130) + '…' : 'Aucune description.') }}</p>

          <div class="card-info-row">
            <span v-if="course.category" class="info-tag">
              <i class="bi bi-tag"></i> {{ course.category }}
            </span>
            <span class="info-tag"><i class="bi bi-people"></i> {{ plural(course.students_count, 'étudiant') }}</span>
            <span v-if="!course.is_free" class="info-tag"><i class="bi bi-cash-coin"></i> {{ (course.revenue || 0).toLocaleString('fr-FR') }} XOF</span>
          </div>

          <div class="card-status-row">
            <label class="status-label">Statut&nbsp;:</label>
            <SearchableSelect
              class="status-select"
              :model-value="course.status"
              :searchable="false"
              :disabled="isLoading || statusSaving"
              :options="[
                { value: 'draft', label: 'Brouillon' },
                { value: 'published', label: 'Publié' },
              ]"
              @update:modelValue="(v) => setCourseStatus(course.id, v)"
            />
          </div>
        </div>

        <!-- Side panel -->
        <div class="card-side">
          <RouterLink :to="`/course-editor/${course.id}`" class="btn-action primary">
            <i class="bi bi-pencil"></i> Modifier
          </RouterLink>
          <RouterLink :to="`/manage-courses/${course.id}/students`" class="btn-action">
            <i class="bi bi-people"></i> Étudiants
          </RouterLink>
          <button
            class="btn-action danger"
            @click="deleteCourse(course.id)"
            :disabled="isLoading || statusSaving"
          >
            <i class="bi bi-trash"></i> Supprimer
          </button>
        </div>
      </article>
    </div>

    <!-- No course matches the search or the status filter -->
    <div v-if="!isLoading && !error && courses.length > 0 && filteredCourses.length === 0" class="empty-state">
      <div class="empty-illustration">
        <i class="bi bi-search"></i>
      </div>
      <h3>Aucun cours ne correspond</h3>
      <p v-if="filters.search.trim()">Aucun de vos cours ne contient « {{ filters.search.trim() }} » dans son titre.</p>
      <p v-else>Aucun cours avec ce statut.</p>
      <button type="button" class="btn-reset" @click="filters.search = ''; filters.status = 'all'">
        <i class="bi bi-arrow-counterclockwise"></i> Afficher tous mes cours
      </button>
    </div>

    <!-- Empty State -->
    <div v-if="!isLoading && !error && courses.length === 0" class="empty-state">
      <div class="empty-illustration">
        <i class="bi bi-journal-x"></i>
      </div>
      <h3>Aucun cours trouvé</h3>
      <p>Commencez par créer votre premier cours</p>
      <RouterLink to="/course-editor" class="btn-reset">
        <i class="bi bi-plus-lg"></i> Créer un cours
      </RouterLink>
    </div>
  </div>
</template>

<style scoped lang="scss">
@use "sass:color";

// ─── Palette ────────────────────────────────────
$primary:     #2453a7;
$primary-dark:#1a3f8a;
$primary-soft:#eaf2ff;
$dark:        #1a2332;
$gray:        #6b7280;
$gray-light:  #f4f7fb;
$border:      #dfe8f6;
$radius:      14px;

.professor-courses-page {
  max-width: 1140px;
  margin: 0 auto;
}

// ─── Toolbar ─────────────────────────────────────
.toolbar {
  background: #fff;
  border: 1px solid $border;
  border-radius: $radius;
  padding: 1rem 1.2rem;
  margin-bottom: 1.5rem;
  box-shadow: 0 2px 10px rgba(16, 24, 40, 0.04);
}

.toolbar-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  margin-bottom: 0.85rem;
}

.toolbar-title {
  display: flex;
  align-items: baseline;
  gap: 0.75rem;

  h1 {
    font-size: 1.45rem;
    font-weight: 700;
    color: $dark;
    margin: 0;
  }
}

.result-count {
  font-size: 0.78rem;
  color: $gray;
  white-space: nowrap;
  strong { color: $primary; font-weight: 700; }
}

.btn-create {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.5rem 1.1rem;
  background: $primary;
  color: #fff;
  border: none;
  border-radius: 10px;
  font-size: 0.82rem;
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
  transition: background 0.2s;
  &:hover { background: $primary-dark; color: #fff; }
}

// ─── Stats Strip (compact chips) ────────────────
.stats-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-bottom: 0.85rem;
  padding-bottom: 0.85rem;
  border-bottom: 1px solid color.adjust($border, $lightness: 3%);
}

.stat-chip {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.35rem 0.8rem;
  background: $gray-light;
  border: 1px solid $border;
  border-radius: 999px;
  font-size: 0.78rem;
  color: $gray;

  i { font-size: 0.85rem; }
  strong { color: $dark; font-weight: 700; }
}

.toolbar-bottom {
  // The stats strip above already draws the separating line.
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
}

.toolbar-search {
  position: relative;
  flex: 1 1 260px;
  min-width: 0;

  > i {
    position: absolute;
    left: 0.75rem;
    top: 50%;
    transform: translateY(-50%);
    color: $gray;
    font-size: 0.85rem;
    pointer-events: none;
  }

  input {
    width: 100%;
    border: 1.5px solid $border;
    border-radius: 10px;
    padding: 0.5rem 2.2rem 0.5rem 2.1rem;
    font-size: 0.85rem;
    color: $dark;
    background: $gray-light;
    outline: none;
    transition: border-color 0.2s;
    &:focus { border-color: $primary; background: #fff; }
    &::-webkit-search-cancel-button { display: none; }
  }
}

.search-clear {
  position: absolute;
  right: 0.4rem;
  top: 50%;
  transform: translateY(-50%);
  border: 0;
  background: none;
  color: $gray;
  padding: 0.2rem 0.4rem;
  cursor: pointer;
  &:hover { color: $dark; }
}

.toolbar-selects {
  display: flex;
  gap: 0.5rem;
}
.toolbar-select {
  min-width: 170px;
}
.status-select {
  min-width: 150px;
}

.select-wrap {
  position: relative;
  display: flex;
  align-items: center;

  > i {
    position: absolute;
    left: 0.65rem;
    color: $primary;
    font-size: 0.78rem;
    pointer-events: none;
  }

  select {
    border: 1.5px solid $border;
    border-radius: 10px;
    padding: 0.55rem 1.8rem 0.55rem 2rem;
    font-size: 0.82rem;
    color: $dark;
    background: $gray-light;
    appearance: auto;
    outline: none;
    cursor: pointer;
    transition: border-color 0.2s;
    &:focus { border-color: $primary; }
  }
}

// ─── Loading ────────────────────────────────────
.loading-state {
  text-align: center;
  padding: 4rem 1rem;

  .spinner {
    width: 40px;
    height: 40px;
    border: 3px solid $border;
    border-top-color: $primary;
    border-radius: 50%;
    animation: spin 0.75s linear infinite;
    margin: 0 auto 1rem;
  }

  p { color: $gray; font-size: 0.9rem; }
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

// ─── Error banner ───────────────────────────────
.error-banner {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  padding: 0.9rem 1.2rem;
  background: #fef2f2;
  border: 1px solid #fecaca;
  border-radius: 12px;
  color: #dc2626;
  font-size: 0.88rem;

  button {
    margin-left: auto;
    background: none;
    border: 1px solid #dc2626;
    color: #dc2626;
    border-radius: 8px;
    padding: 0.3rem 0.8rem;
    font-size: 0.8rem;
    cursor: pointer;
    &:hover { background: #dc2626; color: #fff; }
  }
}

// ─── Course List ────────────────────────────────
.course-list {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

// ─── Course Card (horizontal) ───────────────────
.course-card {
  display: flex;
  background: #fff;
  border: 1px solid $border;
  border-radius: $radius;
  // Visible: the « Statut » menu opens over the card's edge instead of being cut.
  overflow: visible;
  position: relative;
  &:focus-within { z-index: 2; }
  transition: box-shadow 0.25s ease, border-color 0.25s ease;

  &:hover {
    border-color: color.adjust($primary, $lightness: 28%);
    box-shadow: 0 8px 30px rgba($primary, 0.1);
  }
}

// ── Thumbnail ───────────────────────────────────
.card-thumb {
  position: relative;
  flex-shrink: 0;
  width: 260px;
  height: 200px;
  overflow: hidden;
  border-radius: $radius 0 0 $radius;
  background: $gray-light;

  img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    transition: transform 0.4s ease;
  }

  .course-card:hover & img {
    transform: scale(1.06);
  }
}

.thumb-badge {
  position: absolute;
  top: 0.6rem;
  left: 0.6rem;
  border-radius: 8px;
  padding: 0.2rem 0.6rem;
  font-size: 0.72rem;
  font-weight: 700;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.1);

  &.published { background: #10b981; color: #fff; }
  &.draft     { background: rgba(#fff, 0.95); color: $gray; }
}

// ── Body (center) ───────────────────────────────
.card-body {
  flex: 1;
  padding: 1rem 1.2rem;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.card-header-row {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  margin-bottom: 0.4rem;
}

.price-badge {
  background: $primary-soft;
  color: $primary;
  border-radius: 6px;
  padding: 0.15rem 0.55rem;
  font-size: 0.68rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.04em;

  &.free { background: #dcfce7; color: #15803d; }
}

.card-date {
  font-size: 0.72rem;
  color: $gray;
  i { margin-right: 0.2rem; }
}

.card-title {
  font-size: 1.05rem;
  font-weight: 700;
  color: $dark;
  line-height: 1.35;
  margin: 0 0 0.3rem;
  display: -webkit-box;
  -webkit-line-clamp: 1;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.card-desc {
  font-size: 0.82rem;
  color: $gray;
  line-height: 1.55;
  margin-bottom: 0.5rem;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.card-info-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-bottom: 0.5rem;
}

.info-tag {
  background: $gray-light;
  color: $gray;
  border: 1px solid $border;
  border-radius: 999px;
  padding: 0.12rem 0.55rem;
  font-size: 0.7rem;
  font-weight: 500;
  i { color: $primary; margin-right: 0.2rem; }
}

.card-status-row {
  margin-top: auto;
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.status-label {
  font-size: 0.78rem;
  font-weight: 600;
  color: $dark;
  margin: 0;
  white-space: nowrap; // « Statut : » ne passe jamais sur deux lignes
  flex-shrink: 0;
}

.status-select {
  border: 1.5px solid $border;
  border-radius: 8px;
  padding: 0.3rem 0.6rem;
  font-size: 0.78rem;
  color: $dark;
  background: $gray-light;
  outline: none;
  cursor: pointer;
  transition: border-color 0.2s;
  &:focus { border-color: $primary; }
  &:disabled { opacity: 0.5; cursor: not-allowed; }
}

// ── Side panel (right) ──────────────────────────
.card-side {
  flex-shrink: 0;
  width: 150px;
  padding: 1rem 0.9rem;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 0.55rem;
  border-left: 1px solid $border;
  background: $gray-light;
  border-radius: 0 $radius $radius 0;
}

.notice-banner {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 16px;
  padding: 12px 16px;
  border-radius: 10px;
  background: #fff7e6;
  border: 1px solid #f5d48a;
  color: #7a4b00;
  span { flex: 1; }
  button { background: none; border: 0; color: inherit; cursor: pointer; }
}

.btn-action {
  width: 100%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.35rem;
  padding: 0.5rem 0.6rem;
  border: none;
  border-radius: 10px;
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
  text-decoration: none;
  transition: background 0.2s, transform 0.15s;

  &.primary {
    background: $primary;
    color: #fff;
    &:hover { background: $primary-dark; transform: translateY(-1px); color: #fff; }
  }

  &.danger {
    background: #fff;
    color: #dc2626;
    border: 1.5px solid #fecaca;
    &:hover { background: #fef2f2; border-color: #dc2626; }
    &:disabled { opacity: 0.5; cursor: not-allowed; }
  }
}

// ─── Empty state ────────────────────────────────
.empty-state {
  text-align: center;
  padding: 4.5rem 2rem;
}

.empty-illustration {
  width: 90px;
  height: 90px;
  border-radius: 50%;
  background: $primary-soft;
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0 auto 1.5rem;
  i { font-size: 2.2rem; color: $primary; }
}

.empty-state h3 {
  font-size: 1.15rem;
  font-weight: 700;
  color: $dark;
  margin-bottom: 0.4rem;
}

.empty-state p {
  color: $gray;
  font-size: 0.88rem;
  max-width: 340px;
  margin: 0 auto 1.3rem;
}

.btn-reset {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  background: $primary;
  color: #fff;
  border: none;
  border-radius: 10px;
  padding: 0.55rem 1.3rem;
  font-size: 0.85rem;
  font-weight: 600;
  cursor: pointer;
  text-decoration: none;
  transition: background 0.2s;
  &:hover { background: $primary-dark; color: #fff; }
}

// ─── Responsive ─────────────────────────────────
@media (max-width: 767.98px) {
  .toolbar-top {
    flex-direction: column;
    align-items: flex-start;
  }

  .stats-strip {
    gap: 0.4rem;
  }

  .stat-chip {
    font-size: 0.72rem;
    padding: 0.3rem 0.6rem;
  }

  .toolbar-search {
    flex-basis: 100%;
  }

  .toolbar-selects {
    flex-direction: column;
    width: 100%;
    .select-wrap {
      width: 100%;
      select { width: 100%; }
    }
  }

  .course-card {
    flex-direction: column;
  }

  .card-thumb {
    width: 100%;
    height: 210px;
    border-radius: $radius $radius 0 0;
  }

  .card-side {
    width: 100%;
    border-radius: 0 0 $radius $radius;
    border-left: none;
    border-top: 1px solid $border;
    flex-direction: row;
    padding: 0.75rem 1rem;
    justify-content: center;
  }

  .btn-action { width: auto; flex: 1; min-width: 100px; }
}
</style>