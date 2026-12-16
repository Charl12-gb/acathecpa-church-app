<template>
  <div class="cd" :class="inDashboard ? 'cd--dash' : 'pub-page'">
    <!-- Chargement -->
    <div v-if="loading" class="cd-state" role="status">
      <span class="cd-spinner" aria-hidden="true"></span>
      <p>Chargement de la formation…</p>
    </div>

    <!-- Formation inexistante, en brouillon ou retirée -->
    <div v-else-if="notFound" class="cd-state">
      <i class="bi bi-journal-x cd-state-icon" aria-hidden="true"></i>
      <component :is="tags.title" class="cd-state-title">Cette formation n'existe pas ou n'est plus disponible.</component>
      <p>Le lien est peut-être ancien, ou la formation a été retirée du catalogue.</p>
      <RouterLink to="/browse-courses" class="pub-btn pub-btn--gold">
        <i class="bi bi-grid" aria-hidden="true"></i> Voir le catalogue
      </RouterLink>
    </div>

    <!-- Erreur -->
    <div v-else-if="error" class="cd-state">
      <div class="pub-alert pub-alert--error" role="alert">
        <i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i>
        <span>{{ error }}</span>
      </div>
      <div class="cd-state-actions">
        <button type="button" class="pub-btn pub-btn--gold" @click="loadCourseDetailsAndProgress">
          <i class="bi bi-arrow-clockwise" aria-hidden="true"></i> Réessayer
        </button>
        <RouterLink to="/browse-courses" class="pub-btn pub-btn--outline">
          <i class="bi bi-arrow-left" aria-hidden="true"></i> Retour au catalogue
        </RouterLink>
      </div>
    </div>

    <template v-else-if="course">
      <!-- ═════ Bandeau ═════ -->
      <section class="pub-hero cd-hero">
        <div class="pub-wrap">
          <nav v-if="!inDashboard" class="pub-crumbs pub-rise" aria-label="Fil d'Ariane">
            <RouterLink to="/">Accueil</RouterLink>
            <i class="bi bi-chevron-right" aria-hidden="true"></i>
            <RouterLink to="/browse-courses">Formations</RouterLink>
            <i class="bi bi-chevron-right" aria-hidden="true"></i>
            <span class="cd-crumb-current" aria-current="page">{{ course.title }}</span>
          </nav>
          <RouterLink v-else :to="isEnrolled ? '/my-courses' : '/browse-courses'" class="cd-back pub-rise">
            <i class="bi bi-arrow-left" aria-hidden="true"></i>
            {{ isEnrolled ? 'Mes cours' : 'Catalogue' }}
          </RouterLink>

          <div class="cd-hero-grid" :class="{ 'cd-hero-grid--media': heroImage }">
            <div class="cd-hero-text">
              <div class="cd-badges pub-rise">
                <span v-if="course.category" class="pub-badge pub-badge--on-dark">{{ course.category }}</span>
                <span v-if="levelLabel" class="cd-badge-line"><i class="bi bi-bar-chart" aria-hidden="true"></i>{{ levelLabel }}</span>
                <span class="cd-badge-price" :class="{ 'cd-badge-price--free': isFreeCourse }">
                  {{ isFreeCourse ? 'Gratuit' : priceLabel || '—' }}
                </span>
              </div>
              <component :is="tags.title" class="pub-title cd-title pub-rise" style="animation-delay: 0.08s">
                {{ course.title }}
              </component>
              <p v-if="course.short_description" class="pub-lead cd-lead pub-rise" style="animation-delay: 0.16s">
                {{ course.short_description }}
              </p>
              <ul class="cd-facts pub-rise" style="animation-delay: 0.24s">
                <li class="cd-fact-teacher">
                  <img
                    v-if="instructorPhoto"
                    :src="instructorPhoto"
                    :alt="`Photo de ${course.instructor.name}`"
                    class="cd-fact-avatar cd-avatar-photo"
                    @error="photoBroken = true"
                  >
                  <span v-else class="cd-fact-avatar" aria-hidden="true">{{ instructorInitials }}</span>
                  {{ course.instructor.name }}
                </li>
                <li><i class="bi bi-collection" aria-hidden="true"></i>{{ plural(course.sections.length, 'section') }}</li>
                <li><i class="bi bi-journal-text" aria-hidden="true"></i>{{ plural(totalLessonsCount, 'leçon') }}</li>
                <li v-if="totalQuizCount"><i class="bi bi-patch-question" aria-hidden="true"></i>{{ totalQuizCount }} quiz</li>
                <li><i class="bi bi-award" aria-hidden="true"></i>Certificat à la clé</li>
              </ul>

              <!-- Progression (inscrit) -->
              <div v-if="isEnrolled" class="cd-hero-progress pub-rise" style="animation-delay: 0.32s">
                <div class="cd-hero-progress-head">
                  <span>Votre progression <span class="cd-hero-progress-badge" :class="progressBadgeClass">{{ progressLabel }}</span></span>
                  <strong>{{ percent(effectiveProgress) }}</strong>
                </div>
                <div
                  class="cd-hero-progress-bar"
                  role="progressbar"
                  :aria-valuenow="effectiveProgress"
                  aria-valuemin="0"
                  aria-valuemax="100"
                  aria-label="Progression dans la formation"
                >
                  <span :class="progressBarClass" :style="{ width: effectiveProgress + '%' }"></span>
                </div>
                <p>{{ lessonsDoneLabel }}</p>
              </div>
            </div>

            <div v-if="heroImage" class="cd-hero-media pub-rise" style="animation-delay: 0.2s">
              <img :src="heroImage" :alt="course.title" @error="heroBroken = true">
            </div>
          </div>
        </div>
      </section>

      <!-- ═════ Contenu ═════ -->
      <section class="cd-body">
        <div class="pub-wrap cd-layout">
          <div class="cd-main">
            <!-- Description -->
            <article v-if="course.description" v-reveal class="pub-card pub-card--pad cd-block">
              <component :is="tags.block" class="cd-h2">À propos de cette formation</component>
              <p class="cd-text">{{ course.description }}</p>
            </article>

            <!-- Objectifs et prérequis -->
            <article
              v-if="(course.objectives && course.objectives.length > 0) || (course.prerequisites && course.prerequisites.length > 0)"
              v-reveal
              class="pub-card pub-card--pad cd-block"
            >
              <div v-if="course.objectives && course.objectives.length > 0">
                <component :is="tags.block" class="cd-h2">Ce que vous apprendrez</component>
                <ul class="cd-checklist">
                  <li v-for="(objective, index) in course.objectives" :key="'obj-' + index">
                    <span class="cd-check" aria-hidden="true"><i class="bi bi-check-lg"></i></span>
                    <span>{{ objective }}</span>
                  </li>
                </ul>
              </div>

              <div
                v-if="course.objectives && course.objectives.length > 0 && course.prerequisites && course.prerequisites.length > 0"
                class="cd-divider"
              ></div>

              <div v-if="course.prerequisites && course.prerequisites.length > 0">
                <component :is="tags.block" class="cd-h2 cd-h2--sm">Prérequis</component>
                <ul class="cd-prereq">
                  <li v-for="(prerequisite, index) in course.prerequisites" :key="'pre-' + index">
                    <i class="bi bi-arrow-right-short" aria-hidden="true"></i>
                    <span>{{ prerequisite }}</span>
                  </li>
                </ul>
              </div>
            </article>

            <!-- Programme -->
            <div v-reveal class="cd-program">
              <div class="cd-program-head">
                <div>
                  <div class="pub-eyebrow"><span class="pub-eyebrow-dot"></span>Programme</div>
                  <component :is="tags.block" class="cd-h2 cd-h2--lg">Contenu de la formation</component>
                </div>
                <p class="cd-program-summary">{{ contentSummary }}</p>
              </div>

              <div class="cd-accordion">
                <div
                  v-for="(section, sectionIndex) in course.sections"
                  :key="section.id"
                  class="cd-section"
                  :class="{
                    'is-open': sectionIndex === activeSection,
                    'is-complete': isEnrolled && isSectionComplete(section),
                    'is-progress': isEnrolled && !isSectionComplete(section) && getCompletedLessonsCount(section) > 0,
                  }"
                >
                  <component :is="tags.sub" class="cd-section-heading">
                    <button
                      type="button"
                      class="cd-section-head"
                      :aria-expanded="sectionIndex === activeSection"
                      :aria-controls="`cd-section-${section.id}`"
                      @click="activeSection = activeSection === sectionIndex ? -1 : sectionIndex"
                    >
                      <span class="cd-section-num" :class="getSectionDotClass(section)" aria-hidden="true">
                        <i v-if="isEnrolled && isSectionComplete(section)" class="bi bi-check-lg"></i>
                        <template v-else>{{ String(sectionIndex + 1).padStart(2, '0') }}</template>
                      </span>
                      <span class="cd-section-text">
                        <span class="cd-section-label">Section {{ sectionIndex + 1 }}</span>
                        <span class="cd-section-name">{{ section.title }}</span>
                      </span>
                      <span class="cd-section-side">
                        <template v-if="isEnrolled">
                          <span class="cd-mini-bar" aria-hidden="true">
                            <span :class="getSectionBarClass(section)" :style="{ width: getSectionProgress(section) + '%' }"></span>
                          </span>
                          <span class="cd-section-count" :class="getSectionCountClass(section)">
                            {{ sectionDone(section) }}/{{ sectionTotal(section) }}
                          </span>
                        </template>
                        <span v-else class="cd-section-count">{{ sectionSummary(section) }}</span>
                        <i class="bi bi-chevron-down cd-chevron" aria-hidden="true"></i>
                      </span>
                    </button>
                  </component>

                  <ul v-show="sectionIndex === activeSection" :id="`cd-section-${section.id}`" class="cd-lessons" :class="{ 'has-actions': isEnrolled }">
                    <li v-for="lesson in section.lessons" :key="lesson.id" class="cd-lesson" :class="{ 'is-done': lesson.is_completed }">
                      <i
                        class="bi cd-lesson-icon"
                        :class="lesson.is_completed ? 'bi-check-circle-fill' : lessonIcon(lesson.type)"
                        aria-hidden="true"
                      ></i>
                      <span class="cd-lesson-info">
                        <span class="cd-lesson-title">{{ lesson.title }}</span>
                        <span v-if="lesson.duration" class="cd-lesson-meta"><i class="bi bi-clock" aria-hidden="true"></i> {{ lesson.duration }}</span>
                      </span>
                      <router-link v-if="isEnrolled" :to="`/lesson/${course.id}/${lesson.id}`" class="cd-lesson-action">
                        {{ lesson.is_completed ? 'Revoir' : 'Commencer' }}
                        <i class="bi bi-arrow-right" aria-hidden="true"></i>
                      </router-link>
                      <span v-else class="cd-lesson-lock" title="Réservé aux inscrits">
                        <i class="bi bi-lock" aria-hidden="true"></i><span class="visually-hidden">Réservé aux inscrits</span>
                      </span>
                    </li>
                    <li v-if="section.test?.id" class="cd-lesson cd-lesson--quiz" :class="{ 'is-done': isQuizPassed(section.test.id) }">
                      <i
                        class="bi cd-lesson-icon"
                        :class="isQuizPassed(section.test.id) ? 'bi-check-circle-fill' : 'bi-patch-question'"
                        aria-hidden="true"
                      ></i>
                      <span class="cd-lesson-info">
                        <span class="cd-lesson-title">{{ quizLabel(section.test.title) }}</span>
                        <span v-if="questionCount(section)" class="cd-lesson-meta">{{ plural(questionCount(section), 'question') }}</span>
                      </span>
                      <router-link v-if="isEnrolled" :to="`/lesson/${course.id}/section/${section.id}/quiz`" class="cd-lesson-action">
                        {{ isQuizPassed(section.test.id) ? 'Revoir' : 'Passer le quiz' }}
                        <i class="bi bi-arrow-right" aria-hidden="true"></i>
                      </router-link>
                      <span v-else class="cd-lesson-lock" title="Réservé aux inscrits">
                        <i class="bi bi-lock" aria-hidden="true"></i><span class="visually-hidden">Réservé aux inscrits</span>
                      </span>
                    </li>
                    <li v-if="!section.lessons.length && !section.test?.id" class="cd-lesson cd-lesson--empty">
                      Cette section ne contient pas encore de leçon.
                    </li>
                  </ul>
                </div>
              </div>
            </div>
          </div>

          <!-- ── Colonne de droite ── -->
          <div class="cd-side">
            <!-- Offre (non inscrit) -->
            <div v-if="!isEnrolled" class="pub-card cd-offer">
              <p class="cd-offer-label">{{ isFreeCourse ? 'Formation gratuite' : 'Prix de la formation' }}</p>
              <p class="cd-offer-price" :class="{ 'cd-offer-price--free': isFreeCourse }">
                {{ isFreeCourse ? 'Gratuit' : priceLabel }}
              </p>
              <ul class="cd-offer-list">
                <li><i class="bi bi-collection" aria-hidden="true"></i>{{ plural(course.sections.length, 'section') }}</li>
                <li><i class="bi bi-journal-text" aria-hidden="true"></i>{{ plural(totalLessonsCount, 'leçon') }}</li>
                <li v-if="totalQuizCount"><i class="bi bi-patch-question" aria-hidden="true"></i>{{ totalQuizCount }} quiz</li>
                <li><i class="bi bi-clock-history" aria-hidden="true"></i>À votre rythme, en ligne</li>
                <li><i class="bi bi-award" aria-hidden="true"></i>Certificat à la fin du cours</li>
              </ul>
              <p v-if="authStore.isAuthenticated && !canEnroll" class="cd-offer-reserved" role="note">
                <i class="bi bi-info-circle" aria-hidden="true"></i>
                L'inscription est réservée aux comptes étudiants.
              </p>
              <button v-else type="button" class="pub-btn pub-btn--gold pub-btn--block cd-offer-cta" @click="openEnrollModal">
                <i
                  class="bi"
                  :class="!authStore.isAuthenticated ? 'bi-box-arrow-in-right' : isFreeCourse ? 'bi-bookmark-plus' : 'bi-lock-fill'"
                  aria-hidden="true"
                ></i>
                <template v-if="!authStore.isAuthenticated">Se connecter pour s'inscrire</template>
                <template v-else>{{ isFreeCourse ? "S'inscrire à la formation" : "Payer et s'inscrire" }}</template>
              </button>
              <p v-if="!authStore.isAuthenticated" class="cd-offer-hint">
                Pas encore de compte ?
                <RouterLink :to="{ name: 'register', query: { redirect: route.fullPath } }">Créer un compte</RouterLink>
              </p>
              <p v-else-if="!isFreeCourse && canEnroll" class="cd-offer-hint">
                <i class="bi bi-shield-lock" aria-hidden="true"></i> Mobile Money ou carte bancaire, via FeexPay
              </p>
            </div>

            <!-- Progression (inscrit) -->
            <div v-else class="pub-card cd-progress-card">
              <component :is="tags.block" class="cd-side-title">Votre progression</component>
              <div class="cd-ring-wrap">
                <div class="cd-ring" :class="progressCircleClass" :style="{ '--progress': effectiveProgress }">
                  <div class="cd-ring-inner">
                    <span class="cd-ring-value" :class="progressTextClass">{{ percent(effectiveProgress) }}</span>
                    <span class="cd-ring-label">{{ progressLabel }}</span>
                  </div>
                </div>
              </div>

              <ul class="cd-summary">
                <li v-for="(section, idx) in course.sections" :key="'summary-' + section.id" class="cd-summary-row">
                  <i
                    class="bi"
                    :class="isSectionComplete(section) ? 'bi-check-circle-fill text-success' : (sectionDone(section) > 0 ? 'bi-circle-half text-warning' : 'bi-circle text-muted')"
                    aria-hidden="true"
                  ></i>
                  <span class="cd-summary-name">S{{ idx + 1 }} : {{ section.title }}</span>
                  <span class="cd-summary-badge" :class="isSectionComplete(section) ? 'done' : (sectionDone(section) > 0 ? 'wip' : '')">
                    {{ sectionDone(section) }}/{{ sectionTotal(section) }}
                  </span>
                </li>
              </ul>

              <div class="cd-side-actions">
                <button v-if="effectiveProgress < 100" type="button" class="pub-btn pub-btn--gold pub-btn--block" @click="continueLastLesson">
                  <i class="bi bi-play-fill" aria-hidden="true"></i> {{ hasStarted ? 'Continuer le cours' : 'Commencer le cours' }}
                </button>
                <button
                  v-else
                  type="button"
                  class="pub-btn pub-btn--teal pub-btn--block"
                  @click="reviewCourse"
                >
                  <i class="bi bi-arrow-repeat" aria-hidden="true"></i> Revoir le cours
                </button>
                <button
                  type="button"
                  class="pub-btn pub-btn--block cd-cert-btn"
                  :class="certificate?.certificate_url ? 'pub-btn--ink' : 'pub-btn--outline'"
                  :disabled="isCertificateButtonDisabled"
                  @click="handleGetCertificate"
                >
                  <span v-if="isCertificateLoading" class="spinner-border spinner-border-sm" role="status"></span>
                  <i v-else-if="certificate?.certificate_url" class="bi bi-award" aria-hidden="true"></i>
                  <i v-else-if="effectiveProgress >= 100" class="bi bi-patch-check" aria-hidden="true"></i>
                  <i v-else class="bi bi-lock" aria-hidden="true"></i>
                  {{ certificateButtonText }}
                </button>
              </div>
              <div v-if="certificateError" class="pub-alert pub-alert--info cd-cert-error" role="status">
                <i class="bi bi-info-circle-fill" aria-hidden="true"></i>
                <span>{{ certificateError }}</span>
              </div>

              <!-- Désinscription : formations gratuites, tant qu'aucun quiz n'a été passé -->
              <div v-if="canUnenroll" class="cd-unenroll">
                <button v-if="isFreeCourse && !quizAlreadyTaken" type="button" class="cd-unenroll-btn" :disabled="unenrolling" @click="confirmUnenroll">
                  <span v-if="unenrolling" class="spinner-border spinner-border-sm" role="status"></span>
                  <i v-else class="bi bi-box-arrow-left" aria-hidden="true"></i>
                  Se désinscrire
                </button>
                <p v-else-if="isFreeCourse" class="cd-unenroll-note">
                  Vous avez déjà passé un quiz de cette formation : la désinscription n'est plus possible.
                  <RouterLink to="/contact">Contactez l'académie</RouterLink> si besoin.
                </p>
                <p v-else class="cd-unenroll-note">
                  Pour vous désinscrire d'une formation payante,
                  <RouterLink to="/contact">contactez l'académie</RouterLink>.
                </p>
                <p v-if="unenrollError" class="cd-unenroll-error" role="alert">{{ unenrollError }}</p>
              </div>
            </div>

            <!-- Formateur -->
            <div v-if="course.instructor" class="pub-card cd-teacher instructor-card">
              <component :is="tags.block" class="cd-side-title">Votre formateur</component>
              <div class="cd-teacher-head">
                <img
                  v-if="instructorPhoto"
                  :src="instructorPhoto"
                  :alt="`Photo de ${course.instructor.name}`"
                  class="cd-teacher-avatar cd-avatar-photo"
                  @error="photoBroken = true"
                >
                <span v-else class="cd-teacher-avatar" aria-hidden="true">{{ instructorInitials }}</span>
                <div class="cd-teacher-id">
                  <p class="instructor-name">{{ course.instructor.name }}</p>
                  <p v-if="instructorProfile?.specialization" class="instructor-spec">{{ instructorProfile.specialization }}</p>
                </div>
              </div>
              <p v-if="instructorProfile?.bio" class="instructor-bio">{{ instructorProfile.bio }}</p>
              <ul v-if="instructorProfile?.skills?.length" class="instructor-skills">
                <li v-for="skill in instructorProfile.skills" :key="skill" class="pub-badge">{{ skill }}</li>
              </ul>
            </div>
          </div>
        </div>
      </section>

      <!-- ═══ Inscription à un cours gratuit ═══ -->
      <Teleport to="body">
        <div v-if="showEnrollModal" class="enroll-modal-backdrop" @click.self="closeEnrollModal">
          <div class="enroll-modal" role="dialog" aria-modal="true" aria-labelledby="cd-enroll-title">
            <button type="button" class="enroll-modal-close" aria-label="Fermer" @click="closeEnrollModal">
              <i class="bi bi-x-lg" aria-hidden="true"></i>
            </button>

            <div v-if="enrollSuccess" class="enroll-modal-body enroll-success-state">
              <div class="success-icon"><i class="bi bi-check-lg" aria-hidden="true"></i></div>
              <h2 id="cd-enroll-title" class="enroll-modal-title">Inscription réussie !</h2>
              <p>Vous êtes maintenant inscrit à <strong>{{ course.title }}</strong>.</p>
              <button type="button" class="pub-btn pub-btn--gold" @click="startCourse">
                <i class="bi bi-play-fill" aria-hidden="true"></i> Commencer le cours
              </button>
            </div>

            <template v-else>
              <div class="enroll-modal-header">
                <div class="enroll-modal-icon"><i class="bi bi-bookmark-check-fill" aria-hidden="true"></i></div>
                <h2 id="cd-enroll-title" class="enroll-modal-title">Confirmer l'inscription</h2>
                <p class="enroll-modal-subtitle">{{ course.title }}</p>
              </div>

              <div class="enroll-modal-body">
                <dl class="enroll-modal-details">
                  <div class="enroll-detail-row">
                    <dt class="detail-label"><i class="bi bi-person" aria-hidden="true"></i> Formateur</dt>
                    <dd class="detail-value">{{ course.instructor.name }}</dd>
                  </div>
                  <div class="enroll-detail-row">
                    <dt class="detail-label"><i class="bi bi-collection" aria-hidden="true"></i> Contenu</dt>
                    <dd class="detail-value">{{ contentSummary }}</dd>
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
                  <button type="button" class="pub-btn pub-btn--outline" :disabled="enrolling" @click="closeEnrollModal">
                    Annuler
                  </button>
                  <button type="button" class="pub-btn pub-btn--gold" :disabled="enrolling" @click="confirmEnroll">
                    <span v-if="enrolling" class="spinner-border spinner-border-sm" role="status"></span>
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
        @close="closePaymentModal"
        @paid="onPaid"
        @continue="startCourse"
      />
    </template>
  </div>
