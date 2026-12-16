<script setup lang="ts">
import { onMounted, computed, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { storeToRefs } from 'pinia'
import { useAdminDashboardStore } from '../../../stores/adminDashboardStore'
import UserDeletionDialog from './UserDeletionDialog.vue'
import { activityIcon, activityLabel, monthLabel } from '../../../services/api/adminDashboardService'
import { notifyError } from '../../../services/ui/feedback'
import type { ProfessorStat } from '../../../types/api/admin_dashboard'
import { Chart as ChartJS, ArcElement, Tooltip, Legend, CategoryScale, LinearScale, PointElement, LineElement, BarElement, Title, Filler } from 'chart.js'
import { Doughnut, Line } from 'vue-chartjs'

ChartJS.register(ArcElement, Tooltip, Legend, CategoryScale, LinearScale, PointElement, LineElement, BarElement, Title, Filler)

const adminDashboardStore = useAdminDashboardStore()
const {
  stats,
  professors,
  recentActivities,
  userDistribution,
  monthlyRegistrations,
  isLoading,
  error
} = storeToRefs(adminDashboardStore)

// Même fenêtre de suppression que les pages Utilisateurs et Professeurs.
const deletionTarget = ref<ProfessorStat | null>(null)

onMounted(() => {
  adminDashboardStore.loadAllAdminDashboardData()
})

const handleDeleteProfessor = (professor: ProfessorStat) => { deletionTarget.value = professor }
const onDeletionDone = async () => {
  deletionTarget.value = null
  await adminDashboardStore.loadAllAdminDashboardData()
}

const formatDateTime = (iso: string) =>
  new Date(iso).toLocaleString('fr-FR', { dateStyle: 'medium', timeStyle: 'short' })

const computedUserDistributionChartData = computed(() => {
  if (!userDistribution.value) {
    return { labels: [], datasets: [{ data: [] }] }
  }
  return {
    labels: ['Étudiants', 'Professeurs', 'Administrateurs'],
    datasets: [
      {
        backgroundColor: ['#3498db', '#2ecc71', '#e74c3c'],
        data: [
          userDistribution.value.students_count,
          userDistribution.value.professors_count,
          userDistribution.value.admins_count,
        ],
      },
    ],
  }
})

const userDistributionOptions = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: {
      display: true,
      position: 'bottom' as const,
    },
  },
}

const computedRegistrationChartData = computed(() => {
  if (!monthlyRegistrations.value || monthlyRegistrations.value.length === 0) {
    return { labels: [], datasets: [{ data: [] }] }
  }
  return {
    labels: monthlyRegistrations.value.map(monthLabel),
    datasets: [
      {
        label: 'Nouveaux comptes',
        backgroundColor: 'rgba(52, 152, 219, 0.2)',
        borderColor: '#3498db',
        borderWidth: 2,
        data: monthlyRegistrations.value.map(item => item.count),
        tension: 0.4,
        fill: true,
      },
    ],
  }
})

const registrationOptions = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: {
    legend: {
      display: true,
      position: 'bottom' as const,
    },
  },
  scales: {
    y: {
      beginAtZero: true,
      ticks: { precision: 0 },
    },
  },
}
</script>

<script lang="ts">
export default {
  name: 'AdminDashboard'
}
</script>

