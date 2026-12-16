<template>
  <div class="admin-courses-page container-fluid py-4">
    <div class="d-flex flex-wrap justify-content-between align-items-start gap-2 mb-1">
      <h1 class="h3 mb-0">Tous les cours</h1>
      <RouterLink to="/course-editor" class="btn btn-primary btn-sm">
        <i class="bi bi-plus-lg me-1"></i>Nouveau cours
      </RouterLink>
    </div>
    <p class="text-muted mb-4">
      Cours de tous les formateurs : changez leur statut, confiez-les à un autre formateur,
      consultez leurs étudiants ou supprimez-les.
    </p>

    <div v-if="error" class="alert alert-danger d-flex justify-content-between align-items-center" role="alert">
      <span>{{ error }}</span>
      <button type="button" class="btn-close" aria-label="Fermer" @click="error = ''"></button>
    </div>

    <form class="filters d-flex flex-wrap align-items-center gap-2 mb-3" @submit.prevent="load">
      <label for="courses-search" class="visually-hidden">Rechercher un cours</label>
      <div class="input-group search-box">
        <span class="input-group-text bg-transparent"><i class="bi bi-search"></i></span>
        <input id="courses-search" v-model.trim="search" class="form-control" type="search"
          placeholder="Titre, formateur ou catégorie" @input="scheduleLoad">
      </div>
      <label for="courses-status" class="visually-hidden">Statut</label>
      <select id="courses-status" v-model="status" class="form-select status-filter" @change="load">
        <option value="">Tous les statuts</option>
        <option v-for="s in statuses" :key="s" :value="s">{{ statusFilterLabel(s) }}</option>
      </select>
      <span v-if="instructorFilter" class="filter-chip">
        Cours de {{ instructorFilterLabel }}
        <button type="button" class="chip-clear" aria-label="Voir les cours de tous les formateurs"
          title="Tous les formateurs" @click="clearInstructorFilter">
          <i class="bi bi-x-lg"></i>
        </button>
      </span>
      <span class="result-pill ms-auto">{{ courses.length }} cours</span>
    </form>

    <div v-if="loading" class="text-center py-5">
      <div class="spinner-border text-primary" role="status"><span class="visually-hidden">Chargement…</span></div>
      <p class="mt-2 mb-0 text-muted">Chargement des cours…</p>
    </div>
    <p v-else-if="!courses.length" class="text-muted">Aucun cours ne correspond.</p>

    <div v-else class="card border-0 shadow-sm">
      <div class="table-responsive">
        <table class="table align-middle mb-0 courses-table">
          <thead class="table-light">
            <tr>
              <th scope="col">Cours</th>
              <th scope="col" class="d-none d-xl-table-cell">Formateur</th>
              <th scope="col" class="text-nowrap">Prix</th>
              <th scope="col" class="text-center">Inscrits</th>
              <th scope="col">Statut</th>
              <th scope="col" class="text-end">Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="c in courses" :key="c.id">
              <td data-label="Cours">
                <div class="d-flex align-items-center gap-2 course-cell">
                  <img :src="imageOrPlaceholder(c.image_url, 'course')" alt="" class="course-thumb d-none d-xl-block"
                    loading="lazy" @error="onImageError">
                  <div class="min-w-0">
                    <div class="fw-semibold">{{ c.title }}</div>
                    <small class="text-muted d-block">
                      {{ c.category || 'Sans catégorie' }} · créé le {{ formatDate(c.created_at) }}
                    </small>
                    <small class="d-block d-xl-none">
                      <i class="bi bi-person me-1 text-muted"></i>{{ c.instructor?.name || '—' }}
                    </small>
                  </div>
                </div>
              </td>
              <td data-label="Formateur" class="d-none d-xl-table-cell instructor-cell">
                <template v-if="c.instructor">
                  <div>{{ c.instructor.name }}</div>
                  <small class="text-muted email">{{ c.instructor.email }}</small>
                </template>
                <span v-else class="text-muted">—</span>
              </td>
              <td data-label="Prix" class="text-nowrap">{{ formatPrice(c) }}</td>
              <td data-label="Inscrits" class="text-center">
                <RouterLink :to="{ name: 'course-students', params: { id: c.id } }" class="students-link"
                  :title="`Voir les étudiants de ${c.title}`">
                  {{ c.students_count }}
                </RouterLink>
              </td>
              <td data-label="Statut" class="status-cell">
                <label :for="`course-status-${c.id}`" class="visually-hidden">Statut de {{ c.title }}</label>
                <select :id="`course-status-${c.id}`" class="form-select form-select-sm" :value="c.status"
                  :disabled="busyId === c.id"
                  @change="changeStatus(c, $event.target as HTMLSelectElement)">
                  <option v-for="s in statusesFor(c)" :key="s" :value="s">{{ courseStatusLabel(s) }}</option>
                </select>
              </td>
              <td data-label="Actions" class="text-end text-nowrap">
                <div class="action-group" role="group" :aria-label="`Actions pour ${c.title}`">
                  <RouterLink :to="{ name: 'course-editor', params: { id: c.id } }" class="btn action-btn"
                    title="Modifier le cours" :aria-label="`Modifier ${c.title}`">
                    <i class="bi bi-pencil"></i>
                  </RouterLink>
                  <RouterLink :to="{ name: 'course-students', params: { id: c.id } }" class="btn action-btn"
                    title="Étudiants inscrits" :aria-label="`Étudiants de ${c.title}`">
                    <i class="bi bi-people"></i>
                  </RouterLink>
                  <button type="button" class="btn action-btn" :disabled="busyId === c.id"
                    title="Confier à un autre formateur" :aria-label="`Confier ${c.title} à un autre formateur`"
                    @click="openReassign(c)">
                    <i class="bi bi-person-gear"></i>
                  </button>
                  <button type="button" class="btn action-btn danger" :disabled="busyId === c.id"
                    title="Supprimer le cours" :aria-label="`Supprimer ${c.title}`" @click="removeCourse(c)">
                    <i class="bi bi-trash"></i>
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Reassignment -->
    <div v-if="reassign" class="modal-backdrop-custom" @click.self="reassign = null">
      <div class="modal-card" role="dialog" aria-modal="true" aria-labelledby="reassign-title">
        <div class="modal-head">
          <h5 id="reassign-title">Confier le cours à un autre formateur</h5>
          <button type="button" class="btn-close" aria-label="Fermer" @click="reassign = null"></button>
        </div>
        <div class="modal-body-custom">
          <p class="mb-2"><strong>{{ reassign.course.title }}</strong></p>
          <p class="small text-muted">
            Formateur actuel : {{ reassign.course.instructor?.name || '—' }}
            <span v-if="reassign.course.instructor">({{ reassign.course.instructor.email }})</span>
          </p>
          <label for="reassign-instructor" class="form-label">Nouveau formateur</label>
          <SearchableSelect
            id="reassign-instructor"
            v-model="reassign.instructorId"
            :options="instructorOptions(reassign.course)"
            placeholder="Choisir un formateur"
            :invalid="!!reassign.error"
          />
          <div v-if="reassign.error" class="text-danger small mt-1">{{ reassign.error }}</div>
          <p class="small text-muted mt-2 mb-0">
            Le nouveau formateur pourra modifier le cours et suivre ses étudiants.
          </p>
        </div>
        <div class="modal-foot">
          <button type="button" class="btn btn-cancel" @click="reassign = null">Annuler</button>
          <button type="button" class="btn btn-main" :disabled="!reassign.instructorId || reassign.busy"
            @click="confirmReassign">
            <span v-if="reassign.busy" class="spinner-border spinner-border-sm me-2"></span>
            Confier le cours
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { RouterLink, useRoute, useRouter } from 'vue-router';
import SearchableSelect from '../../../components/ui/SearchableSelect.vue';
import {
  getAdminCourses, getAdminCourseOptions, updateAdminCourse, deleteAdminCourse, courseStatusLabel,
  type AdminCourseRow, type AdminCourseInstructor, type AdminCourseStatus,
} from '../../../services/api/adminCourses';
import { getApiErrorMessage } from '../../../services/api/errors';
import { confirmAction, notifyError, notifySuccess } from '../../../services/ui/feedback';
import { imageOrPlaceholder, fallbackImage } from '../../../services/ui/media';
import { roleLabel } from '../../../types/api/userTypes';