</template>

<script setup lang="ts">
import { percent } from '../../../services/ui/percent';
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import axios from 'axios'
import { useAuthStore } from '../../../stores/auth'
import { getCourseById, getMyCertificateForCourse, getMyCourseEnrollmentProgress, triggerStudentCertificateCheck, enrollInCourse } from '../../../services/api/course';
import { getEnrollmentRights, unenrollFromCourse } from '../../../services/api/enrollment';
import PaymentModal, { type PaymentTarget } from '../../../components/payment/PaymentModal.vue';
import { getApiErrorMessage } from '../../../services/api/errors';
import { resolveMediaUrl } from '../../../services/api/upload';
import { confirmAction, notifySuccess } from '../../../services/ui/feedback';
import { plural, pluralWord } from '../../../services/ui/plural';
import { firstStep, resumeStep, stepPath, lessonIcon, quizLabel } from '../../../services/course/steps';
import { vReveal } from '../../../directives/reveal';
import type { Course, CourseSection, EnrollmentProgress } from '../../../types/api';
import type { CertificateDisplay } from '../../../types/api';

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
// const courseStore = useCourseStore() // Remove if not used

// Même règle que App.vue : un visiteur voit la page dans le site public, un
// utilisateur connecté dans son tableau de bord (dont la barre du haut porte déjà le h1).
const inDashboard = computed(
  () => route.meta.layout === 'dashboard' || (route.meta.layout === 'auto' && authStore.isAuthenticated),
)
const tags = computed(() =>
  inDashboard.value ? { title: 'h2', block: 'h3', sub: 'h4' } : { title: 'h1', block: 'h2', sub: 'h3' })
