<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { RouterLink } from 'vue-router';
import { useProfessorStore } from '../../../stores/professor';
import { storeToRefs } from 'pinia';
import { Professor } from '../../../types/api/professorTypes';
import { fetchAdminProfessors } from '../../../services/api/adminDashboardService';
import SearchableSelect from '../../../components/ui/SearchableSelect.vue';
import type { ProfessorStat } from '../../../types/api/admin_dashboard';
import { getApiErrorMessage } from '../../../services/api/errors';
import { confirmAction, notifyError, notifySuccess } from '../../../services/ui/feedback';
import { plural, pluralWord } from '../../../services/ui/plural';
import UserAvatar from './UserAvatar.vue';
import UserDeletionDialog from './UserDeletionDialog.vue';

const SUPER_ADMIN_UNDELETABLE = 'Le compte super administrateur ne peut pas être supprimé.';

const professorStore = useProfessorStore();

const {
  professors: professorList, // Using 'professors' from store, can alias if needed e.g. professors: storeProfessors
  isLoadingList,
  errorList
} = storeToRefs(professorStore);

const {
  fetchProfessors,
  toggleProfessorStatus: storeToggleProfessorStatus // Aliased
} = professorStore;

const formatDate = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleDateString('fr-FR', { dateStyle: 'medium' }) : '—';
const listError = computed(() =>
  errorList.value ? getApiErrorMessage(errorList.value, 'Impossible de charger les professeurs.') : '');

const professorInsights = ref<Record<number, ProfessorStat>>({});

const loadProfessorInsights = async () => {
  try {
    const stats = await fetchAdminProfessors();
    professorInsights.value = stats.reduce<Record<number, ProfessorStat>>((acc, item) => {
      acc[item.id] = item;
      return acc;
    }, {});
  } catch (err) {
    notifyError(getApiErrorMessage(err, 'Les statistiques des professeurs n’ont pas pu être chargées.'));
  }
};

// Filters (local to component)
const filters = ref({
  status: 'all', // 'all', 'active', 'inactive'
  search: '',
  sort: 'name' // name, specialization
});

onMounted(async () => {
  await Promise.all([fetchProfessors(), loadProfessorInsights()]);
});

const filteredProfessors = computed(() => {
  // Use professorList from storeToRefs directly
  let filtered = [...professorList.value];

  // Status filter
  if (filters.value.status !== 'all') {
    const isActive = filters.value.status === 'active';
    filtered = filtered.filter(prof => prof.is_active === isActive);
  }

  // Search filter
  if (filters.value.search) {
    const search = filters.value.search.toLowerCase();
    filtered = filtered.filter(prof =>
      (prof.name && prof.name.toLowerCase().includes(search)) ||
      prof.email.toLowerCase().includes(search) ||
      (prof.professor_profile?.specialization && prof.professor_profile.specialization.toLowerCase().includes(search))
    );
  }

  // Sorting
  switch (filters.value.sort) {
    case 'specialization':
      filtered.sort((a, b) =>
        (a.professor_profile?.specialization || '').localeCompare(b.professor_profile?.specialization || '')
      );
      break;
    case 'name':
    default:
      filtered.sort((a, b) => (a.name || '').localeCompare(b.name || ''));
  }
  return filtered;
});

// Suppression : même fenêtre que la page Utilisateurs (historique, désactivation
// à la place, ou suppression définitive en tapant l'email pour un super admin).
const deletionTarget = ref<Professor | null>(null);
const handleDeleteProfessor = (professor: Professor) => { deletionTarget.value = professor; };
const roleName = (p: Professor) => (typeof p.role === 'object' && p.role ? (p.role as any).name : p.role) as string;
const canDelete = (p: Professor) => roleName(p) !== 'super_admin';

const onDeleted = async (id: number) => {
  deletionTarget.value = null;
  professorStore.professors = professorStore.professors.filter(p => p.id !== id);
  delete professorInsights.value[id];
  await loadProfessorInsights();
};

const onDeactivated = async (id: number) => {
  deletionTarget.value = null;
  const prof = professorStore.professors.find(p => p.id === id);
  if (prof) prof.is_active = false;
  await loadProfessorInsights();
};

