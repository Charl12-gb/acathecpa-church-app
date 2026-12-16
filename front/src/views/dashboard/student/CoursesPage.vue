<script setup lang="ts">
import { percent } from '../../../services/ui/percent';
import { ref, onMounted, computed } from 'vue';
import { RouterLink } from 'vue-router';
import { triggerStudentCertificateCheck } from '../../../services/api/course';
import { getMyEnrolledCoursesWithActivity, type EnrolledCourse } from '../../../services/api/enrollment';
import { getCertificatePdf } from '../../../services/api/certificates';
import { getApiErrorMessage } from '../../../services/api/errors';
import { resolveMediaUrl } from '../../../services/api/upload';
import { notifyError, notifySuccess } from '../../../services/ui/feedback';
import { pluralWord } from '../../../services/ui/plural';
import SearchableSelect from '../../../components/ui/SearchableSelect.vue';
import { imageOrPlaceholder, fallbackImage } from '../../../services/ui/media';

const courses = ref<EnrolledCourse[]>([]);
const isLoading = ref(true);
const error = ref<string | null>(null);

const filters = ref({
  status: 'all', // all, in-progress, completed
  sort: 'recent', // recent, progress, alphabetical
});

const fetchMyCourses = async () => {
  isLoading.value = true;
  error.value = null;
  try {
    courses.value = await getMyEnrolledCoursesWithActivity();
  } catch (err) {
    // Jamais le message technique : une phrase simple, et le bouton Réessayer.
    error.value = getApiErrorMessage(err, 'Impossible de charger vos cours pour le moment.');
  } finally {
    isLoading.value = false;
  }
};

onMounted(fetchMyCourses);

// ── Données de l'étudiant sur chaque cours ──────────────────────────────────
const progressOf = (course: EnrolledCourse) => course.enrollment?.progress_percentage ?? course.progress ?? 0;
const isCompleted = (course: EnrolledCourse) => progressOf(course) >= 100 || !!course.enrollment?.completed_at;
/** Dernière activité de l'étudiant (leçon, quiz, certificat), sinon son inscription. */
const activityOf = (course: EnrolledCourse) => course.enrollment?.last_activity_at || course.enrollment?.enrolled_at || null;
const activityTime = (course: EnrolledCourse) => {
  const value = activityOf(course);
  return value ? new Date(value).getTime() : 0;
};
const formatDate = (value: string | null) =>
  value ? new Date(value).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' }) : '';
const instructorPhoto = (course: EnrolledCourse) => {
  const url = (course.instructor as { avatar_url?: string | null } | undefined)?.avatar_url;
  return url ? resolveMediaUrl(url) : '';
};

// ── Certificat : le PDF officiel (le même que la page Certificats) ─────────
const certificateBusy = ref<number | null>(null);
const certificateErrors = ref<Record<number, string>>({});

const openCertificatePdf = async (certificateId: number) => {
  // Ouverte tout de suite (sinon le navigateur bloque la fenêtre), remplie quand le PDF arrive.
  const w = window.open('', '_blank');
  try {
    const blob = await getCertificatePdf(certificateId);
    const url = URL.createObjectURL(new Blob([blob], { type: 'application/pdf' }));
    if (w) w.location.href = url;
    else window.location.href = url;
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  } catch (err) {
    w?.close();
    notifyError(getApiErrorMessage(err, "Le certificat n'a pas pu être ouvert."));
  }
};

/** Cours terminé : ouvre le certificat, ou le demande s'il n'a pas encore été délivré. */
const handleCertificate = async (course: EnrolledCourse) => {
  const { [course.id]: _previous, ...others } = certificateErrors.value;
  certificateErrors.value = others;
  const existing = course.enrollment?.certificate_id;
  if (existing) {
    await openCertificatePdf(existing);
    return;
  }
  certificateBusy.value = course.id;
  try {
    const certificate = await triggerStudentCertificateCheck(course.id);
    if (certificate && typeof certificate === 'object' && course.enrollment) {
      course.enrollment.certificate_id = certificate.id;
      notifySuccess('Votre certificat est prêt. Cliquez sur « Certificat » pour l’ouvrir.');
    } else {
      certificateErrors.value = { ...certificateErrors.value, [course.id]: 'Les conditions pour obtenir le certificat ne sont pas encore remplies.' };
    }
  } catch (err) {
    certificateErrors.value = {
      ...certificateErrors.value,
      [course.id]: getApiErrorMessage(err, "Le certificat n'a pas pu être délivré. Réessayez dans un instant."),
    };
  } finally {
    certificateBusy.value = null;
  }
};

// Résumé de la carte : le résumé court, sinon le début de la description
// (rien du tout si le cours n'a ni l'un ni l'autre, jamais « undefined… »).
const summaryOf = (course: EnrolledCourse): string => {
  if (course.short_description?.trim()) return course.short_description.trim();
  const text = (course.description ?? '').trim();
  return text.length > 130 ? `${text.slice(0, 130).trimEnd()}…` : text;
};