const LEVEL_LABELS: Record<string, string> = { beginner: 'Débutant', intermediate: 'Intermédiaire', advanced: 'Avancé' }
const levelLabel = computed(() => {
  const level = course.value?.level
  return level ? LEVEL_LABELS[level] ?? level : ''
})
const instructorInitials = computed(() =>
  (course.value?.instructor?.name || '').split(' ').filter(Boolean).slice(0, 2).map(w => w[0]?.toUpperCase()).join(''))
// Photo du formateur (avatar_url, s'il en a une) ; sinon ses initiales.
const photoBroken = ref(false)
const instructorPhoto = computed(() => {
  const url = (course.value?.instructor as { avatar_url?: string | null } | undefined)?.avatar_url
  return url && !photoBroken.value ? resolveMediaUrl(url) : ''
})

// State
const course = ref<Course | null>(null)
const loading = ref(true)
const error = ref('')
const notFound = ref(false)
const activeSection = ref(0)
// Public part of the instructor's profile, sent with the course.
const instructorProfile = computed(() =>
  (course.value?.instructor as any)?.professor_profile as
    { specialization?: string; bio?: string | null; skills?: string[] } | null | undefined)
const certificate = ref<CertificateDisplay | null>(null);
const isCertificateLoading = ref(false);
const currentEnrollmentProgress = ref<EnrollmentProgress | null>(null);
const certificateEligibilityChecked = ref(false);
const certificateError = ref<string | null>(null);