const courses = ref<AdminCourseRow[]>([]);
const statuses = ref<AdminCourseStatus[]>(['draft', 'published']);
const instructors = ref<AdminCourseInstructor[]>([]);
const loading = ref(true);
const error = ref('');
const search = ref('');
const status = ref('');
const busyId = ref<number | null>(null);
const reassign = ref<null | { course: AdminCourseRow; instructorId: number | null; busy: boolean; error: string }>(null);

// « Voir ses cours » depuis la suppression d'un compte : /admin-courses?formateur=<id>.
const route = useRoute();
const router = useRouter();
const instructorFilter = computed(() => {
  const value = Number(route.query.formateur);
  return Number.isInteger(value) && value > 0 ? value : null;
});
const instructorFilterLabel = computed(() => {
  const found = instructors.value.find(i => i.id === instructorFilter.value)
    ?? courses.value.find(c => c.instructor?.id === instructorFilter.value)?.instructor;
  return found?.name || 'ce formateur';
});
const clearInstructorFilter = async () => {
  await router.replace({ query: { ...route.query, formateur: undefined } });
  await load();
};

const onImageError = fallbackImage('course');

const STATUS_FILTER_LABELS: Record<string, string> = { draft: 'Brouillons', published: 'Publiés', archived: 'Archivés' };
const statusFilterLabel = (s: string) => STATUS_FILTER_LABELS[s] ?? courseStatusLabel(s);