// Toggle professor status action
const handleToggleStatus = async (professor: Professor) => {
  const activating = !professor.is_active;
  const who = professor.name || professor.email;
  const confirmed = await confirmAction({
    title: activating ? `Réactiver ${who} ?` : `Désactiver ${who} ?`,
    text: activating
      ? 'Le professeur pourra de nouveau se connecter.'
      : 'Le professeur ne pourra plus se connecter. Ses cours et son historique sont conservés.',
    confirmText: activating ? 'Réactiver' : 'Désactiver',
    danger: !activating,
  });
  if (!confirmed) return;
  try {
    await storeToggleProfessorStatus(professor.id, professor.is_active);
    await loadProfessorInsights();
    notifySuccess(activating ? 'Professeur réactivé.' : 'Professeur désactivé.');
  } catch (err) {
    notifyError(getApiErrorMessage(err, 'Le statut du professeur n’a pas pu être modifié.'));
  }
};


const profRows = computed(() => filteredProfessors.value.map((professor) => {
  const insight = professorInsights.value[professor.id];
  return {
    ...professor,
    courses_count: insight?.courses_count ?? 0,
    published_courses_count: insight?.published_courses_count ?? 0,
    students_count: insight?.students_count ?? 0,
    active_students_count: insight?.active_students_count ?? 0,
    latest_course_published_at: insight?.latest_course_published_at ?? null,
    specialization: insight?.specialization ?? professor.professor_profile?.specialization ?? null,
  };
}));

</script>