// Enrollment state
const isEnrolled = ref(false);
const isQuizPassed = (testId: number) =>
  !!currentEnrollmentProgress.value?.test_attempts?.some(a => a.test_id === testId && a.passed);
const showEnrollModal = ref(false);
const showPaymentModal = ref(false);
const enrolling = ref(false);
const enrollError = ref<string | null>(null);
const enrollSuccess = ref(false);

// Droits de l'utilisateur connecté : un professeur n'a pas, par défaut, le droit de s'inscrire.
const canEnroll = ref(true);
const canUnenrollRight = ref(false);
const unenrolling = ref(false);
const unenrollError = ref<string | null>(null);
const canUnenroll = computed(() => isEnrolled.value && canUnenrollRight.value);

// Image du bandeau : celle du cours, sinon un fond uni (pas d'image « Cours » sous le titre).
const heroBroken = ref(false);
const heroImage = computed(() => (heroBroken.value ? '' : resolveMediaUrl(course.value?.image_url)));

const isFreeCourse = computed(() => !!course.value && (course.value.is_free || !course.value.price || course.value.price <= 0));
// Un quiz passé ou commencé : se désinscrire puis se réinscrire remettrait les tentatives
// à zéro, l'API refuse donc la désinscription (elle renvoie can_unenroll).
const quizAlreadyTaken = computed(() => {
    const p = currentEnrollmentProgress.value as
        (EnrollmentProgress & { can_unenroll?: boolean; quizzes_in_progress?: Record<string, unknown> }) | null;
    if (!p) return false;
    if (typeof p.can_unenroll === 'boolean') return !p.can_unenroll;
    return (p.test_attempts?.length ?? 0) > 0 || Object.keys(p.quizzes_in_progress ?? {}).length > 0;
});
const priceLabel = computed(() =>
  course.value?.price != null ? `${Math.round(course.value.price).toLocaleString('fr-FR')} XOF` : '');

const paymentTarget = computed<PaymentTarget | null>(() =>
  course.value
    ? {
        kind: 'course',
        id: course.value.id,
        title: course.value.title,
        price: course.value.price ?? 0,
        author: course.value.instructor?.name,
      }
    : null);

// Computed progress helpers
const effectiveProgress = computed(() => {
    return currentEnrollmentProgress.value?.progress_percentage ?? course.value?.progress ?? 0;
});

const totalLessonsCount = computed(() => {
    if (!course.value) return 0;
    return course.value.sections.reduce((acc, s) => acc + s.lessons.length, 0);
});

const totalQuizCount = computed(() => course.value?.sections.filter(s => s.test?.id).length ?? 0);

const contentSummary = computed(() => {
    if (!course.value) return '';
    const parts = [plural(course.value.sections.length, 'section'), plural(totalLessonsCount.value, 'leçon')];
    if (totalQuizCount.value) parts.push(`${totalQuizCount.value} quiz`);
    return parts.join(' · ');
});

// Une section compte ses leçons et, s'il y en a un, son quiz.
const sectionTotal = (section: CourseSection) => section.lessons.length + (section.test?.id ? 1 : 0);
const sectionDone = (section: CourseSection) =>
    getCompletedLessonsCount(section) + (section.test?.id && isQuizPassed(section.test.id) ? 1 : 0);
const sectionSummary = (section: CourseSection) => {
    const parts: string[] = [];
    if (section.lessons.length) parts.push(plural(section.lessons.length, 'leçon'));
    if (section.test?.id) parts.push('quiz');
    return parts.join(' + ') || 'vide';
};
const questionCount = (section: CourseSection) =>
    section.test?.question_count ?? section.test?.questions?.length ?? 0;

const completedLessonsTotal = computed(() => {
    if (!course.value) return 0;
    return course.value.sections.reduce((acc, s) => acc + getCompletedLessonsCount(s), 0);
});

// « 0 leçon terminée sur 5 », « 3 leçons terminées sur 5 »
const lessonsDoneLabel = computed(() => {
    const done = completedLessonsTotal.value;
    return `${plural(done, 'leçon')} ${pluralWord(done, 'terminée')} sur ${totalLessonsCount.value.toLocaleString('fr-FR')}`;
});

// L'étudiant a-t-il déjà avancé (leçon terminée ou quiz passé) ?
const hasStarted = computed(() =>
    !!currentEnrollmentProgress.value?.completed_lessons?.length
    || !!currentEnrollmentProgress.value?.test_attempts?.length);

const progressLabel = computed(() => {
    const p = effectiveProgress.value;
    if (p >= 100) return 'Terminé';
    if (p >= 75) return 'Bientôt fini';
    if (p >= 50) return 'Mi-parcours';
    if (p > 0) return 'En cours';
    return 'Non commencé';
});

const progressBadgeClass = computed(() => {
    const p = effectiveProgress.value;
    if (p >= 100) return 'bg-success';
    if (p >= 50) return 'bg-warning text-dark';
    if (p > 0) return 'bg-info';
    return 'bg-secondary';
});

const progressBarClass = computed(() => {
    const p = effectiveProgress.value;
    if (p >= 100) return 'bg-success';
    if (p >= 75) return 'bg-success';
    if (p >= 50) return 'bg-warning';
    if (p > 0) return 'bg-info';
    return 'bg-secondary';
});

