<script setup lang="ts">
import { percent } from '../../../services/ui/percent';
import { onMounted, computed } from 'vue'
import { RouterLink } from 'vue-router'
import { storeToRefs } from 'pinia'
import { useStudentDashboardStore } from '../../../stores/studentDashboardStore'
import { Chart as ChartJS, ArcElement, Tooltip, Legend, CategoryScale, LinearScale, PointElement, LineElement, Title } from 'chart.js'
import { Doughnut, Line } from 'vue-chartjs'
import { imageOrPlaceholder, fallbackImage } from '../../../services/ui/media'
import { plural } from '../../../services/ui/plural'

// Register Chart.js components
ChartJS.register(ArcElement, Tooltip, Legend, CategoryScale, LinearScale, PointElement, LineElement, Title)

// Store setup
const studentDashboardStore = useStudentDashboardStore();
const {
  stats,
  enrolledCourses,
  overallProgress,
  weeklyActivity,
  recommendedCourses,
  recentCertificates,
  isLoading,
  error
} = storeToRefs(studentDashboardStore);

// Fetch data on component mount
onMounted(() => {
  studentDashboardStore.loadAllStudentDashboardData();
});

// Chart Options
const progressChartOptions = {
  responsive: true,
  maintainAspectRatio: false,
  cutout: '80%',
  plugins: {
    legend: {
      display: false,
    },
  },
};

const activityChartOptions = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: { display: false },
  },
  scales: {
    y: {
      beginAtZero: true,
      ticks: { precision: 0 },
      suggestedMax: Math.max(3, ...(weeklyActivity.value?.map(a => a.activities) || [0])) + 1,
    },
  },
}));

/** « 1 h 20 », « 45 min » */
const formatMinutes = (minutes: number | null | undefined): string => {
  const total = Math.round(minutes || 0);
  if (total < 60) return `${total} min`;
  const hours = Math.floor(total / 60);
  const rest = total % 60;
  return rest ? `${hours} h ${String(rest).padStart(2, '0')}` : `${hours} h`;
};

// Cours en cours (avec « Continuer ») et cours terminés (avec « Revoir ») séparés.
const isFinished = (course: { progress: number; completed?: boolean }) => !!course.completed || course.progress >= 100
const inProgressCourses = computed(() => enrolledCourses.value.filter(course => !isFinished(course)))
const finishedCourses = computed(() => enrolledCourses.value.filter(isFinished))

const formatDate = (value: string | null | undefined): string =>
  value ? new Date(value).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' }) : '—';

// Computed properties for Chart Data
const computedOverallProgressChartData = computed(() => {
  if (!overallProgress.value) {
    return { labels: [], datasets: [{ data: [] }] };
  }
  return {
    labels: ['Complété', 'En cours'],
    datasets: [
      {
        backgroundColor: ['#2ecc71', '#ecf0f1'],
        data: [
          overallProgress.value.completed_percentage,
          overallProgress.value.in_progress_percentage,
        ],
      },
    ],
  };
});

const computedWeeklyActivityChartData = computed(() => {
  if (!weeklyActivity.value || weeklyActivity.value.length === 0) {
    return { labels: [], datasets: [{ data: [] }] };
  }
  // Les 7 derniers jours, du plus ancien à aujourd'hui (ordre envoyé par l'API).
  const days = weeklyActivity.value;

  return {
    labels: days.map(item => item.day_of_week),
    datasets: [
      {
        label: 'Activités',
        backgroundColor: 'rgba(52, 152, 219, 0.2)',
        borderColor: '#3498db',
        borderWidth: 2,
        data: days.map(item => item.activities),
        tension: 0.4,
        fill: true,
      },
    ],
  };
});

const getRecommendedInstructor = (course: any): string => {
  return course?.instructor_name || 'Formateur';
};

/** « 4 leçons · 2 h 30 » d'après les leçons réelles du cours. */
const getRecommendedLength = (course: any): string => {
  const count = Number(course?.lessons_count || 0);
  const parts = [plural(count, 'leçon')];
  if (course?.duration_minutes) parts.push(formatMinutes(course.duration_minutes));
  return parts.join(' · ');
};

