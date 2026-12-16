<script setup lang="ts">
import { onMounted, computed } from 'vue'
import { RouterLink } from 'vue-router'
import { storeToRefs } from 'pinia'
import { useProfessorDashboardStore } from '../../../stores/professorDashboardStore'
import { Chart as ChartJS, ArcElement, Tooltip, Legend, CategoryScale, LinearScale, PointElement, LineElement, BarElement, Title } from 'chart.js'
import { Doughnut, Bar } from 'vue-chartjs'
import { fallbackImage, imageOrPlaceholder } from '../../../services/ui/media'
import { plural } from '../../../services/ui/plural'
import { percent } from '../../../services/ui/percent'
import { resolveMediaUrl } from '../../../services/api/upload'

ChartJS.register(ArcElement, Tooltip, Legend, CategoryScale, LinearScale, PointElement, LineElement, BarElement, Title)

// Store setup
const professorDashboardStore = useProfessorDashboardStore();
const {
  stats,
  publishedCourses,
  studentEngagement,
  studentDistribution,
  recentActivities,
  isLoading,
  error
} = storeToRefs(professorDashboardStore);

// Fetch data on component mount
onMounted(() => {
  professorDashboardStore.loadAllProfessorDashboardData();
});

// Chart options (can remain mostly static or be made dynamic if needed)
const studentDistributionOptions = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: {
      display: true,
      position: 'bottom' as const,
    },
  },
};

// One series only: no legend (it was cut on narrow screens), the card title
// says what is shown and the axis carries the « % ».
const engagementChartOptions = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: { display: false },
    tooltip: {
      callbacks: {
        label: (ctx: { parsed: { y: number } }) => ` Progression moyenne : ${percent(ctx.parsed.y)}`,
      },
    },
  },
  scales: {
    y: {
      beginAtZero: true,
      max: 100,
      ticks: { callback: (value: string | number) => `${value} %` },
    },
    x: {
      ticks: {
        // Long course titles are shortened under the bars (full title in the tooltip).
        callback(this: { getLabelForValue: (v: number) => string }, value: string | number) {
          const label = this.getLabelForValue(Number(value));
          return label.length > 16 ? `${label.slice(0, 15)}…` : label;
        },
      },
    },
  },
};

// Computed property for Student Distribution Chart
const computedStudentDistributionChartData = computed(() => {
  if (!studentDistribution.value) {
    return { labels: [], datasets: [{ data: [] }] };
  }
  return {
    labels: ['Actifs', 'Inactifs', 'Terminés'],
    datasets: [
      {
        backgroundColor: ['#2ecc71', '#f39c12', '#3498db'],
        data: [
          studentDistribution.value.active_students_count,
          studentDistribution.value.inactive_students_count,
          studentDistribution.value.completed_students_count,
        ],
      },
    ],
  };
});

// Computed property for Engagement Chart (Bar chart)
const computedEngagementChartData = computed(() => {
  if (!studentEngagement.value || studentEngagement.value.length === 0) {
    return { labels: [], datasets: [{ data: [] }] };
  }
  return {
    labels: studentEngagement.value.map(item => item.course_name),
    datasets: [
      {
        label: 'Progression moyenne des étudiants',
        backgroundColor: ['#3498db', '#2ecc71', '#9b59b6', '#f1c40f', '#e74c3c'], // Add more colors if more courses
        data: studentEngagement.value.map(item => item.average_progress),
      },
    ],
  };
});

const activityStyle = (type: string) => ({
  enrollment: { label: 'Inscription', icon: 'bi-person-plus text-primary', bg: 'bg-primary', badge: 'bg-primary-subtle' },
  quiz: { label: 'Quiz', icon: 'bi-ui-checks text-warning', bg: 'bg-warning', badge: 'bg-warning-subtle' },
  certificate: { label: 'Certificat', icon: 'bi-patch-check text-success', bg: 'bg-success', badge: 'bg-success-subtle' },
}[type] ?? { label: type, icon: 'bi-dot text-secondary', bg: 'bg-secondary', badge: 'bg-light' });

const getCourseImage = (course: unknown) => {
  const imageUrl = course && typeof course === 'object' && 'image_url' in course
    ? (course as { image_url?: string | null }).image_url
    : null
  return imageOrPlaceholder(resolveMediaUrl(imageUrl), 'course')
}
const onImageError = fallbackImage('course')

</script>

<script lang="ts">
export default {
  name: 'ProfessorDashboard'
}
</script>