const progressTextClass = computed(() => {
    const p = effectiveProgress.value;
    if (p >= 100) return 'text-success';
    if (p >= 50) return 'text-warning';
    if (p > 0) return 'text-info';
    return 'text-muted';
});

const progressCircleClass = computed(() => {
    const p = effectiveProgress.value;
    if (p >= 100) return 'circle-success';
    if (p >= 50) return 'circle-warning';
    if (p > 0) return 'circle-info';
    return 'circle-muted';
});

// Section helpers
const isSectionComplete = (section: CourseSection) => {
    return sectionTotal(section) > 0 && sectionDone(section) === sectionTotal(section);
};

const getSectionProgress = (section: CourseSection) => {
    if (sectionTotal(section) === 0) return 0;
    return Math.round((sectionDone(section) / sectionTotal(section)) * 100);
};

const getSectionDotClass = (section: CourseSection) => {
    if (!isEnrolled.value) return 'dot-muted';
    if (isSectionComplete(section)) return 'dot-success';
    if (sectionDone(section) > 0) return 'dot-warning';
    return 'dot-muted';
};

const getSectionBarClass = (section: CourseSection) => {
    if (isSectionComplete(section)) return 'bg-success';
    if (sectionDone(section) > 0) return 'bg-warning';
    return 'bg-secondary';
};

const getSectionCountClass = (section: CourseSection) => {
    if (isSectionComplete(section)) return 'text-success fw-semibold';
    if (sectionDone(section) > 0) return 'text-warning fw-semibold';
    return 'text-muted';
};

// Load course data
const loadCourseDetailsAndProgress = async () => {
    loading.value = true
    error.value = ''
    notFound.value = false
    heroBroken.value = false;
    photoBroken.value = false;
    certificate.value = null;
    currentEnrollmentProgress.value = null;
    certificateEligibilityChecked.value = false; // Reset on load
    certificateError.value = null; // Reset on load

    try {
        const courseIdParam = parseInt(route.params.id as string);
        if (isNaN(courseIdParam)) {
            notFound.value = true;
            loading.value = false;
            return;
        }
        if (authStore.isAuthenticated) void loadRights();

        // Fetch full course details from API
        const fetchedCourse = await getCourseById(courseIdParam);
        course.value = fetchedCourse;

        if (course.value && course.value.id) {
            // Fetch student-specific enrollment progress (a visitor has none)
            if (!authStore.isAuthenticated) {
                isEnrolled.value = false;
            } else try {
                currentEnrollmentProgress.value = await getMyCourseEnrollmentProgress(course.value.id);
                isEnrolled.value = true;
                if (currentEnrollmentProgress.value) {
                    // Update course.value.progress with the fresh progress_percentage
                    course.value.progress = currentEnrollmentProgress.value.progress_percentage;
                    // Update is_completed for all lessons in course.value
                    for (const section of course.value.sections) {
                        for (const lesson of section.lessons) {
                            lesson.is_completed = currentEnrollmentProgress.value.completed_lessons.includes(lesson.id);
                        }
                    }
                }
            } catch (enrollmentErr: any) {
                // 404 or 403 means user is not enrolled
                isEnrolled.value = false;
                console.warn('Not enrolled or failed to load progress:', enrollmentErr.message);
            }

            // Certificate logic based on (potentially updated) progress
            const finalProgress = currentEnrollmentProgress.value?.progress_percentage ?? course.value.progress ?? 0;
            if (finalProgress >= 100) {
                // Silently check for an existing certificate
                try {
                    const existingCert = await getMyCertificateForCourse(course.value.id);
                    if (existingCert) {
                        certificate.value = existingCert;
                        certificateEligibilityChecked.value = true; // Already earned
                    }
                } catch (certError: any) {
                    // Non-critical if this fails, user can click button to try issuing
                    if (certError.response && certError.response.status !== 404) {
                         console.warn('Failed to silently load existing certificate:', certError.message);
                    }
                }
            } else {
                certificate.value = null; // Ensure no cert if progress < 100
                certificateEligibilityChecked.value = false;
            }
            activeSection.value = findNextIncompleteSection();
        } else {
            notFound.value = true;
        }
    } catch (err: any) {
        // Formation inexistante, ou en brouillon pour qui n'y est pas inscrit.
        if (axios.isAxiosError(err) && err.response?.status === 404) notFound.value = true;
        else error.value = getApiErrorMessage(err, 'Impossible de charger ce cours. Vérifiez votre connexion et réessayez.');
    } finally {
        loading.value = false
    }
}

// Helper functions
// Ensure CourseSection and its lessons align with types from api.ts (using is_completed)
const getCompletedLessonsCount = (section: CourseSection) => {
    return section.lessons.filter(lesson => lesson.is_completed).length;
}

/** Section à ouvrir dans le programme : celle de la prochaine étape à faire. */
const findNextIncompleteSection = () => {
    if (!course.value) return 0;
    const step = resumeStep(course.value.sections, currentEnrollmentProgress.value);
    const index = step ? course.value.sections.findIndex(s => s.id === step.section.id) : -1;
    return index === -1 ? 0 : index;
}

// Actions
/** « Commencer / Continuer le cours » : première étape pas encore faite (quiz non réussi compris). */
const continueLastLesson = () => {
    if (!course.value) return;
    const step = resumeStep(course.value.sections, currentEnrollmentProgress.value);
    if (step) router.push(stepPath(course.value.id, step));
}

/** « Revoir le cours » : la toute première étape du cours. */
const reviewCourse = () => {
    if (!course.value) return;
    const step = firstStep(course.value.sections);
    if (step) router.push(stepPath(course.value.id, step));
}

const handleGetCertificate = async () => {
  certificateError.value = null;

  if (certificate.value?.certificate_url) {
    router.push({ name: 'certificates' });
    return;
  }

  if (effectiveProgress.value >= 100 && course.value?.id) {
    isCertificateLoading.value = true;
    try {
      // Délivre le certificat si toutes les conditions sont remplies.
      const result = await triggerStudentCertificateCheck(course.value.id);
      if (result && typeof result === 'object') {
        certificate.value = result;
        notifySuccess('Votre certificat est prêt.');
      } else {
        certificateError.value = "Les conditions pour obtenir le certificat ne sont pas encore remplies.";
      }
    } catch (err: any) {
      certificateError.value = getApiErrorMessage(err, "Le certificat n'a pas pu être délivré. Réessayez dans un instant.");
    } finally {
      certificateEligibilityChecked.value = true;
      isCertificateLoading.value = false;
    }
  } else {
    certificateError.value = "Terminez tout le cours (100\u00a0%) pour obtenir le certificat.";
  }
};

// Computed property for button text
const certificateButtonText = computed(() => {
  if (certificate.value?.certificate_url) return "Voir le certificat";
  if (effectiveProgress.value >= 100) {
    return certificateEligibilityChecked.value && certificateError.value ? "Réessayer" : "Obtenir mon certificat";
  }
  return "Certificat (cours terminé à 100\u00a0%)";
});

// Computed property for button disabled state
const isCertificateButtonDisabled = computed(() => {
  if (isCertificateLoading.value) return true;
  if (effectiveProgress.value < 100 && !certificate.value?.certificate_url) return true;
  return false;
});

const loadRights = async () => {
  try {
    const rights = await getEnrollmentRights();
    canEnroll.value = rights.can_enroll;
    canUnenrollRight.value = rights.can_unenroll;
  } catch {
    // Sans réponse, le bouton reste proposé : le serveur contrôle de toute façon.
    canEnroll.value = true;
    canUnenrollRight.value = false;
  }
};