// Computed courses based on filters
const filteredCourses = computed(() => {
  let filtered = [...courses.value];

  if (filters.value.status === 'in-progress') {
    filtered = filtered.filter(course => !isCompleted(course));
  } else if (filters.value.status === 'completed') {
    filtered = filtered.filter(isCompleted);
  }

  switch (filters.value.sort) {
    case 'progress':
      filtered.sort((a, b) => progressOf(b) - progressOf(a));
      break;
    case 'alphabetical':
      filtered.sort((a, b) => a.title.localeCompare(b.title, 'fr'));
      break;
    default: // « Plus récents » : la dernière activité de l'étudiant
      filtered.sort((a, b) => activityTime(b) - activityTime(a));
  }

  return filtered;
});
</script>

<template>
  <div class="student-courses-page">
    <!-- Toolbar : Filters unified -->
    <div class="toolbar">
      <div class="toolbar-top">
        <div class="toolbar-title">
          <h1>Mes cours</h1>
          <span class="result-count">
            <strong>{{ filteredCourses.length }}</strong> {{ pluralWord(filteredCourses.length, 'cours', 'cours') }}
          </span>
        </div>
        <RouterLink to="/browse-courses" class="btn-explore">
          <i class="bi bi-plus-lg"></i> Explorer les cours
        </RouterLink>
      </div>

      <div class="toolbar-bottom">
        <div class="toolbar-selects">
          <SearchableSelect
            v-model="filters.status"
            class="toolbar-select"
            :searchable="false"
            :options="[
              { value: 'all', label: 'Tous les cours' },
              { value: 'in-progress', label: 'En cours' },
              { value: 'completed', label: 'Terminés' },
            ]"
          />
          <SearchableSelect
            v-model="filters.sort"
            class="toolbar-select"
            :searchable="false"
            :options="[
              { value: 'recent', label: 'Plus récents' },
              { value: 'progress', label: 'Progression' },
              { value: 'alphabetical', label: 'Ordre alphabétique' },
            ]"
          />
        </div>
      </div>
    </div>

    <!-- Loading -->
    <div v-if="isLoading" class="loading-state">
      <div class="spinner"></div>
      <p>Chargement de vos cours…</p>
    </div>

    <!-- Error -->
    <div v-else-if="error" class="error-banner">
      <i class="bi bi-exclamation-triangle-fill"></i>
      <span>{{ error }}</span>
      <button @click="fetchMyCourses">Réessayer</button>
    </div>

    <!-- Course List -->
    <div v-else-if="filteredCourses.length > 0" class="course-list">
      <article v-for="course in filteredCourses" :key="course.id" class="course-card">
        <!-- Thumbnail -->
        <RouterLink :to="{ name: 'course-detail', params: { id: course.id } }" class="card-thumb">
          <img
            :src="imageOrPlaceholder(course.image_url, 'course')"
            :alt="course.title"
            loading="lazy"
            @error="fallbackImage('course')($event)"
          >
          <span
            class="thumb-badge"
            :class="{
              completed: isCompleted(course),
              'in-progress': !isCompleted(course) && progressOf(course) > 0
            }"
          >
            <template v-if="isCompleted(course)">
              <i class="bi bi-patch-check-fill"></i> Terminé
            </template>
            <template v-else>
              {{ percent(progressOf(course)) }}
            </template>
          </span>
        </RouterLink>

        <!-- Body -->
        <div class="card-body">
          <div v-if="activityOf(course)" class="card-header-row">
            <span class="card-date">
              <i class="bi bi-clock" aria-hidden="true"></i> Dernière activité : {{ formatDate(activityOf(course)) }}
            </span>
          </div>

          <RouterLink :to="{ name: 'course-detail', params: { id: course.id } }" class="card-title">
            {{ course.title }}
          </RouterLink>
          <p v-if="summaryOf(course)" class="card-desc">{{ summaryOf(course) }}</p>

          <div class="card-progress">
            <div class="progress-track">
              <div class="progress-fill" :style="{ width: Math.min(100, progressOf(course)) + '%' }"></div>
            </div>
            <span class="progress-label">{{ percent(progressOf(course)) }}</span>
          </div>

          <div class="card-meta">
            <span class="meta-instructor">
              <img
                v-if="instructorPhoto(course)"
                :src="instructorPhoto(course)"
                :alt="`Photo de ${course.instructor.name}`"
                class="instructor-avatar instructor-photo"
                loading="lazy"
              >
              <span v-else class="instructor-avatar" aria-hidden="true"><i class="bi bi-person-fill"></i></span>
              {{ course.instructor.name }}
            </span>
          </div>
        </div>

        <!-- Side panel -->
        <div class="card-side">
          <template v-if="!isCompleted(course)">
            <RouterLink
              class="btn-action primary"
              :to="{ name: 'course-detail', params: { id: course.id } }"
            >
              <i class="bi bi-play-fill"></i> Continuer
            </RouterLink>
          </template>
          <template v-else>
            <RouterLink
              class="btn-action outline"
              :to="{ name: 'course-detail', params: { id: course.id } }"
            >
              <i class="bi bi-eye"></i> Revoir
            </RouterLink>
            <button
              class="btn-action cert"
              :disabled="certificateBusy === course.id"
              :title="course.enrollment?.certificate_id ? 'Ouvrir le certificat (PDF)' : 'Demander le certificat de ce cours'"
              @click="handleCertificate(course)"
            >
              <span v-if="certificateBusy === course.id" class="spinner-border spinner-border-sm" role="status"></span>
              <template v-else-if="course.enrollment?.certificate_id">
                <i class="bi bi-award-fill" aria-hidden="true"></i> Certificat
              </template>
              <template v-else>
                <i class="bi bi-patch-check" aria-hidden="true"></i> Obtenir le certificat
              </template>
            </button>
            <p v-if="certificateErrors[course.id]" class="cert-error" role="alert">{{ certificateErrors[course.id] }}</p>
          </template>
          <RouterLink
            :to="{ name: 'course-detail', params: { id: course.id } }"
            class="btn-details"
          >
            Voir détails <i class="bi bi-arrow-right"></i>
          </RouterLink>
        </div>
      </article>
    </div>

    <!-- Empty State -->
    <div v-else class="empty-state">
      <div class="empty-illustration">
        <i class="bi bi-journal-x"></i>
      </div>
      <h3>Aucun cours trouvé</h3>
      <p>Ajustez vos filtres ou explorez notre catalogue de cours</p>
      <RouterLink to="/browse-courses" class="btn-reset">
        <i class="bi bi-plus-lg"></i> Explorer les cours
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

