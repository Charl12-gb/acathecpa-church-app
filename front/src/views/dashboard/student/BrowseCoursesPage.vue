<script setup lang="ts">
import { ref, computed, onMounted } from 'vue';
import { getAllCourses, getMyEnrolledCourses, enrollInCourse } from '../../../services/api/course';
import { getEnrollmentRights } from '../../../services/api/enrollment';
import { getCategories } from '../../../services/api/category';
import { getApiErrorMessage } from '../../../services/api/errors';
import { resolveMediaUrl } from '../../../services/api/upload';
import { imageOrPlaceholder, fallbackImage } from '../../../services/ui/media';
import type { Course } from '../../../types/api';
import { CourseStatus } from '../../../types/api';
import SearchableSelect from '../../../components/ui/SearchableSelect.vue';
import PaymentModal, { type PaymentTarget } from '../../../components/payment/PaymentModal.vue';
import { useRoute, useRouter } from 'vue-router';
import { useAuthStore } from '../../../stores/auth';
import { vReveal } from '../../../directives/reveal';

const ALL = 'Tous';

const route = useRoute();
const router = useRouter();
const authStore = useAuthStore();

// Même règle que App.vue : un visiteur voit la page dans le site public, un
// utilisateur connecté dans son tableau de bord (bandeau arrondi, sans marges en plus).
const inDashboard = computed(
  () => route.meta.layout === 'dashboard' || (route.meta.layout === 'auto' && authStore.isAuthenticated),
);

const courses = ref<Course[]>([]);
const activeCategoryNames = ref<Set<string> | null>(null);
const enrolledCourseIds = ref<Set<number>>(new Set());
const isLoading = ref(true); // shown from the first render, before the catalogue arrives
const error = ref<string | null>(null);

const LEVEL_LABELS: Record<string, string> = {
  beginner: 'Débutant',
  intermediate: 'Intermédiaire',
  advanced: 'Avancé',
};

// Tranches adaptées aux prix réels des cours (en XOF).
const PRICE_RANGES: Record<string, (price: number) => boolean> = {
  'under-5000': (p) => p < 5000,
  '5000-20000': (p) => p >= 5000 && p <= 20000,
  'over-20000': (p) => p > 20000,
};

const defaultFilters = () => ({ category: ALL, search: '', level: 'all', priceRange: 'all' });
const filters = ref(defaultFilters());

// Puces : les catégories actives (API) qui ont au moins un cours publié.
const categories = computed(() => {
  const used = new Set(courses.value.map((c) => c.category).filter((c): c is string => !!c));
  const names = [...used].filter((name) => !activeCategoryNames.value || activeCategoryNames.value.has(name));
  return [ALL, ...names.sort((a, b) => a.localeCompare(b, 'fr'))];
});

const fetchAllPublishedCourses = async () => {
  isLoading.value = true;
  error.value = null;
  try {
    courses.value = await getAllCourses({ status: 'published' as CourseStatus });
  } catch (err) {
    error.value = getApiErrorMessage(err, 'Erreur lors du chargement des cours.');
  } finally {
    isLoading.value = false;
  }
};

const fetchActiveCategories = async () => {
  try {
    const list = await getCategories();
    activeCategoryNames.value = new Set(list.filter((c) => c.is_active).map((c) => c.name));
  } catch {
    activeCategoryNames.value = null; // les puces viennent alors des cours seuls
  }
};

// Un compte sans droit d'inscription (professeur par défaut) ne voit pas les boutons « S'inscrire ».
const canEnroll = ref(true);
const fetchRights = async () => {
  if (!authStore.isAuthenticated) return;
  try {
    canEnroll.value = (await getEnrollmentRights()).can_enroll;
  } catch {
    canEnroll.value = true; // le serveur contrôle de toute façon
  }
};

const fetchMyEnrolledCourseIds = async () => {
  if (!authStore.isAuthenticated) return;
  try {
    const enrolledCourses = await getMyEnrolledCourses();
    enrolledCourseIds.value = new Set(enrolledCourses.map(course => course.id));
  } catch (err) {
    // Non blocking: if this fails, we still show the public course list.
    console.warn('Failed to fetch enrolled courses for filtering:', err);
  }
};