<template>
  <div class="container-fluid">
    <!-- Header -->
    <div class="row mb-4">
      <div class="col-12">
        <div class="d-flex flex-wrap justify-content-between align-items-center gap-2">
          <div>
            <h1 class="mb-1">Gestion des professeurs</h1>
            <p class="text-muted mb-0">Gérez les professeurs et leurs accès</p>
          </div>
          <RouterLink :to="{ name: 'professor-form' }" class="btn btn-primary">
            <i class="bi bi-plus-circle me-2"></i>Ajouter un professeur
          </RouterLink>
        </div>
      </div>
    </div>

    <UserDeletionDialog
      v-if="deletionTarget"
      :user="deletionTarget"
      @close="deletionTarget = null"
      @load-error="notifyError"
      @deleted="onDeleted"
      @deactivated="onDeactivated"
    />

    <!-- Loading State -->
    <div v-if="isLoadingList" class="text-center py-5">
      <div class="spinner-border text-primary" role="status" style="width: 3rem; height: 3rem;">
        <span class="visually-hidden">Chargement…</span>
      </div>
      <p class="mt-3">Chargement des professeurs...</p>
    </div>

    <!-- Error State -->
    <div v-if="errorList" class="alert alert-danger" role="alert">
      {{ listError }}
    </div>

    <!-- Content when not loading and no error -->
    <template v-if="!isLoadingList && !errorList">
      <!-- Filters -->
      <div class="row mb-4">
        <div class="col-12">
          <div class="card filter-card border-0 shadow-sm">
            <div class="card-body">
              <div class="row g-3">
                <div class="col-md-4">
                  <div class="input-group">
                    <span class="input-group-text bg-transparent border-end-0">
                      <i class="bi bi-search"></i>
                    </span>
                    <input
                      type="text"
                      class="form-control border-start-0"
                      v-model="filters.search"
                      placeholder="Nom, email ou spécialisation" aria-label="Rechercher un professeur"
                    >
                  </div>
                </div>
                <div class="col-md-4">
                  <SearchableSelect
                    v-model="filters.status"
                    :searchable="false"
                    :options="[
                      { value: 'all', label: 'Tous les statuts' },
                      { value: 'active', label: 'Actifs' },
                      { value: 'inactive', label: 'Inactifs' },
                    ]"
                  />
                </div>
                <div class="col-md-4">
                  <SearchableSelect
                    v-model="filters.sort"
                    :searchable="false"
                    :options="[
                      { value: 'name', label: 'Trier par nom' },
                      { value: 'specialization', label: 'Trier par spécialisation' },
                    ]"
                  />
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Professors List -->
      <div class="card border-0 shadow-sm">
        <div class="card-header bg-white py-3 px-4 d-flex flex-wrap gap-2 justify-content-between align-items-center border-bottom">
          <h5 class="mb-0">Liste des professeurs</h5>
          <span class="result-pill">{{ plural(filteredProfessors.length, 'résultat') }}</span>
        </div>

        <div class="table-responsive prof-table-wrap">
          <table class="table table-hover align-middle mb-0 prof-table">
            <thead>
              <tr>
                <th scope="col">Professeur</th>
                <th scope="col" class="d-none d-xxl-table-cell">Contact</th>
                <th scope="col">Spécialisation</th>
                <th scope="col" class="d-none d-xl-table-cell">Statut</th>
                <th scope="col" class="text-end">Actions</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="professor in profRows" :key="professor.id">
                <td>
                  <div class="d-flex align-items-center gap-2">
                    <UserAvatar :url="(professor as any).avatar_url" :name="professor.name || professor.email" :size="40" />
                    <div class="prof-ident">
                      <div class="fw-semibold text-dark text-break">
                        {{ professor.name || professor.email }}
                        <span v-if="!professor.name" class="badge text-bg-warning ms-1" title="Ajoutez son nom depuis « Modifier »">Nom manquant</span>
                      </div>
                      <small class="text-muted d-block text-break">{{ professor.email }}</small>
                      <small class="text-muted d-block d-xxl-none">{{ professor.phone || 'Téléphone non renseigné' }}</small>
                      <small class="text-muted d-block">Inscrit le {{ formatDate(professor.created_at) }}</small>
                      <span :class="['status-pill', 'mt-1', 'd-xl-none', professor.is_active ? 'status-active' : 'status-inactive']">
                        {{ professor.is_active ? 'Actif' : 'Inactif' }}
                      </span>
                    </div>
                  </div>
                </td>

                <td class="d-none d-xxl-table-cell">
                  <div class="small fw-medium text-break">{{ professor.email }}</div>
                  <div class="small text-muted">{{ professor.phone || 'Téléphone non renseigné' }}</div>
                  <div class="small text-muted">{{ professor.country || 'Pays non renseigné' }}</div>
                </td>

                <td class="spec-cell">
                  <span class="spec-pill">
                    {{ professor.specialization || 'Non spécifiée' }}
                  </span>
                  <div class="small text-muted mt-2">
                    <i class="bi bi-journal-check me-1"></i>
                    {{ professor.published_courses_count }} {{ pluralWord(professor.published_courses_count, 'cours publié', 'cours publiés') }} / {{ professor.courses_count }} au total
                  </div>
                  <div class="small text-muted">
                    <i class="bi bi-people me-1"></i>
                    {{ plural(professor.active_students_count, 'étudiant actif', 'étudiants actifs') }} / {{ plural(professor.students_count, 'inscrit') }}
                  </div>
                  <div v-if="professor.latest_course_published_at" class="small text-muted">
                    <i class="bi bi-calendar-event me-1"></i>
                    Dernière publication : {{ formatDate(professor.latest_course_published_at) }}
                  </div>
                </td>

                <td class="text-nowrap d-none d-xl-table-cell">
                  <span :class="[
                    'status-pill',
                    professor.is_active ? 'status-active' : 'status-inactive'
                  ]">
                    <i :class="['bi me-1', professor.is_active ? 'bi-check-circle' : 'bi-pause-circle']"></i>
                    {{ professor.is_active ? 'Actif' : 'Inactif' }}
                  </span>
                </td>

                <td class="text-end text-nowrap">
                  <div class="action-group" role="group" :aria-label="`Actions pour ${professor.name || professor.email}`">
                    <RouterLink
                      :to="{ name: 'professor-detail', params: { id: professor.id } }"
                      class="btn action-btn"
                      title="Détails"
                      :aria-label="`Détails de ${professor.name || professor.email}`"
                    >
                      <i class="bi bi-eye"></i>
                    </RouterLink>
                    <RouterLink
                      :to="{ name: 'professor-form', params: { id: professor.id } }"
                      class="btn action-btn"
                      title="Modifier"
                      :aria-label="`Modifier ${professor.name || professor.email}`"
                    >
                      <i class="bi bi-pencil-square"></i>
                    </RouterLink>
                    <button
                      type="button"
                      class="btn action-btn"
                      @click="handleToggleStatus(professor)"
                      :title="professor.is_active ? 'Désactiver' : 'Réactiver'"
                      :aria-label="`${professor.is_active ? 'Désactiver' : 'Réactiver'} ${professor.name || professor.email}`"
                    >
                      <i :class="['bi', professor.is_active ? 'bi-toggle-on' : 'bi-toggle-off']"></i>
                    </button>
                    <button
                      v-if="canDelete(professor)"
                      type="button"
                      class="btn action-btn danger"
                      @click="handleDeleteProfessor(professor)"
                      title="Supprimer"
                      :aria-label="`Supprimer ${professor.name || professor.email}`"
                    >
                      <i class="bi bi-trash"></i>
                    </button>
                    <span v-else class="undeletable" tabindex="0" :title="SUPER_ADMIN_UNDELETABLE"
                      :aria-label="SUPER_ADMIN_UNDELETABLE">
                      <i class="bi bi-shield-lock"></i>
                    </span>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- Empty State for filtered list -->
      <div v-if="!isLoadingList && filteredProfessors.length === 0 && !errorList" class="text-center py-5 mt-4">
        <div class="mb-3">
          <i class="bi bi-people display-4 text-muted"></i>
        </div>
        <h4>Aucun professeur ne correspond à vos critères</h4>
        <p class="text-muted">Essayez d'ajuster vos filtres ou <RouterLink :to="{ name: 'professor-form' }">ajoutez un nouveau professeur</RouterLink>.</p>
      </div>
    </template> <!-- End of v-if="!isLoadingList && !errorList" -->
  </div>