/** The list follows its filters: a course that no longer matches them leaves it. */
const matchesFilters = (c: AdminCourseRow) =>
  (!status.value || c.status === status.value)
  && (!instructorFilter.value || c.instructor?.id === instructorFilter.value);

/** The statuses offered for a course (its own one included, even if unknown). */
const statusesFor = (c: AdminCourseRow) =>
  statuses.value.includes(c.status) ? statuses.value : [...statuses.value, c.status];

const formatDate = (iso: string) => new Date(iso).toLocaleDateString('fr-FR', { dateStyle: 'medium' });
const formatPrice = (c: AdminCourseRow) =>
  c.is_free || !c.price ? 'Gratuit' : `${c.price.toLocaleString('fr-FR')} XOF`;

const instructorOptions = (course: AdminCourseRow) =>
  instructors.value
    .filter(i => i.id !== course.instructor?.id)
    .map(i => ({ value: i.id, label: `${i.name} (${i.email}) · ${roleLabel(i.role)}` }));

const load = async () => {
  clearTimeout(searchTimer);
  loading.value = true;
  error.value = '';
  try {
    courses.value = await getAdminCourses({
      search: search.value || undefined,
      status: status.value || undefined,
      instructor: instructorFilter.value ?? undefined,
    });
  } catch (err) {
    error.value = getApiErrorMessage(err, 'Impossible de charger les cours.');
  } finally {
    loading.value = false;
  }
};

let searchTimer: ReturnType<typeof setTimeout> | undefined;
const scheduleLoad = () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(load, 350);
};

const loadOptions = async () => {
  try {
    const options = await getAdminCourseOptions();
    if (options.statuses?.length) statuses.value = options.statuses;
    instructors.value = options.instructors;
  } catch {
    // The list still works; reassignment will say it has no candidates.
  }
};

const replaceRow = (updated: AdminCourseRow) => {
  const index = courses.value.findIndex(c => c.id === updated.id);
  if (index === -1) return;
  // Filtre « Brouillons » : un cours qu'on vient de publier quitte la liste.
  if (matchesFilters(updated)) courses.value[index] = updated;
  else courses.value.splice(index, 1);
};

const changeStatus = async (c: AdminCourseRow, select: HTMLSelectElement) => {
  const next = select.value as AdminCourseStatus;
  if (next === c.status) return;
  busyId.value = c.id;
  try {
    const updated = await updateAdminCourse(c.id, { status: next });
    replaceRow(updated);
    notifySuccess(`« ${c.title} » : statut changé en ${courseStatusLabel(next).toLowerCase()}.`
      + (matchesFilters(updated) ? '' : ' Il ne correspond plus au filtre et quitte la liste.'));
  } catch (err) {
    select.value = c.status; // back to the real status
    notifyError(getApiErrorMessage(err, 'Le statut n’a pas pu être modifié.'));
  } finally {
    busyId.value = null;
  }
};

const openReassign = (c: AdminCourseRow) => {
  reassign.value = { course: c, instructorId: null, busy: false, error: '' };
  if (!instructors.value.length) reassign.value.error = 'Aucun autre formateur actif disponible.';
};

const confirmReassign = async () => {
  const target = reassign.value;
  if (!target?.instructorId) return;
  target.busy = true;
  target.error = '';
  try {
    const updated = await updateAdminCourse(target.course.id, { instructor_id: target.instructorId });
    replaceRow(updated);
    reassign.value = null;
    notifySuccess(`« ${updated.title} » est maintenant confié à ${updated.instructor?.name ?? 'son nouveau formateur'}.`);
  } catch (err) {
    target.error = getApiErrorMessage(err, 'Le cours n’a pas pu être confié à ce formateur.', { instructor_id: 'Formateur' });
  } finally {
    target.busy = false;
  }
};