onMounted(() => {
  Promise.all([fetchAllPublishedCourses(), fetchActiveCategories(), fetchMyEnrolledCourseIds(), fetchRights()]);
});

const isFree = (course: Course) => !!course.is_free || !course.price || course.price <= 0;
const formatPrice = (price: number) => Math.round(price).toLocaleString('fr-FR');
const levelLabel = (level?: string | null) => (level ? LEVEL_LABELS[level] ?? level : '');
const priceText = (course: Course) => (isFree(course) ? 'Gratuit' : `${formatPrice(course.price as number)} XOF`);
const courseImage = (course: Course) => imageOrPlaceholder(resolveMediaUrl(course.image_url), 'course');
const onImageError = fallbackImage('course');
const hasActiveFilters = computed(() => {
  const f = filters.value;
  return f.category !== ALL || !!f.search.trim() || f.level !== 'all' || f.priceRange !== 'all';
});

// Recherche sans tenir compte des accents ni des majuscules (« evangile » trouve
// « Évangile »), dans les mêmes champs que l'API (?search=) : titre, résumé,
// description, catégorie et nom du formateur.
const fold = (value: string | null | undefined) =>
  (value ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[’‘]/g, "'").toLowerCase();
const matchesSearch = (course: Course, search: string) =>
  [course.title, course.short_description, course.description, course.category, course.instructor?.name]
    .some((field) => fold(field).includes(search));

const filteredCourses = computed(() => {
  const search = fold(filters.value.search.trim());
  return courses.value.filter(course => {
    // Hide courses where the student is already enrolled.
    if (enrolledCourseIds.value.has(course.id)) return false;
    if (filters.value.category !== ALL && course.category !== filters.value.category) return false;
    if (search && !matchesSearch(course, search)) return false;
    if (filters.value.level !== 'all' && course.level !== filters.value.level) return false;
    if (filters.value.priceRange === 'free') return isFree(course);
    if (filters.value.priceRange !== 'all') {
      if (isFree(course)) return false;
      const inRange = PRICE_RANGES[filters.value.priceRange];
      return !inRange || inRange(course.price as number);
    }
    return true;
  });
});

// ── Inscription (gratuit) et paiement (payant) ──────────────────────────
const enrollingCourseId = ref<number | null>(null);
const showEnrollModal = ref(false);
const showPaymentModal = ref(false);
const selectedCourse = ref<Course | null>(null);
const enrollSuccess = ref(false);
const enrollError = ref<string | null>(null);

const paymentTarget = computed<PaymentTarget | null>(() =>
  selectedCourse.value
    ? {
        kind: 'course',
        id: selectedCourse.value.id,
        title: selectedCourse.value.title,
        price: selectedCourse.value.price ?? 0,
        author: selectedCourse.value.instructor?.name,
      }
    : null);

const openEnrollModal = (course: Course) => {
  // A visitor signs in first, then comes back to the course page.
  if (!authStore.isAuthenticated) {
    router.push({ name: 'login', query: { redirect: `/course/${course.id}` } });
    return;
  }
  selectedCourse.value = course;
  enrollError.value = null;
  enrollSuccess.value = false;
  if (isFree(course)) showEnrollModal.value = true;
  else showPaymentModal.value = true;
};

const goToCourse = () => {
  showEnrollModal.value = false;
  showPaymentModal.value = false;
  if (selectedCourse.value) router.push(`/course/${selectedCourse.value.id}`);
};

const closeEnrollModal = () => {
  showEnrollModal.value = false;
  if (enrollSuccess.value) goToCourse();
};

// Le serveur inscrit l'étudiant dès que le paiement est confirmé par FeexPay.
const onPaid = () => {
  if (selectedCourse.value) enrolledCourseIds.value = new Set([...enrolledCourseIds.value, selectedCourse.value.id]);
};

const confirmEnroll = async () => {
  if (!selectedCourse.value) return;
  const courseToEnroll = selectedCourse.value;
  enrollingCourseId.value = courseToEnroll.id;
  enrollError.value = null;
  try {
    await enrollInCourse(courseToEnroll.id);
    enrollSuccess.value = true;
  } catch (err) {
    enrollError.value = getApiErrorMessage(err, "Erreur lors de l'inscription.");
  } finally {
    enrollingCourseId.value = null;
  }
};
</script>