<template>
  <div class="admin-dashboard">
    <UserDeletionDialog
      v-if="deletionTarget"
      :user="deletionTarget"
      @close="deletionTarget = null"
      @load-error="(message: string) => notifyError(message)"
      @deleted="onDeletionDone"
      @deactivated="onDeletionDone"
    />
    <!-- Loading and Error States -->
    <div v-if="isLoading" class="text-center py-5">
      <div class="spinner-border text-primary" role="status"><span class="visually-hidden">Chargement…</span></div>
      <p class="mt-2 mb-0 text-muted">Chargement du tableau de bord…</p>
    </div>
    <div v-if="error" class="alert alert-warning">
      Certaines données n’ont pas pu être chargées : {{ error }}
    </div>

    <!-- Stats Cards -->
    <div v-if="!isLoading && stats" class="row g-3 mb-4">
      <div class="col-sm-6 col-xl-3">
        <div class="card stat-card h-100 border-0 shadow-sm">
          <div class="card-body">
            <div class="d-flex align-items-center">
              <div class="stat-icon rounded-circle bg-primary bg-opacity-10 me-3">
                <i class="bi bi-people text-primary fs-4"></i>
              </div>
              <div class="min-w-0">
                <h6 class="stat-title mb-0 text-muted">Utilisateurs</h6>
                <h3 class="mb-0">{{ stats.total_users ?? '—' }}</h3>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="col-sm-6 col-xl-3">
        <div class="card stat-card h-100 border-0 shadow-sm">
          <div class="card-body">
            <div class="d-flex align-items-center">
              <div class="stat-icon rounded-circle bg-success bg-opacity-10 me-3">
                <i class="bi bi-person-workspace text-success fs-4"></i>
              </div>
              <div class="min-w-0">
                <h6 class="stat-title mb-0 text-muted">Professeurs</h6>
                <h3 class="mb-0">{{ stats.total_professors ?? '—' }}</h3>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="col-sm-6 col-xl-3">
        <div class="card stat-card h-100 border-0 shadow-sm">
          <div class="card-body">
            <div class="d-flex align-items-center">
              <div class="stat-icon rounded-circle bg-warning bg-opacity-10 me-3">
                <i class="bi bi-book text-warning fs-4"></i>
              </div>
              <div class="min-w-0">
                <h6 class="stat-title mb-0 text-muted">Cours</h6>
                <h3 class="mb-0">{{ stats.total_courses ?? '—' }}</h3>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="col-sm-6 col-xl-3">
        <div class="card stat-card h-100 border-0 shadow-sm">
          <div class="card-body">
            <div class="d-flex align-items-center">
              <div class="stat-icon rounded-circle bg-info bg-opacity-10 me-3">
                <i class="bi bi-graph-up-arrow text-info fs-4"></i>
              </div>
              <div class="min-w-0">
                <h6 class="stat-title mb-0 text-muted">Inscriptions aux cours (30 j)</h6>
                <h3 class="mb-0">{{ stats.new_enrollments_last_month ?? '—' }}</h3>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Main Dashboard Content -->
    <div v-if="!isLoading" class="row g-4">
      <!-- Left Column -->
      <div class="col-xl-8">
        <div class="card border-0 shadow-sm mb-4">
          <div class="card-header bg-white py-3">
            <div class="card-head-row">
              <h5 class="mb-0">Professeurs</h5>
              <div class="d-flex flex-wrap gap-2">
                <RouterLink to="/manage-professors" class="btn btn-sm btn-outline-primary">
                  Gérer les professeurs
                </RouterLink>
                <RouterLink to="/professor-form" class="btn btn-sm btn-primary">
                  <i class="bi bi-plus"></i> Ajouter
                </RouterLink>
              </div>
            </div>
          </div>
          <div class="card-body">
            <div v-if="professors.length === 0" class="text-center text-muted p-3">
              Aucun professeur à afficher.
            </div>
            <div v-else class="table-responsive">
              <table class="table table-hover align-middle mb-0">
                <thead>
                  <tr>
                    <th scope="col">Professeur</th>
                    <th scope="col" class="text-center">Cours</th>
                    <th scope="col" class="text-center">Publiés</th>
                    <th scope="col" class="text-center">Étudiants</th>
                    <th scope="col" class="text-end">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="professor in professors" :key="professor.id">
                    <td class="text-break">
                      <div class="fw-semibold">{{ professor.name || professor.email }}</div>
                      <small class="text-muted">{{ professor.email }}</small>
                    </td>
                    <td class="text-center">{{ professor.courses_count }}</td>
                    <td class="text-center">{{ professor.published_courses_count }}</td>
                    <td class="text-center">{{ professor.students_count }}</td>
                    <td class="text-end text-nowrap">
                      <div class="action-group">
                      <RouterLink :to="{ name: 'professor-detail', params: { id: professor.id } }" class="btn action-btn"
                        title="Voir le profil" :aria-label="`Voir le profil de ${professor.name || professor.email}`">
                        <i class="bi bi-eye"></i>
                      </RouterLink>
                      <RouterLink :to="`/professor-form/${professor.id}`" class="btn action-btn"
                        title="Modifier" :aria-label="`Modifier ${professor.name || professor.email}`">
                        <i class="bi bi-pencil"></i>
                      </RouterLink>
                      <button
                        type="button"
                        class="btn action-btn danger"
                        @click="handleDeleteProfessor(professor)"
                        title="Supprimer ce professeur"
                        :aria-label="`Supprimer ${professor.name || professor.email}`"
                      >
                        <i class="bi bi-trash"></i>
                      </button>
                      </div>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <!-- Recent Activities -->
        <div class="card border-0 shadow-sm">
          <div class="card-header bg-white py-3">
            <div class="card-head-row">
              <h5 class="mb-0">Activités récentes</h5>
              <RouterLink to="/audit-log" class="small fw-semibold text-decoration-none">Voir le journal d’audit <i class="bi bi-arrow-right"></i></RouterLink>
            </div>
          </div>
          <div class="card-body">
            <div v-if="recentActivities.length === 0" class="text-center text-muted p-3">
              Aucune activité récente.
            </div>
            <div v-else class="list-group list-group-flush">
              <div v-for="activity in recentActivities" :key="activity.id" class="list-group-item px-0 py-3">
                <div class="d-flex align-items-center">
                  <div class="flex-shrink-0 me-3">
                    <div class="activity-icon rounded-circle bg-light">
                      <i :class="['bi', activityIcon(activity.action), 'text-primary']"></i>
                    </div>
                  </div>
                  <div class="min-w-0">
                    <p class="mb-0 text-break">
                      <strong>{{ activity.user_name }}</strong>
                      {{ activityLabel(activity.action) }}
                      <span class="fw-semibold">{{ activity.resource_name }}</span>
                    </p>
                    <small class="text-muted">{{ formatDateTime(activity.timestamp) }}</small>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Right Column -->
      <div class="col-xl-4">
        <div class="row g-4">
          <!-- User Distribution Chart -->
          <div class="col-md-6 col-xl-12">
            <div class="card border-0 shadow-sm h-100">
              <div class="card-header bg-white py-3">
                <h5 class="mb-0">Répartition des utilisateurs</h5>
              </div>
              <div class="card-body">
                <div v-if="userDistribution" style="height: 250px;">
                  <Doughnut
                    :data="computedUserDistributionChartData"
                    :options="userDistributionOptions"
                  />
                </div>
                <div v-else class="text-center text-muted p-3">
                  Données de répartition non disponibles.
                </div>
              </div>
            </div>
          </div>

          <!-- Registration Chart -->
          <div class="col-md-6 col-xl-12">
            <div class="card border-0 shadow-sm h-100">
              <div class="card-header bg-white py-3">
                <h5 class="mb-0">Nouveaux comptes par mois</h5>
              </div>
              <div class="card-body">
                <div v-if="monthlyRegistrations.length > 0" style="height: 250px;">
                  <Line
                    :data="computedRegistrationChartData"
                    :options="registrationOptions"
                  />
                </div>
                <div v-else class="text-center text-muted p-3">
                  Données d’inscription non disponibles.
                </div>
              </div>
            </div>
          </div>

          <!-- Quick Actions -->
          <div class="col-12">
            <div class="card border-0 shadow-sm">
              <div class="card-header bg-white py-3">
                <h5 class="mb-0">Actions rapides</h5>
              </div>
              <div class="card-body">
                <div class="d-grid gap-2">
                  <RouterLink to="/professor-form" class="btn btn-primary">
                    <i class="bi bi-person-plus me-2"></i> Ajouter un professeur
                  </RouterLink>
                  <RouterLink to="/all-courses" class="btn btn-outline-primary">
                    <i class="bi bi-collection me-2"></i> Tous les cours
                  </RouterLink>
                  <RouterLink to="/manage-users" class="btn btn-outline-primary">
                    <i class="bi bi-people me-2"></i> Gérer les utilisateurs
                  </RouterLink>
                  <RouterLink to="/audit-log" class="btn btn-outline-primary">
                    <i class="bi bi-journal-text me-2"></i> Journal d’audit
                  </RouterLink>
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
/* Chiffres clés : pas de marge en plus de celle du thème, pour que les titres
   tiennent sur une ligne à 1280 px (« Professeurs » se coupait en deux). */
.card.stat-card { padding: 0; }
.stat-title {
  overflow-wrap: normal;
  word-break: normal;
  hyphens: none;
  line-height: 1.3;
}
.stat-icon,
.activity-icon {
  width: 44px;
  height: 44px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}

.activity-icon {
  width: 44px;
  height: 44px;
}

.min-w-0 {
  min-width: 0;
}

/* Compact icon buttons (the global .btn style is too large for a table). */
.action-group { display: inline-flex; gap: 4px; }
.btn.action-btn {
  width: 32px;
  height: 32px;
  padding: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: #fff;
  color: #4b5563;
  border: 1px solid #e2e8f0;
  border-radius: 6px;
  font-size: 0.85rem;
  box-shadow: none;
  transform: none;
}
.btn.action-btn:hover { background: #f6f8fc; color: #2453a7; border-color: #2453a7; transform: none; box-shadow: none; }
.btn.action-btn.danger { color: #dc2626; border-color: #fecaca; }
.btn.action-btn.danger:hover { background: #fef2f2; border-color: #dc2626; }

/* Title and buttons side by side, stacked when there is not enough room. */
.card-head-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem 1rem;
}
</style>