/** Désinscription d'une formation gratuite, après confirmation. */
const confirmUnenroll = async () => {
  if (!course.value) return;
  const ok = await confirmAction({
    title: 'Se désinscrire de cette formation ?',
    text: 'Votre progression sera perdue : les leçons terminées. '
      + 'Vous pourrez vous réinscrire plus tard, mais il faudra tout recommencer.',
    confirmText: 'Me désinscrire',
    cancelText: 'Rester inscrit',
    danger: true,
  });
  if (!ok) return;
  unenrolling.value = true;
  unenrollError.value = null;
  try {
    await unenrollFromCourse(course.value.id);
    notifySuccess('Vous êtes désinscrit de cette formation.');
    isEnrolled.value = false;
    await loadCourseDetailsAndProgress();
  } catch (err) {
    unenrollError.value = getApiErrorMessage(err, "La désinscription n'a pas pu aboutir. Réessayez dans un instant.");
  } finally {
    unenrolling.value = false;
  }
};

// ── Enrollment actions ──────────────────────────
const openEnrollModal = () => {
  // A visitor signs in first, then comes back to this course.
  if (!authStore.isAuthenticated) {
    router.push({ name: 'login', query: { redirect: route.fullPath } });
    return;
  }
  enrollError.value = null;
  enrollSuccess.value = false;
  if (isFreeCourse.value) showEnrollModal.value = true;
  else showPaymentModal.value = true;
};

const closeEnrollModal = () => {
  showEnrollModal.value = false;
  if (enrollSuccess.value) loadCourseDetailsAndProgress();
};

// Le serveur inscrit l'étudiant dès que FeexPay a confirmé le paiement.
const paid = ref(false);
const onPaid = () => {
  paid.value = true;
  isEnrolled.value = true;
};
const closePaymentModal = () => {
  showPaymentModal.value = false;
  if (paid.value) {
    paid.value = false;
    loadCourseDetailsAndProgress();
  }
};

/** Juste après l'inscription : la première étape du cours (introduction de la section comprise). */
const startCourse = () => {
  showEnrollModal.value = false;
  showPaymentModal.value = false;
  const c = course.value;
  if (!c) return;
  const step = firstStep(c.sections);
  if (step) {
    router.push(stepPath(c.id, step));
    return;
  }
  loadCourseDetailsAndProgress();
};

const confirmEnroll = async () => {
  if (!course.value) return;
  enrolling.value = true;
  enrollError.value = null;
  try {
    await enrollInCourse(course.value.id);
    enrollSuccess.value = true;
    isEnrolled.value = true;
  } catch (err) {
    enrollError.value = getApiErrorMessage(err, "Erreur lors de l'inscription.");
  } finally {
    enrolling.value = false;
  }
};

// Load course on mount
onMounted(() => {
    loadCourseDetailsAndProgress();
})
</script>

<style scoped lang="scss">
@use '../../../styles/brand' as *;

/* ═════ États ═════ */
.cd-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 20px;
  min-height: 60vh;
  padding: 64px 24px;
  text-align: center;
  color: $muted;
  .pub-alert {
    max-width: 560px;
    text-align: left;
  }
}
.cd-state-icon {
  font-size: 48px;
  color: $teal;
}
.cd-state-title {
  max-width: 560px;
  margin: 0;
  font-family: $display;
  font-size: 24px;
  font-weight: 700;
  color: $ink;
}
.cd-state p {
  max-width: 480px;
  margin: 0;
}
.cd-state-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 12px;
}
.cd-spinner {
  width: 44px;
  height: 44px;
  border: 3px solid $line;
  border-top-color: $teal;
  border-radius: 50%;
  animation: cd-spin 0.8s linear infinite;
}
@keyframes cd-spin {
  to {
    transform: rotate(360deg);
  }
}

/* ═════ Bandeau ═════ */
.cd-hero {
  padding: 56px 0 72px;
}
.cd-crumb-current {
  max-width: 360px;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.cd-back {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 20px;
  font-size: 14px;
  font-weight: 600;
  color: rgba($cream, 0.82);
  text-decoration: none;
  &:hover {
    color: $gold;
  }
  &:focus-visible {
    outline: 3px solid $gold;
    outline-offset: 3px;
    border-radius: 6px;
  }
}
.cd-hero-grid {
  display: grid;
  gap: 48px;
  align-items: center;
}
.cd-hero-grid--media {
  grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr);
}
.cd-hero-text {
  min-width: 0;
}
.cd-badges {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.cd-badge-line {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 12px;
  border: 1px solid rgba($cream, 0.24);
  border-radius: 999px;
  font-size: 13px;
  font-weight: 600;
  color: rgba($cream, 0.86);
}
.cd-badge-price {
  padding: 6px 14px;
  border-radius: 999px;
  background: $gold;
  color: $ink;
  font-size: 13px;
  font-weight: 700;
}
.cd-badge-price--free {
  background: $teal-light;
  color: $night;
}
.cd-title {
  font-size: clamp(30px, 4.2vw, 54px);
  overflow-wrap: anywhere;
}
.cd-lead {
  font-size: 18px;
}
.cd-facts {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px 24px;
  margin: 28px 0 0;
  padding: 0;
  list-style: none;
  font-size: 15px;
  color: rgba($cream, 0.82);
  li {
    display: inline-flex;
    align-items: center;
    gap: 8px;
  }
  i {
    color: $gold;
  }
}
.cd-fact-teacher {
  font-weight: 600;
  color: $cream;
}
/* Photo du formateur : ronde et recadrée, à la place des initiales
   (img.… l'emporte sur l'arrondi carré de .cd-teacher-avatar, défini plus bas). */
img.cd-avatar-photo {
  display: inline-block;
  object-fit: cover;
  border-radius: 50%;
}
.cd-fact-avatar {
  display: inline-grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: $gold;
  color: $ink;
  font-family: $display;
  font-size: 13px;
  font-weight: 800;
}
.cd-hero-progress {
  max-width: 520px;
  margin-top: 28px;
  padding: 18px 20px;
  border: 1px solid rgba($cream, 0.14);
  border-radius: 18px;
  background: rgba($cream, 0.06);
  p {
    margin: 8px 0 0;
    font-size: 14px;
    color: rgba($cream, 0.7);
  }
}
.cd-hero-progress-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
  font-size: 15px;
  font-weight: 600;
  strong {
    font-family: $display;
    font-size: 24px;
    color: $gold;
  }
}
.cd-hero-progress-badge {
  margin-left: 6px;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 700;
  vertical-align: 2px;
}
.cd-hero-progress-bar {
  height: 8px;
  border-radius: 999px;
  background: rgba($cream, 0.14);
  overflow: hidden;
  span {
    display: block;
    height: 100%;
    border-radius: inherit;
    transition: width 0.6s $ease;
  }
}
.cd-hero-media {
  position: relative;
  aspect-ratio: 4 / 3;
  border-radius: 28px;
  overflow: hidden;
  background: $night-3;
  box-shadow: 0 40px 80px -40px rgba($deep, 0.9), 0 0 0 1px rgba($cream, 0.1);
  transform: rotate(1.5deg);
  img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
  &::after {
    content: '';
    position: absolute;
    inset: 0;
    background: linear-gradient(200deg, rgba($night, 0) 55%, rgba($night, 0.35) 100%);
  }
}

/* Couleurs d'état (classes calculées par le script), aux couleurs de la charte */
.bg-success {
  background-color: $teal-light !important;
  color: $night !important;
}
.bg-warning {
  background-color: $gold !important;
  color: $ink !important;
}
.bg-info {
  background-color: $teal-soft !important;
  color: $teal-ink !important;
}
.bg-secondary {
  background-color: rgba($cream, 0.24) !important;
  color: $cream !important;
}
.text-success {
  color: $teal-ink !important;
}
.text-warning {
  color: $brick !important;
}
.text-info {
  color: $teal-ink !important;
}
.text-muted {
  color: $muted !important;
}