<template>
  <div class="catalog" :class="inDashboard ? 'catalog--dash' : 'pub-page'">
    <!-- ═════ Bandeau ═════ -->
    <section class="pub-hero catalog-hero" :class="{ 'pub-hero--compact': inDashboard }">
      <div class="pub-wrap">
        <nav v-if="!inDashboard" class="pub-crumbs pub-rise" aria-label="Fil d'Ariane">
          <RouterLink to="/">Accueil</RouterLink>
          <i class="bi bi-chevron-right" aria-hidden="true"></i>
          <span aria-current="page">Formations</span>
        </nav>
        <div class="pub-eyebrow pub-rise"><span class="pub-eyebrow-dot"></span>Catalogue</div>
        <component :is="inDashboard ? 'h2' : 'h1'" class="pub-title catalog-title pub-rise" style="animation-delay: 0.08s">
          <template v-if="inDashboard">Trouvez votre prochaine formation</template>
          <template v-else>Toutes nos formations</template>
        </component>
        <p class="pub-lead pub-rise" style="animation-delay: 0.16s">
          Théologie, missiologie, leadership… Des parcours en ligne ancrés dans le contexte africain, gratuits ou
          payants, avec un certificat vérifiable à la clé.
        </p>

        <div class="catalog-search pub-rise" role="search" style="animation-delay: 0.24s">
          <label for="catalog-search-input" class="visually-hidden">Rechercher une formation</label>
          <div class="pub-search">
            <i class="bi bi-search" aria-hidden="true"></i>
            <input
              id="catalog-search-input"
              v-model="filters.search"
              type="search"
              class="pub-input"
              placeholder="Rechercher une formation…"
              autocomplete="off"
            >
            <button
              v-if="filters.search"
              type="button"
              class="catalog-search-clear"
              aria-label="Effacer la recherche"
              @click="filters.search = ''"
            >
              <i class="bi bi-x-lg" aria-hidden="true"></i>
            </button>
          </div>
        </div>

        <ul class="catalog-facts pub-rise" style="animation-delay: 0.32s">
          <li v-if="!isLoading && courses.length">
            <i class="bi bi-journal-bookmark" aria-hidden="true"></i>
            {{ courses.length }} formation{{ courses.length > 1 ? 's' : '' }}
          </li>
          <li><i class="bi bi-phone" aria-hidden="true"></i>Mobile Money ou carte</li>
          <li><i class="bi bi-patch-check" aria-hidden="true"></i>Certificat vérifiable</li>
        </ul>
      </div>
    </section>

    <!-- ═════ Filtres et résultats ═════ -->
    <section class="catalog-body">
      <div class="pub-wrap">
        <h2 v-if="!inDashboard" class="visually-hidden">Formations disponibles</h2>

        <div v-if="categories.length > 1" class="pub-chips pub-chips--scroll catalog-chips" role="group" aria-label="Filtrer par catégorie">
          <button
            v-for="cat in categories"
            :key="cat"
            type="button"
            class="pub-chip"
            :class="{ active: filters.category === cat }"
            :aria-pressed="filters.category === cat"
            @click="filters.category = cat"
          >
            {{ cat === ALL ? 'Toutes' : cat }}
          </button>
        </div>

        <div class="catalog-bar">
          <p class="catalog-count" aria-live="polite">
            <template v-if="!isLoading">
              <strong>{{ filteredCourses.length }}</strong>
              formation{{ filteredCourses.length > 1 ? 's' : '' }} trouvée{{ filteredCourses.length > 1 ? 's' : '' }}
            </template>
          </p>
          <div class="catalog-selects">
            <button v-if="hasActiveFilters" type="button" class="catalog-reset" @click="filters = defaultFilters()">
              <i class="bi bi-arrow-counterclockwise" aria-hidden="true"></i> Réinitialiser
            </button>
            <SearchableSelect
              v-model="filters.level"
              class="catalog-select"
              size="lg"
              :searchable="false"
              :options="[
                { value: 'all', label: 'Tous niveaux' },
                { value: 'beginner', label: 'Débutant' },
                { value: 'intermediate', label: 'Intermédiaire' },
                { value: 'advanced', label: 'Avancé' },
              ]"
            />
            <SearchableSelect
              v-model="filters.priceRange"
              class="catalog-select"
              size="lg"
              :searchable="false"
              :options="[
                { value: 'all', label: 'Tous prix' },
                { value: 'free', label: 'Gratuit' },
                { value: 'under-5000', label: '< 5 000 XOF' },
                { value: '5000-20000', label: '5 000 – 20 000 XOF' },
                { value: 'over-20000', label: '> 20 000 XOF' },
              ]"
            />
          </div>
        </div>

        <p v-if="authStore.isAuthenticated && !canEnroll" class="pub-alert pub-alert--info catalog-reserved" role="note">
          <i class="bi bi-info-circle-fill" aria-hidden="true"></i>
          <span>L'inscription est réservée aux comptes étudiants. Vous pouvez consulter le détail de chaque formation.</span>
        </p>

        <!-- Chargement : cartes fantômes -->
        <div v-if="isLoading" class="catalog-grid" role="status">
          <span class="visually-hidden">Chargement des formations…</span>
          <div v-for="n in 3" :key="n" class="pub-card catalog-skeleton" aria-hidden="true">
            <div class="catalog-skeleton-media"></div>
            <div class="catalog-skeleton-body">
              <span class="catalog-skeleton-line catalog-skeleton-line--short"></span>
              <span class="catalog-skeleton-line"></span>
              <span class="catalog-skeleton-line catalog-skeleton-line--mid"></span>
            </div>
          </div>
        </div>

        <!-- Erreur -->
        <div v-else-if="error" class="pub-alert pub-alert--error catalog-error" role="alert">
          <i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i>
          <span>{{ error }}</span>
          <button type="button" class="pub-btn pub-btn--sm pub-btn--outline" @click="fetchAllPublishedCourses">Réessayer</button>
        </div>

        <!-- Cartes des formations -->
        <div v-else-if="filteredCourses.length > 0" class="catalog-grid">
          <div
            v-for="(course, index) in filteredCourses"
            :key="course.id"
            v-reveal
            class="catalog-item"
            :style="{ transitionDelay: `${(index % 3) * 90}ms` }"
          >
            <article class="pub-card pub-lift catalog-card">
              <div class="pub-card-media">
                <img v-if="course.image_url" :src="courseImage(course)" alt="" loading="lazy" @error="onImageError">
                <span v-else class="catalog-card-noimg" aria-hidden="true"><i class="bi bi-journal-bookmark"></i></span>
              </div>
              <div class="catalog-card-body">
                <div class="catalog-card-top">
                  <span v-if="course.category" class="pub-badge">{{ course.category }}</span>
                  <span class="catalog-card-price" :class="{ 'catalog-card-price--free': isFree(course) }">{{ priceText(course) }}</span>
                </div>
                <h3 class="catalog-card-title">
                  <RouterLink :to="`/course/${course.id}`" class="catalog-card-link">{{ course.title }}</RouterLink>
                </h3>
                <p v-if="course.instructor?.name" class="catalog-card-author">Par {{ course.instructor.name }}</p>
                <p v-if="course.short_description || course.description" class="catalog-card-desc">
                  {{ course.short_description || course.description }}
                </p>
                <div class="catalog-card-spacer"></div>
                <div class="catalog-card-foot">
                  <p class="catalog-card-meta">
                    <template v-if="course.level">
                      <i class="bi bi-bar-chart" aria-hidden="true"></i>{{ levelLabel(course.level) }}
                      <span class="catalog-card-dot" aria-hidden="true">·</span>
                    </template>
                    <i class="bi bi-award" aria-hidden="true"></i>Certificat à la clé
                  </p>
                  <div class="catalog-card-actions">
                    <button
                      v-if="!authStore.isAuthenticated || canEnroll"
                      type="button"
                      class="pub-btn pub-btn--sm catalog-card-cta"
                      :class="isFree(course) ? 'pub-btn--teal' : 'pub-btn--ink'"
                      :disabled="enrollingCourseId === course.id"
                      @click="openEnrollModal(course)"
                    >
                      <span v-if="enrollingCourseId === course.id" class="spinner-border spinner-border-sm" role="status"></span>
                      <template v-else>
                        {{ authStore.isAuthenticated && !isFree(course) ? 'Payer' : "S'inscrire" }}
                      </template>
                    </button>
                    <span class="catalog-card-more" aria-hidden="true">Voir le détail <i class="bi bi-arrow-right"></i></span>
                  </div>
                </div>
              </div>
            </article>
          </div>
        </div>

        <!-- Aucun résultat -->
        <div v-else class="pub-empty catalog-empty">
          <i class="bi bi-binoculars" aria-hidden="true"></i>
          <h3 class="catalog-empty-title">Aucune formation trouvée</h3>
          <p>Aucun résultat ne correspond à vos critères. Essayez d'autres filtres.</p>
          <button type="button" class="pub-btn pub-btn--outline" @click="filters = defaultFilters()">
            <i class="bi bi-arrow-counterclockwise" aria-hidden="true"></i> Réinitialiser les filtres
          </button>
        </div>
      </div>
    </section>

    <!-- ═══ Inscription à un cours gratuit ═══ -->
    <Teleport to="body">
      <div v-if="showEnrollModal && selectedCourse" class="enroll-modal-backdrop" @click.self="closeEnrollModal">
        <div class="enroll-modal" role="dialog" aria-modal="true" aria-labelledby="enroll-modal-title">
          <button type="button" class="enroll-modal-close" aria-label="Fermer" @click="closeEnrollModal">
            <i class="bi bi-x-lg" aria-hidden="true"></i>
          </button>

          <div v-if="enrollSuccess" class="enroll-modal-body enroll-success-state">
            <div class="success-icon"><i class="bi bi-check-lg" aria-hidden="true"></i></div>
            <h2 id="enroll-modal-title" class="enroll-modal-title">Inscription réussie !</h2>
            <p>Vous êtes maintenant inscrit à <strong>{{ selectedCourse.title }}</strong>.</p>
            <button type="button" class="pub-btn pub-btn--gold" @click="goToCourse">
              Accéder au cours <i class="bi bi-arrow-right" aria-hidden="true"></i>
            </button>
          </div>

          <template v-else>
            <div class="enroll-modal-header">
              <div class="enroll-modal-icon"><i class="bi bi-bookmark-check-fill" aria-hidden="true"></i></div>
              <h2 id="enroll-modal-title" class="enroll-modal-title">Confirmer l'inscription</h2>
              <p class="enroll-modal-subtitle">{{ selectedCourse.title }}</p>
            </div>

            <div class="enroll-modal-body">
              <dl class="enroll-modal-details">
                <div class="enroll-detail-row">
                  <dt class="detail-label"><i class="bi bi-person" aria-hidden="true"></i> Formateur</dt>
                  <dd class="detail-value">{{ selectedCourse.instructor.name }}</dd>
                </div>
                <div v-if="selectedCourse.sections" class="enroll-detail-row">
                  <dt class="detail-label"><i class="bi bi-collection" aria-hidden="true"></i> Contenu</dt>
                  <dd class="detail-value">{{ selectedCourse.sections.length }} section{{ selectedCourse.sections.length > 1 ? 's' : '' }}</dd>
                </div>
                <div class="enroll-detail-row">
                  <dt class="detail-label"><i class="bi bi-tag" aria-hidden="true"></i> Prix</dt>
                  <dd class="detail-value detail-value--price">Gratuit</dd>
                </div>
              </dl>

              <div v-if="enrollError" class="pub-alert pub-alert--error enroll-error" role="alert">
                <i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i> {{ enrollError }}
              </div>

              <div class="enroll-modal-actions">
                <button type="button" class="pub-btn pub-btn--outline" :disabled="enrollingCourseId !== null" @click="closeEnrollModal">
                  Annuler
                </button>
                <button type="button" class="pub-btn pub-btn--gold" :disabled="enrollingCourseId !== null" @click="confirmEnroll">
                  <span v-if="enrollingCourseId !== null" class="spinner-border spinner-border-sm" role="status"></span>
                  <template v-else><i class="bi bi-check-lg" aria-hidden="true"></i> Confirmer</template>
                </button>
              </div>
            </div>
          </template>
        </div>
      </div>
    </Teleport>

    <!-- ═══ Paiement d'un cours payant ═══ -->
    <PaymentModal
      :open="showPaymentModal"
      :target="paymentTarget"
      @close="showPaymentModal = false"
      @paid="onPaid"
      @continue="goToCourse"
    />
  </div>