.student-courses-page {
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

.btn-explore {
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

.toolbar-bottom {
  padding-top: 0.75rem;
  border-top: 1px solid color.adjust($border, $lightness: 3%);
}

.toolbar-selects {
  display: flex;
  gap: 0.5rem;
}
.toolbar-select {
  min-width: 170px;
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
  overflow: hidden;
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
  display: block;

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
  background: rgba(#fff, 0.95);
  color: $primary-dark;
  border-radius: 8px;
  padding: 0.2rem 0.6rem;
  font-size: 0.72rem;
  font-weight: 700;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.1);

  &.completed {
    background: #10b981;
    color: #fff;
  }

  &.in-progress {
    background: $primary;
    color: #fff;
  }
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
  margin-bottom: 0.3rem;
  text-decoration: none;
  display: -webkit-box;
  -webkit-line-clamp: 1;
  -webkit-box-orient: vertical;
  overflow: hidden;
  transition: color 0.15s;
  &:hover { color: $primary; }
}

.card-desc {
  font-size: 0.82rem;
  color: $gray;
  line-height: 1.55;
  margin-bottom: 0.6rem;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

// ── Progress bar ────────────────────────────────
.card-progress {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  margin-bottom: 0.6rem;
}

.progress-track {
  flex: 1;
  height: 6px;
  background: #eef3fb;
  border-radius: 99px;
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, $primary, #2f6ed8);
  border-radius: 99px;
  transition: width 0.4s ease;
}

.progress-label {
  font-size: 0.75rem;
  font-weight: 700;
  color: $primary;
  white-space: nowrap;
}

// ── Meta ────────────────────────────────────────
.card-meta {
  margin-top: auto;
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.meta-instructor {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  font-size: 0.82rem;
  font-weight: 500;
  color: $dark;
}

.instructor-photo {
  object-fit: cover;
}

.instructor-avatar {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: $primary-soft;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  i { color: $primary; font-size: 0.75rem; }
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

  &.outline {
    background: #fff;
    color: $primary;
    border: 1.5px solid $border;
    &:hover { border-color: $primary; background: $primary-soft; color: $primary; }
  }

  &.cert {
    background: linear-gradient(135deg, #b8860b, #d4a843);
    color: #fff;
    &:hover { background: linear-gradient(135deg, #9a7209, #b8860b); transform: translateY(-1px); }
    &:disabled { opacity: 0.6; cursor: not-allowed; }
  }
}

.btn-details {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.3rem;
  font-size: 0.75rem;
  font-weight: 500;
  color: $primary;
  text-decoration: none;
  transition: gap 0.2s;
  &:hover { gap: 0.5rem; text-decoration: underline; }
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

.cert-error {
  width: 100%;
  margin: 0;
  font-size: 0.72rem;
  line-height: 1.35;
  color: #b42318;
  text-align: center;
}

// ─── Responsive ─────────────────────────────────
@media (max-width: 767.98px) {
  .toolbar-top {
    flex-direction: column;
    align-items: flex-start;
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
  }

  .card-side {
    width: 100%;
    border-left: none;
    border-top: 1px solid $border;
    flex-direction: row;
    flex-wrap: wrap;
    padding: 0.75rem 1rem;
    justify-content: center;
  }

  .btn-action { width: auto; flex: 1; min-width: 100px; }
}
</style>