</template>

<style scoped>
.badge.fs-xs { /* Custom small badge */
  font-size: 0.75em;
  padding: 0.4em 0.6em;
}

.result-pill {
  padding: 0.32rem 0.75rem;
  border-radius: 999px;
  font-size: 0.85rem;
  font-weight: 600;
  background: #f6f8fc;
  border: 1px solid #e6ebf3;
  color: #43536b;
}

.prof-table-wrap {
  overflow-x: auto;
}

.prof-table td {
  font-size: 0.9rem;
}

.spec-cell {
  min-width: 170px;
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

.prof-table thead th {
  position: sticky;
  top: 0;
  z-index: 1;
  background: #f8fafc;
  color: #5b6b84;
  border-bottom: 1px solid #e7edf5;
  font-size: 0.76rem;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  font-weight: 700;
  white-space: nowrap;
}

.prof-table tbody tr {
  border-bottom: 1px solid #eef3f8;
}

.prof-table tbody tr:nth-child(even) {
  background: #fcfdff;
}

.prof-table tbody tr:hover {
  background: #f6faff;
}

.prof-ident {
  min-width: 0;
}

.prof-table td:first-child {
  min-width: 190px;
}

.spec-pill {
  display: inline-block;
  max-width: 100%;
  white-space: normal;
  padding: 0.28rem 0.7rem;
  border-radius: 999px;
  border: 1px solid #d7e4ff;
  background: #eff5ff;
  color: #2453a7;
  font-size: 0.78rem;
  font-weight: 600;
}

.status-pill {
  display: inline-flex;
  align-items: center;
  padding: 0.28rem 0.64rem;
  border-radius: 999px;
  font-size: 0.78rem;
  font-weight: 700;
}

.status-active {
  color: #18794e;
  background: #eaf8f1;
  border: 1px solid #c7efd9;
}

.status-inactive {
  color: #b02a37;
  background: #fdecef;
  border: 1px solid #f8c6cd;
}

.card {
  transition: box-shadow 0.2s ease-in-out;
}

/* Pas de déplacement au survol (thème global) : il ouvrait un nouveau contexte
   d'empilement et les listes des filtres passaient derrière la carte suivante. */
.card:hover {
  transform: none;
  box-shadow: 0 .5rem 1rem rgba(0,0,0,.1)!important;
}

/* La carte des filtres reste au-dessus de la liste (listes déroulantes ouvertes). */
.filter-card {
  position: relative;
  z-index: 5;
}

.undeletable {
  width: 32px;
  height: 32px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  color: #9ca3af;
  cursor: help;
}

.input-group-text {
  border-right: 0; /* For seamless search input */
}
.form-control.border-start-0 {
  border-left:0;
}

@media (max-width: 767.98px) {
  .prof-table {
    min-width: 640px;
  }
}

</style>