</template>

<style scoped lang="scss">
@use '../../../styles/brand' as *;

/* ═════ Bandeau ═════ */
.catalog-title {
  max-width: 760px;
}
.catalog-search {
  margin-top: 32px;
  max-width: 560px;
  .pub-search {
    max-width: none;
  }
  .pub-input {
    padding-right: 52px;
    box-shadow: 0 18px 40px -24px rgba($deep, 0.9);
    &::-webkit-search-cancel-button {
      appearance: none;
    }
  }
}
.catalog-search-clear {
  position: absolute;
  top: 50%;
  right: 10px;
  transform: translateY(-50%);
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border: 0;
  border-radius: 50%;
  background: $sand;
  color: $ink;
  font-size: 14px;
  cursor: pointer;
  &:hover {
    background: $line;
  }
  &:focus-visible {
    outline: 3px solid $teal;
    outline-offset: 2px;
  }
}
.catalog-facts {
  display: flex;
  flex-wrap: wrap;
  gap: 10px 24px;
  margin: 24px 0 0;
  padding: 0;
  list-style: none;
  font-size: 15px;
  color: rgba($cream, 0.78);
  li {
    display: inline-flex;
    align-items: center;
    gap: 8px;
  }
  i {
    color: $gold;
  }
}

/* ═════ Filtres ═════ */
.catalog-body {
  padding: 48px 0 96px;
}
.catalog-chips {
  margin-bottom: 20px;
}
.catalog-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding-bottom: 24px;
  margin-bottom: 32px;
  border-bottom: 1px solid $line;
}
.catalog-count {
  margin: 0;
  font-size: 16px;
  color: $muted;
  strong {
    font-family: $display;
    font-size: 22px;
    font-weight: 800;
    color: $ink;
  }
}
.catalog-selects {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.catalog-select {
  width: 200px;
  font-size: 15px;
  :deep(.ss-control) {
    min-height: 48px;
    padding: 10px 18px;
    border-color: $field;
    border-radius: 999px;
    color: $ink;
    font-weight: 600;
    &:hover {
      border-color: $ink;
    }
    &:focus,
    &:focus-visible {
      border-color: $teal;
      box-shadow: 0 0 0 4px rgba($teal, 0.16);
    }
  }
  :deep(.ss-caret) {
    color: $ink;
  }
  :deep(.ss-menu) {
    border-color: $line;
    border-radius: 16px;
    box-shadow: 0 24px 48px -24px rgba($night, 0.4);
  }
  :deep(.ss-option) {
    color: $ink;
  }
  :deep(.ss-option.ss-active) {
    background: $teal-soft;
    color: $teal-ink;
  }
  :deep(.ss-check) {
    color: $teal;
  }
}
.catalog-select.ss-open :deep(.ss-control) {
  border-color: $teal;
  box-shadow: 0 0 0 4px rgba($teal, 0.16);
}
.catalog-reset {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 44px;
  padding: 8px 14px;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: $brick;
  font: inherit;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
  &:hover {
    background: $brick-soft;
  }
  &:focus-visible {
    outline: 3px solid $teal;
    outline-offset: 2px;
  }
}

/* ═════ Cartes ═════ */
.catalog-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 300px), 1fr));
  gap: 28px;
}
.catalog-item {
  display: flex;
  min-width: 0;
}
.catalog-card {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow: hidden;
  &:focus-within {
    box-shadow: 0 0 0 3px $teal;
  }
}
.catalog-card-body {
  flex: 1;
  display: flex;
  flex-direction: column;
  padding: 24px;
}
.catalog-card-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.catalog-card-price {
  margin-left: auto;
  font-size: 15px;
  font-weight: 700;
  color: $brick;
  white-space: nowrap;
}
.catalog-card-price--free {
  color: $teal;
}
.catalog-card-title {
  margin: 16px 0 0;
  font-family: $display;
  font-size: 22px;
  font-weight: 700;
  line-height: 1.25;
  letter-spacing: -0.02em;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
// Le lien du titre couvre toute la carte ; le bouton reste au-dessus.
.catalog-card-link {
  color: $ink;
  text-decoration: none;
  &::after {
    content: '';
    position: absolute;
    inset: 0;
    z-index: 1;
  }
  &:hover {
    color: $ink;
  }
  &:focus-visible {
    outline: none;
  }
}
.catalog-card:hover .catalog-card-link {
  color: $teal-ink;
}
.catalog-card-author {
  margin: 8px 0 0;
  font-size: 15px;
  color: $muted;
}
.catalog-card-desc {
  margin: 12px 0 0;
  font-size: 15px;
  line-height: 1.6;
  color: $muted;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.catalog-card-spacer {
  flex: 1;
  min-height: 20px;
}
.catalog-card-foot {
  padding-top: 18px;
  border-top: 1px solid $sand;
}
.catalog-card-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 6px;
  margin: 0;
  font-size: 14px;
  color: $muted;
  i {
    color: $teal;
  }
}
.catalog-card-dot {
  margin: 0 4px;
}
.catalog-card-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 16px;
}
.catalog-card-cta {
  position: relative;
  z-index: 2;
  min-width: 112px;
}
.catalog-card-more {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 600;
  color: $brick;
  i {
    transition: transform 0.25s ease;
  }
}
.catalog-card:hover .catalog-card-more i {
  transform: translateX(4px);
}
// Formation sans image : tuile aux couleurs de la charte.
.catalog-card-noimg {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  background: radial-gradient(circle at 80% 10%, rgba($gold, 0.22), rgba($gold, 0) 45%),
    radial-gradient(circle at 15% 100%, rgba($teal, 0.55), rgba($teal, 0) 60%), $night;
  color: $gold;
  font-size: 52px;
}