const removeCourse = async (c: AdminCourseRow) => {
  const confirmed = await confirmAction({
    title: `Supprimer « ${c.title} » ?`,
    text: 'Le cours, ses sections, leçons et quiz seront supprimés définitivement. '
      + 'Un cours qui a des étudiants inscrits, des paiements ou des certificats ne peut pas être supprimé.',
    confirmText: 'Supprimer',
    danger: true,
  });
  if (!confirmed) return;
  busyId.value = c.id;
  try {
    await deleteAdminCourse(c.id);
    courses.value = courses.value.filter(x => x.id !== c.id);
    notifySuccess('Cours supprimé.');
  } catch (err) {
    notifyError(getApiErrorMessage(err, 'Le cours n’a pas pu être supprimé.'));
  } finally {
    busyId.value = null;
  }
};

onMounted(() => {
  void loadOptions();
  void load();
});
</script>

<style scoped lang="scss">
@use './admin-buttons';

.admin-courses-page { max-width: 1200px; }
.filter-chip {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.25rem 0.4rem 0.25rem 0.75rem;
  border-radius: 999px;
  background: #eff5ff;
  border: 1px solid #d7e4ff;
  color: #2453a7;
  font-size: 0.85rem;
  font-weight: 600;
}
.chip-clear {
  border: 0;
  background: transparent;
  color: inherit;
  padding: 0 0.25rem;
  line-height: 1;
}
.min-w-0 { min-width: 0; }
.search-box { max-width: 340px; flex: 1 1 240px; }
.status-filter { max-width: 200px; }
.result-pill {
  padding: 0.32rem 0.75rem;
  border-radius: 999px;
  font-size: 0.85rem;
  font-weight: 600;
  background: #f6f8fc;
  border: 1px solid #e6ebf3;
  color: #43536b;
}
.course-thumb {
  width: 56px;
  height: 36px;
  object-fit: cover;
  border-radius: 6px;
  flex-shrink: 0;
  background: #eef2f9;
}
.courses-table th { font-size: 0.8rem; color: #4b5563; white-space: nowrap; }
.courses-table td { font-size: 0.9rem; }
.status-cell { min-width: 120px; }
.courses-table td:first-child { min-width: 200px; }
.instructor-cell { min-width: 160px; }
.instructor-cell .email { overflow-wrap: anywhere; }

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
  &:hover { background: #f6f8fc; color: #2453a7; border-color: #2453a7; transform: none; box-shadow: none; }
  &.danger { color: #dc2626; border-color: #fecaca; }
  &.danger:hover { background: #fef2f2; border-color: #dc2626; }
  &:disabled { opacity: 0.5; }
}
.students-link { font-weight: 600; text-decoration: none; }

/* Small screens: one card per course instead of a wide table. */
@media (max-width: 767.98px) {
  .courses-table thead { display: none; }
  .courses-table tr {
    display: block;
    padding: 0.75rem 1rem;
    border-bottom: 1px solid #e7edf5;
  }
  .courses-table td {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
    padding: 0.3rem 0;
    border: 0;
    text-align: right !important;
  }
  .courses-table td::before {
    content: attr(data-label);
    font-weight: 600;
    color: #6b7280;
    font-size: 0.8rem;
    text-align: left;
  }
  .courses-table td[data-label="Cours"] { display: block; text-align: left !important; }
  .courses-table td[data-label="Cours"]::before { display: none; }
  .status-cell select { max-width: 180px; }
}

/* Modal (same style as the categories page) */
.modal-backdrop-custom {
  position: fixed; inset: 0; background: rgba(15, 23, 42, 0.5); z-index: 1050;
  display: flex; align-items: center; justify-content: center; padding: 1rem;
}
.modal-card {
  background: #fff; border-radius: 14px; width: 100%; max-width: 520px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.2);
}
.modal-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 1rem 1.25rem; border-bottom: 1px solid #eef2f7;
  h5 { margin: 0; font-weight: 700; color: #1a2332; font-size: 1.05rem; }
}
.modal-body-custom { padding: 1.25rem; }
.modal-foot {
  display: flex; justify-content: flex-end; gap: 0.5rem;
  padding: 1rem 1.25rem; border-top: 1px solid #eef2f7;
}
</style>