/* ═════ Corps de page ═════ */
.cd-body {
  padding: 56px 0 96px;
}
.cd-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
  gap: 40px;
  align-items: start;
}
.cd-main {
  display: grid;
  gap: 24px;
  min-width: 0;
}
.cd-h2 {
  margin: 0 0 16px;
  font-family: $display;
  font-size: 24px;
  font-weight: 700;
  line-height: 1.2;
  letter-spacing: -0.02em;
  color: $ink;
}
.cd-h2--sm {
  font-size: 20px;
}
.cd-h2--lg {
  margin: 10px 0 0;
  font-size: clamp(26px, 2.6vw, 34px);
  font-weight: 800;
}
.cd-text {
  margin: 0;
  font-size: 17px;
  line-height: 1.75;
  color: #2c3834;
  white-space: pre-line;
}
.cd-checklist {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 240px), 1fr));
  gap: 14px 24px;
  margin: 0;
  padding: 0;
  list-style: none;
  li {
    display: flex;
    align-items: flex-start;
    gap: 12px;
    font-size: 16px;
    line-height: 1.5;
  }
}
.cd-check {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: $teal-soft;
  color: $teal;
  font-size: 14px;
}
.cd-divider {
  height: 1px;
  margin: 28px 0;
  background: $line;
}
.cd-prereq {
  display: grid;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
  li {
    display: flex;
    align-items: flex-start;
    gap: 8px;
    font-size: 16px;
    line-height: 1.5;
  }
  i {
    color: $brick;
    font-size: 22px;
    line-height: 1;
  }
}

/* Programme */
.cd-program {
  margin-top: 16px;
}
.cd-program-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px 24px;
  margin-bottom: 24px;
}
.cd-program-summary {
  margin: 0;
  padding: 8px 14px;
  border-radius: 999px;
  background: $sand;
  font-size: 14px;
  font-weight: 600;
  color: $muted;
}
.cd-accordion {
  display: grid;
  gap: 12px;
}
.cd-section {
  border: 1px solid $line;
  border-radius: 20px;
  background: #fff;
  overflow: hidden;
  transition: border-color 0.25s ease, box-shadow 0.25s ease;
  &.is-open {
    border-color: $field;
    box-shadow: 0 24px 48px -36px rgba($night, 0.45);
  }
}
.cd-section-heading {
  margin: 0;
  font: inherit;
}
.cd-section-head {
  display: flex;
  align-items: center;
  gap: 16px;
  width: 100%;
  padding: 18px 20px;
  border: 0;
  background: transparent;
  color: $ink;
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: background 0.2s ease;
  &:hover {
    background: rgba($sand, 0.6);
  }
  &:focus-visible {
    outline: 3px solid $teal;
    outline-offset: -3px;
    border-radius: 20px;
  }
}
.cd-section-num {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 44px;
  height: 44px;
  border-radius: 14px;
  background: $sand;
  color: $ink;
  font-family: $display;
  font-size: 16px;
  font-weight: 800;
  transition: background 0.25s ease, color 0.25s ease;
  &.dot-success {
    background: $teal;
    color: #fff;
    font-size: 20px;
  }
  &.dot-warning {
    background: $gold-soft;
    color: $ink;
    box-shadow: inset 0 0 0 2px $gold;
  }
}
.cd-section.is-open .cd-section-num.dot-muted {
  background: $ink;
  color: $cream;
}
.cd-section-text {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-width: 0;
}
.cd-section-label {
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: $teal;
}
.cd-section-name {
  margin-top: 2px;
  font-family: $display;
  font-size: 18px;
  font-weight: 700;
  line-height: 1.3;
  letter-spacing: -0.01em;
  overflow-wrap: anywhere;
}
.cd-section-side {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-shrink: 0;
}
.cd-mini-bar {
  width: 64px;
  height: 6px;
  border-radius: 999px;
  background: $sand;
  overflow: hidden;
  span {
    display: block;
    height: 100%;
    border-radius: inherit;
    transition: width 0.4s ease;
  }
  .bg-success {
    background-color: $teal !important;
  }
  .bg-secondary {
    background-color: $field !important;
  }
}
.cd-section-count {
  font-size: 14px;
  font-weight: 600;
  color: $muted;
  white-space: nowrap;
}
.cd-chevron {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: $sand;
  font-size: 13px;
  transition: transform 0.3s $ease, background 0.2s ease;
}
.cd-section.is-open .cd-chevron {
  transform: rotate(180deg);
  background: $gold;
}
.cd-lessons {
  margin: 0;
  padding: 4px 12px 12px;
  list-style: none;
  border-top: 1px solid $sand;
}
.cd-lesson {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 12px;
  border-radius: 14px;
  transition: background 0.2s ease;
  &:hover {
    background: $cream;
  }
  & + & {
    border-top: 1px dashed $line;
  }
  &.is-done {
    .cd-lesson-icon {
      color: $teal;
    }
    .cd-lesson-title {
      color: $muted;
    }
  }
}
.cd-lesson--empty {
  justify-content: center;
  font-size: 15px;
  color: $muted;
}
.cd-lesson-icon {
  flex-shrink: 0;
  font-size: 20px;
  color: $teal-light;
}
.cd-lesson--quiz .cd-lesson-icon {
  color: $brick;
}
.cd-lesson--quiz.is-done .cd-lesson-icon {
  color: $teal;
}
.cd-lesson-info {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-width: 0;
}
.cd-lesson-title {
  font-size: 16px;
  font-weight: 500;
  color: $ink;
  overflow-wrap: anywhere;
}
.cd-lesson-meta {
  margin-top: 2px;
  font-size: 13px;
  color: $muted;
}
.cd-lesson-action {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
  min-height: 38px;
  padding: 6px 14px;
  border: 1px solid $field;
  border-radius: 999px;
  background: #fff;
  color: $ink;
  font-size: 14px;
  font-weight: 600;
  text-decoration: none;
  transition: background 0.2s ease, border-color 0.2s ease, color 0.2s ease;
  &:hover {
    border-color: $ink;
    background: $ink;
    color: $cream;
  }
  &:focus-visible {
    outline: 3px solid $teal;
    outline-offset: 2px;
  }
}
.cd-lesson-lock {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: $sand;
  color: $muted;
  font-size: 14px;
}

/* ═════ Colonne de droite ═════ */
.cd-side {
  position: sticky;
  top: 96px;
  display: grid;
  gap: 20px;
}
.cd-side-title {
  margin: 0 0 18px;
  font-family: $display;
  font-size: 20px;
  font-weight: 700;
  letter-spacing: -0.01em;
  color: $ink;
}
.cd-offer {
  padding: 28px;
  border-top: 4px solid $gold;
  box-shadow: 0 40px 80px -48px rgba($night, 0.5);
}
.cd-offer-label {
  margin: 0;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: $teal;
}
.cd-offer-price {
  margin: 6px 0 0;
  font-family: $display;
  font-size: 40px;
  font-weight: 800;
  line-height: 1.1;
  letter-spacing: -0.02em;
  color: $ink;
}
.cd-offer-price--free {
  color: $teal;
}
.cd-offer-list {
  display: grid;
  gap: 12px;
  margin: 22px 0 24px;
  padding: 20px 0 0;
  border-top: 1px solid $sand;
  list-style: none;
  font-size: 15px;
  color: $ink;
  li {
    display: flex;
    align-items: center;
    gap: 10px;
  }
  i {
    color: $teal;
    font-size: 17px;
  }
}
.cd-offer-cta {
  min-height: 54px;
  padding-left: 16px;
  padding-right: 16px;
}
.cd-cert-btn {
  padding-left: 16px;
  padding-right: 16px;
  font-size: 14px;
}
.cd-offer-hint {
  margin: 14px 0 0;
  font-size: 14px;
  text-align: center;
  color: $muted;
  a {
    color: $teal-ink;
    font-weight: 600;
    text-decoration: underline;
    text-underline-offset: 3px;
    &:hover {
      color: $brick;
    }
  }
}