/* Cartes fantômes pendant le chargement */
.catalog-skeleton {
  overflow: hidden;
}
.catalog-skeleton-media {
  aspect-ratio: 16 / 10;
  background: $sand;
}
.catalog-skeleton-body {
  display: grid;
  gap: 12px;
  padding: 24px;
}
.catalog-skeleton-line {
  display: block;
  height: 14px;
  border-radius: 999px;
  background: $sand;
}
.catalog-skeleton-line--short {
  width: 40%;
}
.catalog-skeleton-line--mid {
  width: 70%;
}
.catalog-skeleton-media,
.catalog-skeleton-line {
  background-image: linear-gradient(90deg, rgba(#fff, 0) 0%, rgba(#fff, 0.65) 50%, rgba(#fff, 0) 100%);
  background-size: 200% 100%;
  background-repeat: no-repeat;
  animation: catalog-shimmer 1.4s ease-in-out infinite;
}
@keyframes catalog-shimmer {
  from {
    background-position: 150% 0;
  }
  to {
    background-position: -50% 0;
  }
}

.catalog-reserved {
  margin: 0 0 20px;
  align-items: center;
}
.catalog-error {
  align-items: center;
  flex-wrap: wrap;
  span {
    flex: 1;
    min-width: 180px;
  }
}
.catalog-empty {
  border: 1px dashed $field;
  border-radius: 24px;
  background: #fff;
  p {
    max-width: 380px;
    margin: 8px auto 24px;
  }
}
.catalog-empty-title {
  margin: 0;
  font-family: $display;
  font-size: 24px;
  font-weight: 700;
  color: $ink;
}

/* ═════ Dans le tableau de bord ═════ */
.catalog--dash {
  color: $ink;
  .catalog-hero {
    border-radius: 24px;
    padding: 40px 0 44px;
  }
  .pub-wrap {
    max-width: none;
    padding: 0;
  }
  .catalog-hero > .pub-wrap {
    padding: 0 40px;
  }
  .catalog-title {
    font-size: clamp(28px, 3.2vw, 44px);
  }
  .pub-lead {
    font-size: 17px;
  }
  .catalog-body {
    padding: 32px 0 16px;
  }
}

/* ═════ Fenêtre d'inscription (cours gratuit) ═════ */
.enroll-modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1080;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  background: rgba($night, 0.62);
  backdrop-filter: blur(4px);
  animation: enroll-fade 0.2s ease;
}
.enroll-modal {
  position: relative;
  width: 100%;
  max-width: 460px;
  max-height: calc(100vh - 32px);
  overflow-y: auto;
  border-radius: 24px;
  background: $cream;
  color: $ink;
  box-shadow: 0 40px 80px -32px rgba($deep, 0.7);
  animation: enroll-rise 0.3s $ease;
}
.enroll-modal-close {
  position: absolute;
  top: 14px;
  right: 14px;
  z-index: 1;
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border: 0;
  border-radius: 50%;
  background: $sand;
  color: $ink;
  cursor: pointer;
  &:hover {
    background: $line;
  }
  &:focus-visible {
    outline: 3px solid $teal;
    outline-offset: 2px;
  }
}
.enroll-modal-header {
  padding: 36px 28px 8px;
  text-align: center;
}
.enroll-modal-icon,
.success-icon {
  display: inline-grid;
  place-items: center;
  width: 64px;
  height: 64px;
  margin-bottom: 16px;
  border-radius: 50%;
  background: $teal-soft;
  color: $teal;
  font-size: 26px;
}
.success-icon {
  background: $teal;
  color: #fff;
  font-size: 32px;
}
.enroll-modal-title {
  margin: 0;
  font-family: $display;
  font-size: 26px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: $ink;
}
.enroll-modal-subtitle {
  margin: 6px 0 0;
  color: $muted;
}
.enroll-modal-body {
  padding: 20px 28px 28px;
}
.enroll-modal-details {
  margin: 0 0 20px;
  border: 1px solid $line;
  border-radius: 16px;
  background: #fff;
}
.enroll-detail-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 16px;
  font-size: 15px;
  &:not(:last-child) {
    border-bottom: 1px solid $sand;
  }
}
.detail-label {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 400;
  color: $muted;
  i {
    color: $teal;
  }
}
.detail-value {
  margin: 0;
  font-weight: 600;
  text-align: right;
}
.detail-value--price {
  font-family: $display;
  font-size: 18px;
  font-weight: 800;
  color: $teal;
}
.enroll-error {
  margin-bottom: 16px;
}
.enroll-modal-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  .pub-btn {
    flex: 1 1 140px;
  }
}
.enroll-success-state {
  padding: 40px 28px 32px;
  text-align: center;
  p {
    margin: 10px 0 24px;
    color: $muted;
  }
}
@keyframes enroll-fade {
  from {
    opacity: 0;
  }
}
@keyframes enroll-rise {
  from {
    opacity: 0;
    transform: translateY(20px);
  }
}