<template>
  <div>
    <!-- Loading and Error States -->
    <div v-if="isLoading" class="alert alert-info">Chargement des données du tableau de bord...</div>
    <div v-if="error" class="alert alert-danger">
      {{ error }}
    </div>

    <!-- Stats Cards -->
    <div v-if="!isLoading && stats" class="row g-3 mb-4">
      <div class="col-6 col-lg-4 col-xxl">
        <div class="card h-100 border-0 shadow-sm stat-card">
          <div class="card-body">
            <div class="stat-row">
              <div class="rounded-circle stat-icon bg-primary bg-opacity-10 p-3">
                <i class="bi bi-book text-primary fs-4"></i>
              </div>
              <div>
                <h6 class="mb-0 text-muted stat-label">Cours publiés</h6>
                <h3 class="mb-0">{{ stats.published_courses_count ?? '—' }}</h3>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="col-6 col-lg-4 col-xxl">
        <div class="card h-100 border-0 shadow-sm stat-card">
          <div class="card-body">
            <div class="stat-row">
              <div class="rounded-circle stat-icon bg-success bg-opacity-10 p-3">
                <i class="bi bi-people text-success fs-4"></i>
              </div>
              <div>
                <h6 class="mb-0 text-muted stat-label">Étudiants</h6>
                <h3 class="mb-0">{{ stats.total_students_count ?? '—' }}</h3>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="col-6 col-lg-4 col-xxl">
        <div class="card h-100 border-0 shadow-sm stat-card">
          <div class="card-body">
            <div class="stat-row">
              <div class="rounded-circle stat-icon bg-warning bg-opacity-10 p-3">
                <i class="bi bi-patch-check text-warning fs-4"></i>
              </div>
              <div>
                <h6 class="mb-0 text-muted stat-label">Certificats délivrés</h6>
                <h3 class="mb-0">{{ stats.certificates_count ?? '—' }}</h3>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="col-6 col-lg-4 col-xxl">
        <div class="card h-100 border-0 shadow-sm stat-card">
          <div class="card-body">
            <div class="stat-row">
              <div class="rounded-circle stat-icon bg-info bg-opacity-10 p-3">
                <i class="bi bi-ui-checks text-info fs-4"></i>
              </div>
              <div>
                <h6 class="mb-0 text-muted stat-label">Questions de quiz</h6>
                <h3 class="mb-0">{{ stats.total_questions_count ?? '—' }}</h3>
              </div>
            </div>
          </div>
        </div>
      </div>
          <div class="col-6 col-lg-4 col-xxl">
        <div class="card h-100 border-0 shadow-sm stat-card">
          <div class="card-body">
            <div class="stat-row">
              <div class="rounded-circle stat-icon bg-danger bg-opacity-10 p-3">
                <i class="bi bi-cash-coin text-danger fs-4"></i>
              </div>
              <div>
                <h6 class="mb-0 text-muted stat-label">Revenus encaissés</h6>
                <h3 class="mb-0">{{ (stats.revenue ?? 0).toLocaleString('fr-FR') }} <small class="fs-6 text-muted">XOF</small></h3>
              </div>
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
            <div class="d-flex flex-wrap justify-content-between align-items-center gap-2">
              <h5 class="mb-0">Mes cours publiés</h5>
              <div class="d-flex flex-wrap gap-2">
                <RouterLink to="/manage-courses" class="btn btn-sm btn-outline-primary">
                  Gérer mes cours
                </RouterLink>
                <RouterLink to="/course-editor" class="btn btn-sm btn-primary">
                  <i class="bi bi-plus"></i> Ajouter un cours
                </RouterLink>
              </div>
            </div>
          </div>
          <div class="card-body">
            <div v-if="publishedCourses.length === 0" class="text-center py-4">
              <i class="bi bi-book fs-1 text-muted"></i>
              <p class="mt-3">Vous n'avez pas encore publié de cours</p>
              <RouterLink to="/course-editor" class="btn btn-primary">
                Créer un cours
              </RouterLink>
            </div>
            
            <div v-else class="list-group list-group-flush">
              <div v-for="course in publishedCourses" :key="course.id" class="list-group-item px-0 py-3">
                <div class="d-flex">
                  <img :src="getCourseImage(course)" :alt="course.title" class="rounded me-3 course-thumb" @error="onImageError">
                  <div class="flex-grow-1 course-info">
                    <div class="d-flex justify-content-between align-items-start gap-2">
                      <h6 class="mb-1 text-break">{{ course.title }}</h6>
                      <span class="badge bg-success d-flex align-items-center flex-shrink-0" title="Progression moyenne des étudiants">
                        <i class="bi bi-graph-up me-1"></i>
                        {{ percent(course.average_progress) }}
                      </span>
                    </div>
                    <div class="d-flex flex-wrap mb-2">
                      <span class="me-3 small text-muted">
                        <i class="bi bi-people me-1"></i> {{ plural(course.students_count, 'étudiant') }}
                      </span>
                      <span class="small text-muted">
                        <i class="bi bi-calendar me-1"></i> Mis à jour le {{ new Date(course.last_updated).toLocaleDateString('fr-FR') }}
                      </span>
                    </div>
                    <div class="d-flex flex-wrap gap-2">
                      <RouterLink :to="`/course-editor/${course.id}`" class="btn btn-sm btn-outline-primary">
                        Modifier
                      </RouterLink>
                      <RouterLink :to="`/manage-courses/${course.id}/students`" class="btn btn-sm btn-outline-secondary">
                        Étudiants et progression
                      </RouterLink>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Recent Activities -->
        <div class="card border-0 shadow-sm">
          <div class="card-header bg-white py-3">
            <h5 class="mb-0">Activités récentes</h5>
          </div>
          <div class="card-body">
             <div v-if="recentActivities.length === 0" class="text-center py-4">
              <p class="mt-3">Aucune activité récente à afficher.</p>
            </div>
            <div v-else class="list-group list-group-flush">
              <div v-for="activity in recentActivities" :key="activity.id" class="list-group-item px-0 py-3">
                <div class="d-flex">
                  <div class="flex-shrink-0 me-3">
                    <div class="rounded-circle bg-opacity-10 p-3" :class="activityStyle(activity.activity_type).bg">
                      <i class="bi" :class="activityStyle(activity.activity_type).icon"></i>
                    </div>
                  </div>
                  <div>
                    <h6 class="mb-1">{{ activity.student_name }}</h6>
                    <p class="mb-1">
                      <span class="badge text-dark me-2" :class="activityStyle(activity.activity_type).badge">{{ activityStyle(activity.activity_type).label }}</span>
                      {{ activity.content }}
                    </p>
                    <div class="d-flex align-items-center text-muted small">
                      <span class="me-3">{{ activity.course_name }}</span>
                      <span>{{ new Date(activity.timestamp).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' }) }}</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Right Column - Stats and Charts -->
      <div class="col-lg-4">
        <!-- Student Distribution Chart -->
        <div class="card border-0 shadow-sm mb-4">
          <div class="card-header bg-white py-3">
            <h5 class="mb-0">Répartition des étudiants</h5>
          </div>
          <div class="card-body">
            <div v-if="studentDistribution" style="height: 200px;">
              <Doughnut 
                :data="computedStudentDistributionChartData"
                :options="studentDistributionOptions"
              />
            </div>
            <div v-else class="text-center text-muted p-3">
              Données de répartition non disponibles.
            </div>
          </div>
        </div>

        <!-- Engagement Chart -->
        <div class="card border-0 shadow-sm mb-4">
          <div class="card-header bg-white py-3">
            <h5 class="mb-0">Engagement par cours</h5>
            <p class="small text-muted mb-0 mt-1">Progression moyenne des étudiants, en %</p>
          </div>
          <div class="card-body">
            <div v-if="studentEngagement.length > 0" style="height: 250px;">
              <Bar 
                :data="computedEngagementChartData"
                :options="engagementChartOptions"
              />
            </div>
            <div v-else class="text-center text-muted p-3">
              Données d'engagement non disponibles.
            </div>
          </div>
        </div>

        <!-- Quick Actions -->
        <div class="card border-0 shadow-sm">
          <div class="card-header bg-white py-3">
            <h5 class="mb-0">Actions rapides</h5>
          </div>
          <div class="card-body">
            <div class="d-grid gap-2">
              <RouterLink to="/course-editor" class="btn btn-primary">
                <i class="bi bi-plus-circle me-2"></i> Créer un nouveau cours
              </RouterLink>
              <!-- Only real destinations (no Q&A module, no separate statistics page). -->
              <RouterLink to="/live-session" class="btn btn-outline-primary">
                <i class="bi bi-camera-video me-2"></i> Programmer une session en direct
              </RouterLink>
              <RouterLink to="/manage-courses" class="btn btn-outline-primary">
                <i class="bi bi-people me-2"></i> Suivre mes cours et mes étudiants
              </RouterLink>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.rounded-circle {
  width: 50px;
  height: 50px;
  display: flex;
  align-items: center;
  justify-content: center;
}

/* Stat cards: icon beside the figure; on phones above it, so that labels
   such as « Certificats délivrés » are never cut. */
.stat-row {
  display: flex;
  align-items: center;
  gap: 1rem;
}
.stat-icon { flex-shrink: 0; }
.stat-row > div:last-child { min-width: 0; }
.stat-label { overflow-wrap: break-word; }

.course-thumb {
  width: 100px;
  height: 60px;
  object-fit: cover;
  flex-shrink: 0;
}
.course-info { min-width: 0; }

@media (max-width: 575.98px) {
  .stat-card .card-body { padding: 1rem; }
  .stat-label { font-size: 0.85rem; }
  .stat-row {
    flex-direction: column;
    align-items: flex-start;
    gap: 0.5rem;
  }
  .stat-icon {
    width: 40px;
    height: 40px;
    padding: 0 !important;
  }
  .stat-icon i { font-size: 1.1rem !important; }
  .course-thumb {
    width: 64px;
    height: 44px;
  }
}
</style>