</script>

<script lang="ts">
export default {
  name: 'StudentDashboard'
}
</script>

<template>
  <div>
    <!-- Loading and Error States -->
    <div v-if="isLoading" class="alert alert-info">Chargement de votre tableau de bord...</div>
    <div v-if="error" class="alert alert-danger d-flex flex-wrap align-items-center gap-2" role="alert">
      <span class="me-auto">{{ error }}</span>
      <button type="button" class="btn btn-sm btn-outline-danger" @click="studentDashboardStore.loadAllStudentDashboardData()">
        Réessayer
      </button>
    </div>

    <!-- Stats Cards -->
    <div v-if="!isLoading && stats" class="row g-3 mb-4">
      <div class="col-6 col-xl-3">
        <div class="stat-card card h-100 border-0 shadow-sm">
          <div class="card-body">
            <div class="stat-icon bg-primary bg-opacity-10"><i class="bi bi-book text-primary"></i></div>
            <div class="stat-text">
              <div class="stat-label">Cours suivis</div>
              <div class="stat-value">{{ stats.enrolled_courses_count ?? 0 }}</div>
            </div>
          </div>
        </div>
      </div>
      <div class="col-6 col-xl-3">
        <div class="stat-card card h-100 border-0 shadow-sm">
          <div class="card-body">
            <div class="stat-icon bg-success bg-opacity-10"><i class="bi bi-award text-success"></i></div>
            <div class="stat-text">
              <div class="stat-label">Certificats</div>
              <div class="stat-value">{{ stats.certificates_count ?? 0 }}</div>
            </div>
          </div>
        </div>
      </div>
      <div class="col-6 col-xl-3">
        <div class="stat-card card h-100 border-0 shadow-sm">
          <div class="card-body">
            <div class="stat-icon bg-warning bg-opacity-10"><i class="bi bi-journal-check text-warning"></i></div>
            <div class="stat-text">
              <div class="stat-label">Leçons terminées</div>
              <div class="stat-value">
                {{ stats.completed_lessons_count ?? 0 }}<small class="text-muted"> / {{ stats.total_lessons_count ?? 0 }}</small>
              </div>
              <div v-if="stats.study_minutes" class="stat-hint">{{ formatMinutes(stats.study_minutes) }} de contenu</div>
            </div>
          </div>
        </div>
      </div>
      <div class="col-6 col-xl-3">
        <div class="stat-card card h-100 border-0 shadow-sm">
          <div class="card-body">
            <div class="stat-icon bg-info bg-opacity-10"><i class="bi bi-graph-up-arrow text-info"></i></div>
            <div class="stat-text">
              <div class="stat-label">Progression moyenne</div>
              <div class="stat-value">{{ percent(stats.average_progress) }}</div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Main Dashboard Content -->
    <div v-if="!isLoading && !error" class="row g-4">
      <!-- Left Column - Course List -->
      <div class="col-lg-8">
        <div class="card border-0 shadow-sm mb-4">
          <div class="card-header bg-white py-3">
            <div class="d-flex justify-content-between align-items-center">
              <h5 class="mb-0">Mes cours en cours</h5>
              <RouterLink to="/my-courses" class="btn btn-sm btn-outline-primary">
                Voir tous mes cours
              </RouterLink>
            </div>
          </div>
          <div class="card-body">
            <div v-if="enrolledCourses.length === 0" class="text-center py-4">
              <i class="bi bi-book fs-1 text-muted"></i>
              <p class="mt-3">Vous n'êtes inscrit à aucun cours</p>
              <RouterLink to="/browse-courses" class="btn btn-primary">
                Explorer les cours
              </RouterLink>
            </div>

            <template v-else>
              <p v-if="inProgressCourses.length === 0" class="text-muted mb-0">
                Vous avez terminé tous vos cours. Bravo ! Trouvez votre prochaine formation dans le catalogue.
              </p>
              <div v-else class="list-group list-group-flush">
                <div v-for="course in inProgressCourses" :key="course.id" class="list-group-item px-0 py-3">
                  <div class="d-flex">
                    <img :src="imageOrPlaceholder(course.image_url, 'course')" :alt="course.title" class="rounded me-3 flex-shrink-0 course-thumb" @error="fallbackImage('course')($event)">
                    <div class="flex-grow-1 min-w-0">
                      <h6 class="mb-1 text-break">{{ course.title }}</h6>
                      <div class="d-flex align-items-center mb-2">
                        <div class="progress flex-grow-1" style="height: 8px;">
                          <div
                            class="progress-bar"
                            role="progressbar"
                            :style="{ width: course.progress + '%' }"
                            :aria-valuenow="course.progress"
                            aria-valuemin="0"
                            aria-valuemax="100"
                          ></div>
                        </div>
                        <span class="ms-2 small text-muted">{{ percent(course.progress) }}</span>
                      </div>
                      <div class="d-flex flex-wrap justify-content-between align-items-center gap-2">
                        <small class="text-muted">Dernière activité : {{ formatDate(course.last_activity_timestamp) }}</small>
                        <router-link class="btn btn-sm btn-primary" :to="`/course/${course.id}`">
                          Continuer
                        </router-link>
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              <!-- Cours terminés : à revoir quand on veut -->
              <div v-if="finishedCourses.length" class="finished-block">
                <h6 class="finished-title">Cours terminés</h6>
                <div v-for="course in finishedCourses" :key="course.id" class="finished-row">
                  <i class="bi bi-patch-check-fill text-success" aria-hidden="true"></i>
                  <span class="finished-name text-break">{{ course.title }}</span>
                  <router-link class="btn btn-sm btn-outline-primary" :to="`/course/${course.id}`">
                    Revoir
                  </router-link>
                </div>
              </div>
            </template>
          </div>
        </div>

        <!-- Recommended Courses -->
        <div class="card border-0 shadow-sm">
          <div class="card-header bg-white py-3">
            <div class="d-flex justify-content-between align-items-center">
              <h5 class="mb-0">Cours recommandés</h5>
              <RouterLink to="/browse-courses" class="btn btn-sm btn-outline-primary">
                Voir plus
              </RouterLink>
            </div>
          </div>
          <div class="card-body">
            <div v-if="recommendedCourses.length === 0" class="text-center py-4">
                <p>Aucune recommandation pour le moment.</p>
            </div>
            <div v-else class="row g-3">
              <div v-for="course in recommendedCourses" :key="course.id" class="col-md-6">
                <div class="card h-100 shadow-sm recommended-card border-0">
                  <img :src="imageOrPlaceholder(course.image_url, 'course')" class="card-img-top recommended-image" :alt="course.title" @error="fallbackImage('course')($event)">
                  <div class="card-body">
                    <span v-if="course.category" class="badge bg-primary-subtle text-primary-emphasis border border-primary-subtle recommended-badge" :title="course.category">
                      {{ course.category }}
                    </span>
                    <h6 class="card-title mb-2 text-break">{{ course.title }}</h6>
                    <p class="card-text small text-muted mb-3">
                      <i class="bi bi-person-circle me-1"></i> {{ getRecommendedInstructor(course) }}<br>
                      <i class="bi bi-journal-text me-1"></i> {{ getRecommendedLength(course) }}
                    </p>
                    <RouterLink :to="`/course/${course.id}`" class="btn btn-sm btn-outline-primary w-100">
                      Voir le cours
                    </RouterLink>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Right Column - Stats and Activities -->
      <div class="col-lg-4">
        <!-- Progress Chart -->
        <div class="card border-0 shadow-sm mb-4">
          <div class="card-header bg-white py-3">
            <h5 class="mb-0">Progression globale</h5>
          </div>
          <div class="card-body">
            <div v-if="overallProgress" class="position-relative" style="height: 200px;">
              <Doughnut 
                :data="computedOverallProgressChartData"
                :options="progressChartOptions"
              />
              <div class="position-absolute top-50 start-50 translate-middle text-center">
                <h3 class="mb-0">{{ percent(overallProgress.completed_percentage) }}</h3>
                <span class="text-muted small">Complété</span>
              </div>
            </div>
            <div v-else class="text-center text-muted p-3">
                Données de progression non disponibles.
            </div>
          </div>
        </div>

        <!-- Activity Chart -->
        <div class="card border-0 shadow-sm mb-4">
          <div class="card-header bg-white py-3">
            <h5 class="mb-0">Activité des 7 derniers jours</h5>
            <small class="text-muted">Inscriptions, quiz passés et cours terminés</small>
          </div>
          <div class="card-body">
            <div v-if="weeklyActivity.some(day => day.activities > 0)" style="height: 200px;">
              <Line 
                :data="computedWeeklyActivityChartData"
                :options="activityChartOptions"
              />
            </div>
            <div v-else class="text-center text-muted p-3">
                Aucune activité enregistrée cette semaine.
            </div>
          </div>
        </div>

        <!-- Recent Certificates -->
        <div class="card border-0 shadow-sm">
          <div class="card-header bg-white py-3">
            <div class="d-flex justify-content-between align-items-center">
              <h5 class="mb-0">Certificats récents</h5>
              <RouterLink to="/certificates" class="btn btn-sm btn-outline-primary" v-if="recentCertificates.length">
                Tous mes certificats
              </RouterLink>
            </div>
          </div>
          <div class="card-body">
            <div v-if="recentCertificates.length === 0" class="text-center py-4">
                <p>Aucun certificat obtenu récemment.</p>
            </div>
            <div v-else>
              <div v-for="certificate in recentCertificates" :key="certificate.id" class="d-flex align-items-center p-3 mb-2 border rounded bg-light">
                <div class="flex-shrink-0 me-3">
                  <i class="bi bi-award-fill text-warning fs-1"></i>
                </div>
                <div>
                  <h6 class="mb-1">{{ certificate.course_name }}</h6>
                  <p class="mb-0 small text-muted">Obtenu le {{ formatDate(certificate.date_obtained) }}</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.stat-card .card-body {
  display: flex;
  align-items: center;
  gap: 0.85rem;
  padding: 1rem;
}
.stat-icon {
  flex-shrink: 0;
  width: 46px;
  height: 46px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 1.25rem;
}
.stat-text { min-width: 0; }
.stat-label {
  color: #6b7280;
  font-size: 0.85rem;
  line-height: 1.25;
  /* Coupure entre les mots seulement (jamais « Co urs sui vis »). */
  overflow-wrap: normal;
  word-break: normal;
  hyphens: none;
}
/* Téléphone : l'icône au-dessus du texte, pour laisser toute la largeur aux libellés. */
@media (max-width: 575.98px) {
  .stat-card .card-body {
    flex-direction: column;
    align-items: flex-start;
    gap: 0.5rem;
    padding: 0.85rem;
  }
  .stat-icon { width: 38px; height: 38px; font-size: 1.05rem; }
  .stat-value { font-size: 1.3rem; }
}
.stat-value {
  font-size: 1.5rem;
  font-weight: 700;
  line-height: 1.2;
}
.stat-value small { font-size: 0.9rem; font-weight: 500; }
.stat-hint { font-size: 0.75rem; color: #6b7280; }
.min-w-0 { min-width: 0; }

.progress {
  background-color: #e9ecef;
}

.progress-bar {
  background-color: #2ecc71;
}

.recommended-card {
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}

.recommended-card:hover {
  transform: translateY(-3px);
  box-shadow: 0 0.75rem 1.5rem rgba(0, 0, 0, 0.08) !important;
}

.recommended-image {
  height: 150px;
  object-fit: cover;
}

/* Catégorie longue : coupée proprement au-dessus du titre, sans l'écraser. */
.recommended-badge {
  display: inline-block;
  max-width: 100%;
  margin-bottom: 0.5rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  vertical-align: top;
}

.course-thumb {
  width: 100px;
  height: 60px;
  object-fit: cover;
}

.finished-block {
  margin-top: 1rem;
  padding-top: 1rem;
  border-top: 1px solid #e9ecef;
}
.finished-title {
  font-size: 0.9rem;
  color: #6b7280;
  margin-bottom: 0.5rem;
}
.finished-row {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  padding: 0.4rem 0;
}
.finished-name {
  flex: 1;
  min-width: 0;
  font-size: 0.9rem;
}
</style>