/* ═════ Téléphone ═════ */
@media (max-width: 767.98px) {
  .catalog-bar {
    align-items: stretch;
  }
  .catalog-selects {
    width: 100%;
  }
  .catalog-select {
    flex: 1 1 140px;
    width: auto;
  }
  .catalog-reset {
    order: 3;
  }
}
@media (max-width: 575.98px) {
  .catalog-body {
    padding: 32px 0 64px;
  }
  .catalog-grid {
    gap: 20px;
  }
  .catalog-card-body {
    padding: 20px;
  }
  .catalog-facts {
    font-size: 14px;
    gap: 8px 18px;
  }
  .catalog--dash {
    .catalog-hero {
      padding: 28px 0 32px;
    }
    .catalog-hero > .pub-wrap {
      padding: 0 22px;
    }
    .catalog-body {
      padding-top: 24px;
    }
    .pub-chips--scroll {
      margin-right: 0;
      padding-right: 0;
    }
  }
  .enroll-modal-header {
    padding: 32px 20px 4px;
  }
  .enroll-modal-body {
    padding: 16px 20px 24px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .catalog-skeleton-media,
  .catalog-skeleton-line,
  .enroll-modal,
  .enroll-modal-backdrop {
    animation: none !important;
  }
  .catalog-item,
  .catalog-card-more i {
    transition: none !important;
  }
}
</style>