/* Progression */
.cd-progress-card {
  padding: 28px;
  border-top: 4px solid $teal;
}
.cd-ring-wrap {
  display: flex;
  justify-content: center;
  margin-bottom: 20px;
}
.cd-ring {
  display: grid;
  place-items: center;
  width: 148px;
  height: 148px;
  border-radius: 50%;
  background: conic-gradient($teal calc(var(--progress) * 1%), $sand 0);
}
.cd-ring.circle-warning {
  background: conic-gradient($gold calc(var(--progress) * 1%), $sand 0);
}
.cd-ring.circle-info {
  background: conic-gradient($teal-light calc(var(--progress) * 1%), $sand 0);
}
.cd-ring.circle-muted {
  background: conic-gradient($field calc(var(--progress) * 1%), $sand 0);
}
.cd-ring-inner {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  width: 120px;
  height: 120px;
  border-radius: 50%;
  background: #fff;
}
.cd-ring-value {
  font-family: $display;
  font-size: 32px;
  font-weight: 800;
  line-height: 1;
}
.cd-ring-label {
  margin-top: 4px;
  font-size: 13px;
  color: $muted;
}
.cd-summary {
  margin: 0 0 20px;
  padding: 0;
  list-style: none;
}
.cd-summary-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 0;
  font-size: 14px;
  &:not(:last-child) {
    border-bottom: 1px solid $sand;
  }
  > i {
    flex-shrink: 0;
  }
}
.cd-summary-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  color: $ink;
}
.cd-summary-badge {
  flex-shrink: 0;
  padding: 3px 10px;
  border-radius: 999px;
  background: $sand;
  color: $muted;
  font-size: 12px;
  font-weight: 700;
  &.done {
    background: $teal-soft;
    color: $teal-ink;
  }
  &.wip {
    background: $gold-soft;
    color: $ink;
  }
}
.cd-side-actions {
  display: grid;
  gap: 10px;
}
.cd-offer-reserved {
  display: flex;
  gap: 8px;
  margin: 0;
  padding: 12px 14px;
  border-radius: 12px;
  background: $teal-soft;
  color: $teal-ink;
  font-size: 14px;
  font-weight: 600;
}
.cd-unenroll {
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px solid $line;
  text-align: center;
}
.cd-unenroll-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border: 0;
  border-radius: 8px;
  background: none;
  color: $muted;
  font-size: 14px;
  font-weight: 600;
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
  &:hover:not(:disabled) {
    color: $brick;
  }
  &:disabled {
    opacity: 0.6;
    cursor: wait;
  }
}
.cd-unenroll-note,
.cd-unenroll-error {
  margin: 0;
  font-size: 13px;
  color: $muted;
  a {
    color: $teal-ink;
    font-weight: 600;
  }
}
.cd-unenroll-error {
  margin-top: 8px;
  color: $brick;
}
.cd-cert-error {
  margin-top: 14px;
  font-size: 14px;
}

/* Formateur */
.cd-teacher {
  padding: 28px;
}
.cd-teacher-head {
  display: flex;
  align-items: center;
  gap: 14px;
}
.cd-teacher-avatar {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 56px;
  height: 56px;
  border-radius: 18px;
  background: $night;
  color: $gold;
  font-family: $display;
  font-size: 20px;
  font-weight: 800;
}
.cd-teacher-id {
  min-width: 0;
}
.instructor-name {
  margin: 0;
  font-family: $display;
  font-size: 19px;
  font-weight: 700;
  color: $ink;
  overflow-wrap: anywhere;
}
.instructor-spec {
  margin: 2px 0 0;
  font-size: 14px;
  font-weight: 600;
  color: $teal-ink;
}
.instructor-bio {
  margin: 16px 0 0;
  font-size: 15px;
  line-height: 1.65;
  color: $muted;
  white-space: pre-line;
}
.instructor-skills {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 16px 0 0;
  padding: 0;
  list-style: none;
}

/* ═════ Dans le tableau de bord ═════ */
.cd--dash {
  color: $ink;
  .cd-hero {
    border-radius: 24px;
    padding: 36px 0 44px;
  }
  .pub-wrap {
    max-width: none;
    padding: 0;
  }
  .cd-hero > .pub-wrap {
    padding: 0 40px;
  }
  .cd-title {
    font-size: clamp(28px, 3vw, 44px);
  }
  .cd-body {
    padding: 32px 0 16px;
  }
  .cd-layout {
    grid-template-columns: minmax(0, 1fr) 340px;
    gap: 28px;
  }
  .cd-state {
    min-height: 50vh;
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

/* ═════ Tablette et téléphone ═════ */
@media (max-width: 1199.98px) {
  .cd--dash .cd-hero-grid--media {
    grid-template-columns: minmax(0, 1fr);
  }
  .cd--dash .cd-hero-media {
    display: none;
  }
}
@media (max-width: 991.98px) {
  .cd-hero-grid--media {
    grid-template-columns: minmax(0, 1fr);
    gap: 32px;
  }
  .cd-hero-media {
    max-width: 560px;
    aspect-ratio: 16 / 9;
    transform: none;
  }
  // Une seule colonne : l'offre (ou la progression) passe juste sous le bandeau,
  // le formateur après le programme.
  .cd-layout,
  .cd--dash .cd-layout {
    display: flex;
    flex-direction: column;
    align-items: stretch;
    gap: 24px;
  }
  .cd-main {
    order: 1;
  }
  .cd-side {
    display: contents;
  }
  .cd-offer,
  .cd-progress-card {
    order: 0;
  }
  // La carte de progression suit juste le bandeau : pas de doublon.
  .cd-hero-progress {
    display: none;
  }
  .cd-teacher {
    order: 2;
  }
}
@media (max-width: 575.98px) {
  .cd-hero {
    padding: 40px 0 52px;
  }
  .cd-lead {
    font-size: 17px;
  }
  .cd-facts {
    gap: 10px 18px;
    font-size: 14px;
  }
  .cd-body {
    padding: 32px 0 64px;
  }
  .cd-offer,
  .cd-progress-card,
  .cd-teacher {
    padding: 24px;
  }
  .cd-offer-price {
    font-size: 34px;
  }
  .cd-section-head {
    flex-wrap: wrap;
    gap: 12px 14px;
    padding: 16px;
  }
  .cd-section-num {
    width: 40px;
    height: 40px;
  }
  .cd-section-side {
    width: 100%;
    justify-content: flex-end;
    padding-left: 54px;
  }
  .cd-section-side .cd-section-count {
    margin-right: auto;
  }
  .cd-lessons {
    padding: 4px 6px 8px;
  }
  .cd-lesson {
    gap: 8px 10px;
    padding: 12px 10px;
  }
  /* Le bouton passe sous le titre : un long titre de quiz garde toute la largeur. */
  .cd-lessons.has-actions {
    .cd-lesson {
      flex-wrap: wrap;
    }
    .cd-lesson-info {
      flex-basis: calc(100% - 30px);
    }
  }
  .cd-lesson-action {
    margin-left: 30px;
    padding: 6px 12px;
  }
  .cd--dash {
    .cd-hero {
      padding: 28px 0 32px;
    }
    .cd-hero > .pub-wrap {
      padding: 0 22px;
    }
    .cd-body {
      padding-top: 24px;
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
  .cd-spinner {
    animation-duration: 2.5s;
  }
  .enroll-modal,
  .enroll-modal-backdrop {
    animation: none !important;
  }
  .cd-section,
  .cd-section-head,
  .cd-section-num,
  .cd-chevron,
  .cd-lesson,
  .cd-lesson-action,
  .cd-mini-bar span,
  .cd-hero-progress-bar span {
    transition: none !important;
  }
}
</style>
