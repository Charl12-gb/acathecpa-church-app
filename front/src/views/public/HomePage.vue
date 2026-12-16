<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { RouterLink } from 'vue-router'
import { getAllCourses } from '../../services/api/course'
import { getTeamMembers } from '../../services/api/team'
import { resolveMediaUrl } from '../../services/api/upload'
import { getPublicStats } from '../../services/api/auth'
import { imageOrPlaceholder, fallbackImage } from '../../services/ui/media'
import { useAuthStore } from '../../stores/auth'
import { PARTNERS, TESTIMONIALS } from '../../config'
import logoMark from '../../assets/logo-mark.png'
import { vReveal } from '../../directives/reveal'
import BioTooltip from '../../components/ui/BioTooltip.vue'
import type { Course, TeamMember } from '../../types/api'
import type { PublicStats } from '../../types/api/authTypes'

const authStore = useAuthStore()
const isAuthenticated = computed(() => authStore.isAuthenticated)

const reduceMotion =
  typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

// ─── Valeurs (bandeau défilant) ───
const VALUES = ['Éthique', 'Redevabilité', 'Inclusion', 'Croissance', 'Compassion', 'Foi', 'Communauté']
// Quatre copies : la piste glisse de la moitié de sa largeur, sans trou visible.
const marqueeItems = [...VALUES, ...VALUES, ...VALUES, ...VALUES]
const ORBIT_TEXT = 'THÉOLOGIE ✦ MISSIOLOGIE ✦ LEADERSHIP ✦ RECHERCHE ✦ CONTEXTE AFRICAIN ✦ SERVICE ✦'

// ─── Vision / Mission ───
const activeVM = ref<'vision' | 'mission'>('vision')

const priorities = [
  {
    icon: 'bi-book',
    title: 'Excellence académique',
    text: 'Des programmes de pointe en théologie et missiologie, pertinents au contexte, qui favorisent la rigueur académique et la pensée innovante.',
  },
  {
    icon: 'bi-search',
    title: 'Recherche et innovation',
    text: 'Une recherche en théologie et missiologie liée aux besoins du terrain, pour informer et enrichir en continu nos programmes de formation.',
  },
  {
    icon: 'bi-globe2',
    title: 'Contextualisation critique',
    text: 'Une approche qui prend en compte les réalités socioculturelles, religieuses et pratiques des communautés que nos étudiants servent.',
  },
]

const steps = [
  { icon: 'bi-person-plus', title: 'Créez votre compte', text: 'Inscription gratuite, confirmée par un simple lien envoyé par email.' },
  { icon: 'bi-grid', title: 'Choisissez une formation', text: 'Gratuite ou payante, réglée par Mobile Money ou carte bancaire.' },
  { icon: 'bi-play-circle', title: 'Apprenez à votre rythme', text: 'Leçons vidéo et texte, quiz corrigés et sessions en direct avec vos formateurs.' },
  { icon: 'bi-award', title: 'Obtenez votre certificat', text: 'Un certificat PDF, vérifiable en ligne grâce à son QR code.' },
]

// ─── Chiffres réels (API /stats) : un chiffre nul n'est pas affiché ───
const stats = ref<PublicStats | null>(null)
const statItems = computed(() => {
  const s = stats.value
  if (!s) return []
  return [
    { value: s.students, label: s.students > 1 ? 'étudiants inscrits' : 'étudiant inscrit' },
    { value: s.courses, label: s.courses > 1 ? 'formations publiées' : 'formation publiée' },
    { value: s.professors, label: s.professors > 1 ? 'formateurs' : 'formateur' },
    { value: s.certificates, label: s.certificates > 1 ? 'certificats délivrés' : 'certificat délivré' },
  ].filter(item => item.value > 0)
})
const formatNumber = (n: number) => n.toLocaleString('fr-FR')

// Les chiffres montent de 0 à leur valeur à l'arrivée sur la page.
const countProgress = ref(reduceMotion ? 1 : 0)
const countedValue = (n: number) => formatNumber(Math.round(n * countProgress.value))
let rafId = 0
const startCount = () => {
  if (reduceMotion) return
  const start = performance.now()
  const tick = (now: number) => {
    const t = Math.min(1, (now - start) / 1400)
    countProgress.value = 1 - Math.pow(1 - t, 3)
    if (t < 1) rafId = requestAnimationFrame(tick)
  }
  rafId = requestAnimationFrame(tick)
}

// ─── Formations : les plus récentes, filtrables par catégorie ───
const LEVEL_LABELS: Record<string, string> = {
  beginner: 'Débutant',
  intermediate: 'Intermédiaire',
  advanced: 'Avancé',
}
const courses = ref<Course[]>([])
const coursesLoaded = ref(false)
const activeCategory = ref('')
const categories = computed(() => {
  const counts = new Map<string, number>()
  for (const c of courses.value) {
    if (c.category) counts.set(c.category, (counts.get(c.category) ?? 0) + 1)
  }
  return [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 6).map(([name]) => name)
})
const visibleCourses = computed(() =>
  courses.value.filter(c => !activeCategory.value || c.category === activeCategory.value).slice(0, 3),
)
const isFree = (c: Course) => !!c.is_free || !c.price || Number(c.price) <= 0
const priceLabel = (c: Course) => (isFree(c) ? 'Gratuit' : `${formatNumber(Number(c.price))} XOF`)
const courseMeta = (c: Course) =>
  [c.level ? LEVEL_LABELS[c.level] ?? c.level : '', 'Certificat à la clé'].filter(Boolean).join(' · ')
const onCourseImageError = fallbackImage('course')

// ─── Équipe, témoignages, partenaires (masqués tant qu'ils sont vides) ───
const teamMembers = ref<TeamMember[]>([])
const initials = (name: string) =>
  (name || '').split(' ').filter(Boolean).slice(0, 2).map(w => w[0]?.toUpperCase()).join('')
const testimonials = TESTIMONIALS
const partners = PARTNERS

onMounted(async () => {
  getPublicStats()
    .then(data => {
      stats.value = data
      startCount()
    })
    .catch(() => {
      stats.value = null
    })

  getTeamMembers()
    .then(members => {
      teamMembers.value = members
    })
    .catch(() => {
      teamMembers.value = []
    })

  try {
    const list = await getAllCourses({ limit: 30, sortBy: 'created_at', sortOrder: 'desc' })
    courses.value = [...list].sort((a, b) => (b.created_at || '').localeCompare(a.created_at || ''))
  } catch {
    courses.value = []
  } finally {
    coursesLoaded.value = true
  }
})

onBeforeUnmount(() => {
  cancelAnimationFrame(rafId)
})
</script>

<template>
  <div class="home">
    <!-- ═════ HERO ═════ -->
    <section class="hero">
      <div class="hero-glow hero-glow--gold" aria-hidden="true"></div>
      <div class="hero-glow hero-glow--teal" aria-hidden="true"></div>

      <div class="wrap hero-grid">
        <div class="hero-text">
          <div class="hero-badge rise">
            <i class="bi bi-lightning-charge-fill flicker" aria-hidden="true"></i>
            Formation théologico-missionnaire
          </div>
          <h1 class="hero-title display rise" style="animation-delay: 0.12s">
            Former des leaders qui
            <span class="hero-highlight">transforment<svg aria-hidden="true" viewBox="0 0 400 24" preserveAspectRatio="none"><path d="M4 16 C 100 4, 300 4, 396 14" /></svg></span>
            l'Afrique.
          </h1>
          <p class="hero-lead rise" style="animation-delay: 0.24s">
            Académie de formation théologico-missionnaire innovante, conjuguant approche multidisciplinaire et
            ancrage contextuel africain pour une formation pertinente.
          </p>
          <div class="hero-actions rise" style="animation-delay: 0.36s">
            <template v-if="isAuthenticated">
              <RouterLink to="/dashboard" class="h-btn h-btn--gold">
                Accéder à mon espace <i class="bi bi-arrow-right arrow" aria-hidden="true"></i>
              </RouterLink>
              <RouterLink to="/browse-courses" class="h-btn h-btn--ghost">Voir les formations</RouterLink>
            </template>
            <template v-else>
              <RouterLink to="/browse-courses" class="h-btn h-btn--gold">
                Découvrir les formations <i class="bi bi-arrow-right arrow" aria-hidden="true"></i>
              </RouterLink>
              <RouterLink to="/register" class="h-btn h-btn--ghost">Créer mon compte</RouterLink>
            </template>
          </div>
          <ul class="hero-trust rise" style="animation-delay: 0.48s">
            <li><i class="bi bi-check-lg" aria-hidden="true"></i>Certificats vérifiables</li>
            <li><i class="bi bi-check-lg" aria-hidden="true"></i>Sessions en direct</li>
            <li><i class="bi bi-check-lg" aria-hidden="true"></i>Paiement Mobile Money</li>
          </ul>
        </div>

        <div class="hero-visual-col">
          <div class="hero-visual rise" style="animation-delay: 0.2s">
            <div class="halo" aria-hidden="true"></div>
            <div class="ring" aria-hidden="true"></div>
            <svg class="orbit" viewBox="0 0 400 400" aria-hidden="true">
              <defs>
                <path id="home-orbit" d="M200,200 m-176,0 a176,176 0 1,1 352,0 a176,176 0 1,1 -352,0" />
              </defs>
              <text><textPath href="#home-orbit">{{ ORBIT_TEXT }}</textPath></text>
            </svg>
            <img
              class="hero-logo"
              :src="logoMark"
              alt="Logo ACATHECPA : un globe montrant l'Afrique au-dessus d'un livre ouvert"
              width="720"
              height="480"
            />
            <div class="chip chip--quiz" aria-hidden="true">
              <span class="chip-icon chip-icon--teal"><i class="bi bi-ui-checks"></i></span>Quiz réussi
            </div>
            <div class="chip chip--cert" aria-hidden="true">
              <span class="chip-icon chip-icon--brick"><i class="bi bi-award"></i></span>Certificat vérifiable
            </div>
            <div class="chip chip--live" aria-hidden="true"><span class="live-dot"></span>Session en direct</div>
          </div>
        </div>
      </div>

      <div v-if="statItems.length" class="wrap hero-stats-wrap rise" style="animation-delay: 0.6s">
        <dl class="hero-stats">
          <div v-for="item in statItems" :key="item.label" class="hero-stat">
            <dt class="visually-hidden">{{ item.label }}</dt>
            <dd class="hero-stat-value display">
              <span aria-hidden="true">{{ countedValue(item.value) }}</span>
              <span class="visually-hidden">{{ formatNumber(item.value) }}</span>
            </dd>
            <dd class="hero-stat-label" aria-hidden="true">{{ item.label }}</dd>
          </div>
        </dl>
      </div>
    </section>

    <!-- ═════ VALEURS ═════ -->
    <p class="visually-hidden">Nos valeurs&nbsp;: {{ VALUES.join(', ') }}.</p>
    <div class="marquee" aria-hidden="true">
      <div class="marquee-track">
        <span v-for="(value, i) in marqueeItems" :key="i" class="marquee-item">
          <span class="display">{{ value }}</span>
          <svg viewBox="0 0 24 24"><path d="M12 2l2.6 7.4L22 12l-7.4 2.6L12 22l-2.6-7.4L2 12l7.4-2.6z" /></svg>
        </span>
      </div>
    </div>

    <!-- ═════ À PROPOS + VISION / MISSION ═════ -->
    <section class="section section--about">
      <div class="wrap about-grid">
        <div v-reveal class="about-text">
          <div class="eyebrow"><span class="eyebrow-dot"></span>À propos</div>
          <h2 class="section-title display">Une académie au service de l'Afrique</h2>
          <p class="section-lead">
            ACATHECPA conjugue approche multidisciplinaire et ancrage contextuel africain pour une formation
            pertinente. Notre engagement&nbsp;: préparer les leaders de demain avec des outils théologiques et
            missiologiques adaptés aux réalités du continent.
          </p>
          <ul class="about-points">
            <li><span class="check"><i class="bi bi-check-lg" aria-hidden="true"></i></span>Programmes contextualisés</li>
            <li><span class="check"><i class="bi bi-check-lg" aria-hidden="true"></i></span>Formateurs expérimentés</li>
            <li><span class="check"><i class="bi bi-check-lg" aria-hidden="true"></i></span>Approche multidisciplinaire</li>
            <li><span class="check"><i class="bi bi-check-lg" aria-hidden="true"></i></span>Ancrage africain</li>
          </ul>
        </div>

        <div v-reveal class="vm-card">
          <i class="bi bi-quote vm-quote" aria-hidden="true"></i>
          <div class="vm-tabs">
            <button
              type="button"
              class="vm-tab"
              :class="{ active: activeVM === 'vision' }"
              :aria-pressed="activeVM === 'vision'"
              @click="activeVM = 'vision'"
            >
              Vision
            </button>
            <button
              type="button"
              class="vm-tab"
              :class="{ active: activeVM === 'mission' }"
              :aria-pressed="activeVM === 'mission'"
              @click="activeVM = 'mission'"
            >
              Mission
            </button>
          </div>
          <div class="vm-body" aria-live="polite">
            <Transition name="vm" mode="out-in">
              <div v-if="activeVM === 'vision'" key="vision">
                <h3 class="vm-title display">Notre vision</h3>
                <p class="vm-text">
                  Devenir un centre d'excellence en formation et en recherche, intégrant théologie et missiologie
                  au contexte, pour former des leaders visionnaires, transformatifs et dévoués au service des
                  communautés locales et au développement durable de l'Afrique.
                </p>
              </div>
              <div v-else key="mission">
                <h3 class="vm-title display">Notre mission</h3>
                <p class="vm-text">
                  Développer et mettre en œuvre des programmes de formation et de recherche pour les vocations
                  ecclésiastiques et les ministères laïcs, afin de les équiper en théologie et missiologie
                  contextualisées et de les habiliter à exercer un leadership transformateur et servant.
                </p>
              </div>
            </Transition>
          </div>
        </div>
      </div>
    </section>

    <!-- ═════ PRIORITÉS STRATÉGIQUES ═════ -->
    <section class="section section--sand">
      <div class="wrap">
        <div v-reveal class="section-head section-head--center">
          <div class="eyebrow"><span class="eyebrow-dot"></span>Nos axes</div>
          <h2 class="section-title display">Trois priorités stratégiques</h2>
          <p class="section-lead">Les piliers qui guident notre démarche de formation et d'innovation.</p>
        </div>
        <div v-reveal class="cards-row">
          <article v-for="(p, i) in priorities" :key="p.title" class="priority-card lift">
            <div class="lift-bar"></div>
            <div class="priority-top">
              <span class="icon-box"><i class="bi" :class="p.icon" aria-hidden="true"></i></span>
              <span class="priority-num display" aria-hidden="true">{{ String(i + 1).padStart(2, '0') }}</span>
            </div>
            <h3 class="card-title display">{{ p.title }}</h3>
            <p class="card-text">{{ p.text }}</p>
          </article>
        </div>
      </div>
    </section>

    <!-- ═════ PARCOURS ═════ -->
    <section class="section section--dark steps-section">
      <div class="steps-glow" aria-hidden="true"></div>
      <div class="wrap">
        <div v-reveal class="section-head section-head--center">
          <div class="eyebrow eyebrow--gold"><span class="eyebrow-dot"></span>Comment ça marche</div>
          <h2 class="section-title display">De l'inscription au certificat</h2>
          <p class="section-lead">Un parcours simple, entièrement en ligne, à suivre à votre rythme.</p>
        </div>
        <ol v-reveal class="steps">
          <li class="steps-line" aria-hidden="true"></li>
          <li v-for="(step, i) in steps" :key="step.title" class="step">
            <div class="step-circle" :class="{ 'step-circle--last': i === steps.length - 1 }">
              <i class="bi" :class="step.icon" aria-hidden="true"></i>
            </div>
            <div class="step-num">Étape {{ i + 1 }}</div>
            <h3 class="step-title display">{{ step.title }}</h3>
            <p class="step-text">{{ step.text }}</p>
          </li>
        </ol>
      </div>
    </section>

    <!-- ═════ FORMATIONS ═════ -->
    <section class="section">
      <div class="wrap">
        <div v-reveal class="courses-head">
          <div>
            <div class="eyebrow"><span class="eyebrow-dot"></span>Catalogue</div>
            <h2 class="section-title display">Des formations ancrées dans le contexte africain</h2>
          </div>
          <RouterLink to="/browse-courses" class="h-btn h-btn--ink">
            Voir tout le catalogue <i class="bi bi-arrow-right arrow" aria-hidden="true"></i>
          </RouterLink>
        </div>

        <div v-if="categories.length > 1" class="cat-chips" role="group" aria-label="Filtrer par catégorie">
          <button
            type="button"
            class="cat-chip"
            :class="{ active: activeCategory === '' }"
            :aria-pressed="activeCategory === ''"
            @click="activeCategory = ''"
          >
            Toutes
          </button>
          <button
            v-for="cat in categories"
            :key="cat"
            type="button"
            class="cat-chip"
            :class="{ active: activeCategory === cat }"
            :aria-pressed="activeCategory === cat"
            @click="activeCategory = cat"
          >
            {{ cat }}
          </button>
        </div>

        <div v-if="visibleCourses.length" v-reveal class="cards-row cards-row--courses">
          <RouterLink v-for="course in visibleCourses" :key="course.id" :to="`/course/${course.id}`" class="course-card lift">
            <div class="course-thumb">
              <img
                :src="imageOrPlaceholder(resolveMediaUrl(course.image_url), 'course')"
                :alt="course.title"
                loading="lazy"
                @error="onCourseImageError"
              />
            </div>
            <div class="course-body">
              <div class="course-top">
                <span v-if="course.category" class="course-cat">{{ course.category }}</span>
                <span class="course-price" :class="{ 'course-price--free': isFree(course) }">{{ priceLabel(course) }}</span>
              </div>
              <h3 class="course-title display">{{ course.title }}</h3>
              <p v-if="course.instructor?.name" class="course-author">Par {{ course.instructor.name }}</p>
              <div class="course-spacer"></div>
              <div class="course-foot">
                <span>{{ courseMeta(course) }}</span>
                <i class="bi bi-arrow-right arrow" aria-hidden="true"></i>
              </div>
            </div>
          </RouterLink>
        </div>
        <p v-else-if="coursesLoaded" class="empty-note">
          <i class="bi bi-journal-bookmark" aria-hidden="true"></i>
          Aucune formation à afficher pour le moment.
        </p>
      </div>
    </section>

    <!-- ═════ LA PLATEFORME ═════ -->
    <section class="section section--sand">
      <div class="wrap">
        <div v-reveal class="section-head">
          <div class="eyebrow"><span class="eyebrow-dot"></span>La plateforme</div>
          <h2 class="section-title display">Tout pour apprendre, au même endroit</h2>
        </div>
        <div v-reveal class="bento">
          <div class="tile tile--live lift">
            <div class="tile-live-text">
              <i class="bi bi-camera-video tile-icon tile-icon--gold" aria-hidden="true"></i>
              <h3 class="tile-title display">Sessions en direct</h3>
              <p class="tile-text">
                Retrouvez vos formateurs en visioconférence, posez vos questions et soyez prévenu par email
                quand une session est programmée ou déplacée.
              </p>
            </div>
            <div class="live-mock" aria-hidden="true">
              <div class="live-badge"><span class="live-dot"></span>EN DIRECT</div>
              <div class="live-avatar"><i class="bi bi-person-fill"></i></div>
              <div class="live-eq">
                <span></span><span></span><span></span><span></span>
              </div>
              <div class="live-controls">
                <span><i class="bi bi-mic"></i></span>
                <span class="live-hangup"><i class="bi bi-x-lg"></i></span>
              </div>
            </div>
          </div>

          <div class="tile lift">
            <i class="bi bi-ui-checks tile-icon" aria-hidden="true"></i>
            <h3 class="tile-title display">Quiz avec correction</h3>
            <p class="tile-text">Chronomètre, plusieurs tentatives et correction détaillée une fois le quiz réussi.</p>
            <div class="quiz-mock" aria-hidden="true">
              <div class="quiz-mock-top"><span>Question 4 / 5</span><span class="quiz-timer">08:42</span></div>
              <div class="quiz-bar"><div></div></div>
              <div class="quiz-answer"><i class="bi bi-check-lg"></i>Bonne réponse</div>
            </div>
          </div>

          <div class="tile lift">
            <i class="bi bi-shield-check tile-icon tile-icon--brick" aria-hidden="true"></i>
            <h3 class="tile-title display">Certificat vérifiable</h3>
            <p class="tile-text">Un PDF officiel avec un QR code&nbsp;: n'importe qui peut en vérifier l'authenticité.</p>
            <div class="cert-mock" aria-hidden="true">
              <div class="cert-lines">
                <div class="cert-label">CERTIFICAT DE RÉUSSITE</div>
                <div class="cert-line"></div>
                <div class="cert-line cert-line--short"></div>
              </div>
              <svg class="cert-qr" viewBox="0 0 7 7" shape-rendering="crispEdges">
                <path
                  fill-rule="evenodd"
                  d="M0 0h3v3H0zM4 0h3v3H4zM0 4h3v3H0zM1 1h1v1H1zM5 1h1v1H5zM1 5h1v1H1zM4 4h1v1H4zM6 4h1v1H6zM5 5h1v1H5zM4 6h1v1H4zM6 6h1v1H6zM3 1h1v1H3zM3 3h1v1H3zM1 3h1v1H1z"
                />
              </svg>
              <div class="cert-shine"></div>
            </div>
            <RouterLink to="/certificates/verify" class="tile-link">
              Vérifier un certificat <i class="bi bi-arrow-right arrow" aria-hidden="true"></i>
            </RouterLink>
          </div>

          <div class="tile tile--teal lift">
            <i class="bi bi-headphones tile-icon tile-icon--white" aria-hidden="true"></i>
            <h3 class="tile-title display">Articles et podcasts</h3>
            <p class="tile-text">Des ressources pour nourrir votre réflexion entre deux leçons, dont des contenus premium.</p>
            <div class="eq-bars" aria-hidden="true">
              <span v-for="n in 10" :key="n" :style="{ animationDelay: `${(n * 137) % 600}ms` }"></span>
            </div>
            <div class="tile-links">
              <RouterLink to="/articles" class="tile-link tile-link--light">Lire les articles</RouterLink>
              <RouterLink to="/podcasts" class="tile-link tile-link--light">Écouter les podcasts</RouterLink>
            </div>
          </div>

          <div class="tile lift">
            <i class="bi bi-phone tile-icon" aria-hidden="true"></i>
            <h3 class="tile-title display">Paiement simple et sûr</h3>
            <p class="tile-text">Réglez vos formations par Mobile Money ou carte bancaire, en francs CFA, via FeexPay.</p>
            <div class="pay-chips" aria-hidden="true">
              <span class="pay-chip pay-chip--gold">Mobile Money</span>
              <span class="pay-chip pay-chip--teal">Carte bancaire</span>
              <span class="pay-chip pay-chip--brick">Inscription immédiate</span>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- ═════ ÉQUIPE ═════ -->
    <section v-if="teamMembers.length" class="section">
      <div class="wrap">
        <div v-reveal class="section-head section-head--center">
          <div class="eyebrow"><span class="eyebrow-dot"></span>Équipe</div>
          <h2 class="section-title display">Des personnes engagées pour votre formation</h2>
        </div>
        <div v-reveal class="cards-row cards-row--team">
          <!-- Biographie complète dans une infobulle : survol, focus au clavier ou toucher. -->
          <BioTooltip
            v-for="(member, i) in teamMembers"
            :key="member.id"
            tag="article"
            class="team-card lift"
            :text="member.bio"
            :title="member.name"
          >
            <div class="team-photo" :class="`team-photo--${i % 3}`">
              <img v-if="member.photo_url" :src="resolveMediaUrl(member.photo_url)" :alt="member.name" loading="lazy" />
              <span v-else aria-hidden="true">{{ initials(member.name) }}</span>
            </div>
            <h3 class="team-name display">{{ member.name }}</h3>
            <p class="team-role">{{ member.title }}</p>
            <div v-if="member.social_links" class="team-socials">
              <a v-if="member.social_links.linkedin" :href="member.social_links.linkedin" target="_blank" rel="noopener" :aria-label="`LinkedIn de ${member.name}`"><i class="bi bi-linkedin"></i></a>
              <a v-if="member.social_links.twitter" :href="member.social_links.twitter" target="_blank" rel="noopener" :aria-label="`X de ${member.name}`"><i class="bi bi-twitter-x"></i></a>
              <a v-if="member.social_links.facebook" :href="member.social_links.facebook" target="_blank" rel="noopener" :aria-label="`Facebook de ${member.name}`"><i class="bi bi-facebook"></i></a>
              <a v-if="member.social_links.email" :href="`mailto:${member.social_links.email}`" :aria-label="`Écrire à ${member.name}`"><i class="bi bi-envelope-fill"></i></a>
            </div>
            <p v-if="member.bio?.trim()" class="team-bio-hint">
              <i class="bi bi-info-circle" aria-hidden="true"></i>
              <span class="team-bio-hint-hover">Survolez la carte pour lire sa biographie</span>
              <span class="team-bio-hint-touch">Touchez la carte pour lire sa biographie</span>
            </p>
          </BioTooltip>
        </div>
      </div>
    </section>

    <!-- ═════ TÉMOIGNAGES (config.ts : TESTIMONIALS) ═════ -->
    <section v-if="testimonials.length" class="section section--sand">
      <div class="wrap">
        <div v-reveal class="section-head section-head--center">
          <div class="eyebrow"><span class="eyebrow-dot"></span>Témoignages</div>
          <h2 class="section-title display">Ce que disent nos étudiants</h2>
        </div>
        <div v-reveal class="testimonials">
          <figure v-for="t in testimonials" :key="t.name" class="testimonial">
            <i class="bi bi-quote testimonial-quote" aria-hidden="true"></i>
            <blockquote>« {{ t.content }} »</blockquote>
            <figcaption>
              <img v-if="t.avatar" :src="t.avatar" :alt="t.name" class="testimonial-avatar" />
              <span v-else class="testimonial-avatar testimonial-initials" aria-hidden="true">{{ initials(t.name) }}</span>
              <span>
                <strong>{{ t.name }}</strong>
                <span class="testimonial-role">{{ t.position }}</span>
              </span>
            </figcaption>
          </figure>
        </div>
      </div>
    </section>

    <!-- ═════ PARTENAIRES (config.ts : PARTNERS) ═════ -->
    <section v-if="partners.length" class="section section--partners">
      <div class="wrap">
        <div v-reveal class="section-head section-head--center">
          <div class="eyebrow"><span class="eyebrow-dot"></span>Réseau</div>
          <h2 class="section-title display">Nos partenaires</h2>
        </div>
      </div>
      <div class="partners">
        <div class="partners-track">
          <div v-for="n in 2" :key="n" class="partners-set" :aria-hidden="n > 1 ? 'true' : undefined">
            <component
              :is="partner.url ? 'a' : 'div'"
              v-for="partner in partners"
              :key="`${n}-${partner.name}`"
              class="partner"
              v-bind="partner.url ? { href: partner.url, target: '_blank', rel: 'noopener' } : {}"
              :tabindex="n > 1 ? -1 : undefined"
            >
              <img v-if="partner.logo" :src="partner.logo" :alt="partner.name" />
              <span v-else>{{ partner.name }}</span>
            </component>
          </div>
        </div>
      </div>
    </section>

    <!-- ═════ APPEL À L'ACTION ═════ -->
    <section class="section section--cta">
      <div v-reveal class="wrap">
        <div class="cta">
          <div class="cta-ring" aria-hidden="true"></div>
          <div class="cta-halo" aria-hidden="true"></div>
          <i class="bi bi-lightning-charge-fill cta-bolt cta-bolt--left" aria-hidden="true"></i>
          <i class="bi bi-lightning-charge-fill cta-bolt cta-bolt--right" aria-hidden="true"></i>
          <div class="cta-inner">
            <h2 class="cta-title display">Prêt à développer votre vocation&nbsp;?</h2>
            <p class="cta-text">
              Rejoignez ACATHECPA et commencez votre parcours pour devenir un leader transformateur au service de
              l'Église et de la société.
            </p>
            <div class="cta-actions">
              <RouterLink v-if="isAuthenticated" to="/dashboard" class="h-btn h-btn--gold">
                Accéder à mon espace <i class="bi bi-arrow-right arrow" aria-hidden="true"></i>
              </RouterLink>
              <RouterLink v-else to="/register" class="h-btn h-btn--gold">
                S'inscrire maintenant <i class="bi bi-arrow-right arrow" aria-hidden="true"></i>
              </RouterLink>
              <RouterLink to="/contact" class="h-btn h-btn--ghost">Nous contacter</RouterLink>
            </div>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped lang="scss">
$night: #0b231d;
$night-2: #0e2923;
$night-3: #10302a;
$teal: #1b7a78;
$teal-ink: #135b59;
$teal-soft: #dcebe8;
$teal-light: #5fb8a8;
$gold: #f4c542;
$brick: #c14428;
$cream: #fff8ee;
$sand: #f3eadb;
$ink: #13211d;
$muted: #4f5b57;
$line: #eadfcc;
$display: 'Bricolage Grotesque Variable', 'Bricolage Grotesque', Inter, system-ui, sans-serif;
$ease: cubic-bezier(0.2, 0.7, 0.2, 1);

/* ═════ Base ═════ */
.home {
  overflow: hidden;
  background: $cream;
  color: $ink;
}
.wrap {
  max-width: 1200px;
  margin: 0 auto;
  padding: 0 24px;
}
.display {
  font-family: $display;
  letter-spacing: -0.02em;
}
.section {
  padding: 104px 0;
}
.section--sand {
  background: $sand;
}
.section--dark {
  background: $night;
  color: $cream;
}
.eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: $teal;
}
.eyebrow-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: $brick;
}
.eyebrow--gold {
  color: $gold;
  .eyebrow-dot {
    background: $gold;
  }
}
.section-head {
  max-width: 680px;
}
.section-head--center {
  margin: 0 auto;
  text-align: center;
}
.section-title {
  margin: 16px 0 0;
  font-size: clamp(32px, 4vw, 54px);
  line-height: 1.05;
  font-weight: 800;
  color: inherit;
}
.section-lead {
  margin: 18px 0 0;
  font-size: 18px;
  line-height: 1.65;
  color: $muted;
}
.section--dark .section-lead {
  color: rgba($cream, 0.75);
}

/* Boutons */
.h-btn {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  min-height: 48px;
  padding: 14px 26px;
  border-radius: 999px;
  font-size: 16px;
  font-weight: 700;
  text-decoration: none;
  transition: transform 0.2s ease, box-shadow 0.2s ease, background 0.2s ease, color 0.2s ease;
  &:hover {
    transform: translateY(-2px);
  }
  &:focus-visible {
    outline: 3px solid $gold;
    outline-offset: 3px;
  }
}
.h-btn--gold {
  background: $gold;
  color: $ink;
  &:hover {
    color: $ink;
    box-shadow: 0 14px 28px -14px rgba($gold, 0.8);
  }
}
.h-btn--ghost {
  border: 1px solid rgba($cream, 0.32);
  color: $cream;
  font-weight: 600;
  &:hover {
    color: $gold;
    border-color: $gold;
  }
}
.h-btn--ink {
  background: $ink;
  color: $cream;
  font-weight: 600;
  &:hover {
    color: $cream;
    box-shadow: 0 14px 28px -14px rgba($ink, 0.6);
  }
}
.arrow {
  display: inline-block;
  transition: transform 0.25s ease;
}
.h-btn:hover .arrow,
.lift:hover .arrow,
.tile-link:hover .arrow {
  transform: translateX(5px);
}

/* Cartes qui se soulèvent au survol */
.lift {
  transition: transform 0.35s ease, box-shadow 0.35s ease;
  &:hover {
    transform: translateY(-6px);
    box-shadow: 0 28px 50px -26px rgba($night, 0.45);
  }
}
.lift-bar {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 5px;
  background: $gold;
  transform: scaleX(0);
  transform-origin: left;
  transition: transform 0.45s ease;
}
.lift:hover .lift-bar {
  transform: scaleX(1);
}

/* ═════ Animations ═════ */
@keyframes rise {
  from { opacity: 0; transform: translateY(28px); }
  to { opacity: 1; transform: none; }
}
@keyframes glow {
  0%, 100% { opacity: 0.55; transform: scale(1); }
  50% { opacity: 1; transform: scale(1.1); }
}
@keyframes spin {
  to { transform: rotate(360deg); }
}
@keyframes marquee {
  to { transform: translateX(-50%); }
}
@keyframes float {
  0%, 100% { transform: translateY(0); }
  50% { transform: translateY(-12px); }
}
@keyframes ping {
  0% { box-shadow: 0 0 0 0 rgba(239, 68, 68, 0.65); }
  100% { box-shadow: 0 0 0 12px rgba(239, 68, 68, 0); }
}
@keyframes eq {
  0%, 100% { transform: scaleY(0.25); }
  50% { transform: scaleY(1); }
}
@keyframes grow {
  from { width: 0; }
}
@keyframes draw {
  from { stroke-dashoffset: 420; }
  to { stroke-dashoffset: 0; }
}
@keyframes flicker {
  0%, 44%, 56%, 100% { opacity: 1; }
  50% { opacity: 0.3; }
}
@keyframes sweep {
  from { transform: translateX(-150%) skewX(-20deg); }
  to { transform: translateX(350%) skewX(-20deg); }
}
@keyframes dash {
  to { background-position: 40px 0; }
}
.rise {
  animation: rise 0.9s $ease both;
}
.flicker {
  animation: flicker 3.2s infinite;
}

/* ═════ HERO ═════ */
.hero {
  position: relative;
  overflow: hidden;
  background: $night;
  color: $cream;
}
.hero-glow {
  position: absolute;
  border-radius: 50%;
  pointer-events: none;
}
.hero-glow--gold {
  top: -220px;
  right: -180px;
  width: 760px;
  height: 760px;
  background: radial-gradient(circle, rgba($gold, 0.16), rgba($gold, 0) 65%);
}
.hero-glow--teal {
  bottom: -280px;
  left: -220px;
  width: 680px;
  height: 680px;
  background: radial-gradient(circle, rgba($teal, 0.38), rgba($teal, 0) 65%);
}
.hero-grid {
  position: relative;
  z-index: 1;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 48px;
  padding-top: 56px;
  padding-bottom: 56px;
}
.hero-text {
  flex: 1 1 500px;
  min-width: 0;
}
.hero-badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  border-radius: 999px;
  background: rgba($gold, 0.12);
  color: $gold;
  font-size: 14px;
  font-weight: 600;
}
.hero-title {
  margin: 24px 0 0;
  font-size: clamp(40px, 6vw, 78px);
  line-height: 1.02;
  font-weight: 800;
  color: $cream;
}
.hero-highlight {
  position: relative;
  display: inline-block;
  color: $gold;
  svg {
    position: absolute;
    left: 0;
    bottom: -12px;
    width: 100%;
    height: 16px;
    overflow: visible;
  }
  path {
    fill: none;
    stroke: $gold;
    stroke-width: 5;
    stroke-linecap: round;
    stroke-dasharray: 420;
    animation: draw 1.4s 0.9s ease-out both;
  }
}
.hero-lead {
  margin: 30px 0 0;
  max-width: 560px;
  font-size: 19px;
  line-height: 1.6;
  color: rgba($cream, 0.78);
}
.hero-actions {
  margin-top: 34px;
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
}
.hero-trust {
  list-style: none;
  margin: 34px 0 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 10px 24px;
  font-size: 15px;
  color: rgba($cream, 0.8);
  li {
    display: inline-flex;
    align-items: center;
    gap: 8px;
  }
  i {
    color: $teal-light;
    font-size: 18px;
  }
}
.hero-visual-col {
  flex: 1 1 380px;
  min-width: 0;
  display: flex;
  justify-content: center;
}
.hero-visual {
  position: relative;
  width: 100%;
  max-width: 470px;
  aspect-ratio: 1 / 1;
}
.halo {
  position: absolute;
  inset: 8%;
  border-radius: 50%;
  background: radial-gradient(circle, rgba($gold, 0.42), rgba($gold, 0) 68%);
  animation: glow 5s ease-in-out infinite;
}
.ring {
  position: absolute;
  inset: 2%;
  border-radius: 50%;
  border: 1px dashed rgba($gold, 0.35);
  animation: spin 70s linear infinite reverse;
}
.orbit {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  animation: spin 45s linear infinite;
  text {
    font: 600 12px Inter, system-ui, sans-serif;
    letter-spacing: 4px;
    fill: rgba($cream, 0.55);
  }
}
.hero-logo {
  position: absolute;
  top: 16%;
  left: 3%;
  width: 94%;
  height: 68%;
  object-fit: contain;
  filter: drop-shadow(0 0 28px rgba($teal-light, 0.35));
}
.chip {
  position: absolute;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border-radius: 14px;
  background: $cream;
  color: $ink;
  font-size: 14px;
  font-weight: 600;
  white-space: nowrap;
  box-shadow: 0 18px 34px -14px rgba(0, 0, 0, 0.55);
}
.chip--quiz {
  top: 12%;
  left: -2%;
  animation: float 6s ease-in-out infinite;
}
.chip--cert {
  bottom: 18%;
  right: -3%;
  animation: float 7s 1.2s ease-in-out infinite;
}
.chip--live {
  bottom: 3%;
  left: 12%;
  padding: 10px 16px;
  border-radius: 999px;
  background: $night-3;
  border: 1px solid rgba($cream, 0.16);
  color: $cream;
  animation: float 6.5s 0.6s ease-in-out infinite;
}
.chip-icon {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  border-radius: 8px;
  color: #fff;
  font-size: 15px;
}
.chip-icon--teal {
  background: $teal;
}
.chip-icon--brick {
  background: $brick;
}
.live-dot {
  flex-shrink: 0;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: #ef4444;
  animation: ping 1.6s infinite;
}
.hero-stats-wrap {
  position: relative;
  z-index: 1;
  padding-bottom: 72px;
}
.hero-stats {
  margin: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 1px;
  background: rgba($cream, 0.12);
  border: 1px solid rgba($cream, 0.12);
  border-radius: 22px;
  overflow: hidden;
}
.hero-stat {
  flex: 1 1 220px;
  padding: 24px 28px;
  background: $night-2;
  dd {
    margin: 0;
  }
}
.hero-stat-value {
  font-size: 40px;
  font-weight: 800;
  line-height: 1.1;
  color: $gold;
  font-variant-numeric: tabular-nums;
}
.hero-stat-label {
  margin-top: 4px !important;
  font-size: 15px;
  color: rgba($cream, 0.72);
}

/* ═════ Valeurs ═════ */
.marquee {
  position: relative;
  z-index: 2;
  margin: -16px -24px 0;
  padding: 18px 0;
  overflow: hidden;
  background: $gold;
  color: $ink;
  transform: rotate(-1.2deg);
}
.marquee-track {
  display: flex;
  align-items: center;
  gap: 28px;
  width: max-content;
  animation: marquee 32s linear infinite;
}
.marquee-item {
  display: inline-flex;
  align-items: center;
  gap: 28px;
  font-size: 24px;
  font-weight: 700;
  white-space: nowrap;
  svg {
    width: 18px;
    height: 18px;
    fill: $brick;
  }
}

/* ═════ À propos ═════ */
.section--about {
  padding-top: 112px;
  padding-bottom: 100px;
}
.about-grid {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 56px;
}
.about-text {
  flex: 1 1 460px;
  min-width: 0;
  .section-lead {
    margin-top: 22px;
    line-height: 1.7;
  }
}
.about-points {
  list-style: none;
  margin: 30px 0 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px 20px;
  font-size: 16px;
  font-weight: 600;
  li {
    display: flex;
    align-items: center;
    gap: 10px;
  }
}
.check {
  flex-shrink: 0;
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: $teal-soft;
  color: $teal;
}
.vm-card {
  flex: 1 1 440px;
  min-width: 0;
  position: relative;
  overflow: hidden;
  padding: 40px;
  border-radius: 28px;
  background: $night;
  color: $cream;
  box-shadow: 0 40px 80px -40px rgba($night, 0.6);
}
.vm-quote {
  position: absolute;
  top: -6px;
  right: 24px;
  font-size: 120px;
  line-height: 1;
  color: rgba($gold, 0.12);
}
.vm-tabs {
  position: relative;
  display: inline-flex;
  gap: 4px;
  padding: 5px;
  border-radius: 999px;
  background: rgba($cream, 0.08);
}
.vm-tab {
  min-height: 44px;
  padding: 10px 22px;
  border: 0;
  border-radius: 999px;
  background: transparent;
  color: rgba($cream, 0.78);
  font: inherit;
  font-size: 15px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.25s, color 0.25s;
  &:hover {
    color: $cream;
  }
  &.active {
    background: $gold;
    color: $ink;
  }
  &:focus-visible {
    outline: 3px solid $gold;
    outline-offset: 2px;
  }
}
.vm-body {
  position: relative;
  min-height: 250px;
  margin-top: 28px;
}
.vm-title {
  margin: 0;
  font-size: 28px;
  font-weight: 700;
  color: $gold;
}
.vm-text {
  margin: 14px 0 0;
  font-size: 18px;
  line-height: 1.7;
  color: rgba($cream, 0.85);
}
.vm-enter-active,
.vm-leave-active {
  transition: opacity 0.3s ease, transform 0.3s ease;
}
.vm-enter-from {
  opacity: 0;
  transform: translateY(14px);
}
.vm-leave-to {
  opacity: 0;
  transform: translateY(-8px);
}

/* ═════ Priorités ═════ */
.cards-row {
  margin-top: 56px;
  display: flex;
  flex-wrap: wrap;
  gap: 24px;
}
.priority-card {
  flex: 1 1 300px;
  min-width: 0;
  position: relative;
  overflow: hidden;
  padding: 36px 32px;
  border-radius: 24px;
  background: #fff;
}
.priority-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.icon-box {
  display: grid;
  place-items: center;
  width: 56px;
  height: 56px;
  border-radius: 16px;
  background: $teal-soft;
  color: $teal;
  font-size: 24px;
}
.priority-num {
  font-size: 64px;
  font-weight: 800;
  line-height: 1;
  color: transparent;
  -webkit-text-stroke: 1.5px $teal;
}
.card-title {
  margin: 28px 0 0;
  font-size: 24px;
  font-weight: 700;
  line-height: 1.2;
}
.card-text {
  margin: 12px 0 0;
  font-size: 16px;
  line-height: 1.65;
  color: $muted;
}

/* ═════ Parcours ═════ */
.steps-section {
  position: relative;
  overflow: hidden;
}
.steps-glow {
  position: absolute;
  top: -200px;
  left: 50%;
  width: 900px;
  height: 500px;
  margin-left: -450px;
  border-radius: 50%;
  background: radial-gradient(ellipse, rgba($teal, 0.35), rgba($teal, 0) 70%);
  pointer-events: none;
}
.steps-section .wrap {
  position: relative;
}
.steps {
  position: relative;
  list-style: none;
  margin: 64px 0 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 32px 24px;
}
.steps-line {
  position: absolute;
  top: 36px;
  left: 12%;
  right: 12%;
  height: 2px;
  background: repeating-linear-gradient(90deg, rgba($gold, 0.6) 0 10px, transparent 10px 20px);
  animation: dash 1.2s linear infinite;
}
.step {
  position: relative;
  flex: 1 1 240px;
  min-width: 0;
  text-align: center;
}
.step-circle {
  margin: 0 auto;
  display: grid;
  place-items: center;
  width: 72px;
  height: 72px;
  border-radius: 50%;
  background: $night-3;
  border: 1.5px solid $gold;
  color: $gold;
  font-size: 28px;
}
.step-circle--last {
  background: $gold;
  color: $ink;
}
.step-num {
  margin-top: 22px;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: $teal-light;
}
.step-title {
  margin: 8px 0 0;
  font-size: 22px;
  font-weight: 700;
  color: $cream;
}
.step-text {
  margin: 10px auto 0;
  max-width: 260px;
  font-size: 15px;
  line-height: 1.6;
  color: rgba($cream, 0.72);
}

/* ═════ Formations ═════ */
.courses-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  > div {
    max-width: 640px;
  }
}
.cat-chips {
  margin-top: 32px;
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
.cat-chip {
  flex-shrink: 0;
}
.cat-chip {
  min-height: 44px;
  padding: 10px 18px;
  border: 1px solid #e2d6c2;
  border-radius: 999px;
  background: #fff;
  color: $ink;
  font: inherit;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.25s, color 0.25s, border-color 0.25s;
  &:hover {
    border-color: $ink;
  }
  &.active {
    background: $ink;
    border-color: $ink;
    color: $cream;
  }
  &:focus-visible {
    outline: 3px solid $teal;
    outline-offset: 2px;
  }
}
.cards-row--courses {
  margin-top: 36px;
}
.course-card {
  flex: 1 1 320px;
  max-width: 560px;
  min-width: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border-radius: 24px;
  background: #fff;
  border: 1px solid $line;
  color: $ink;
  text-decoration: none;
  &:hover {
    color: $ink;
  }
  &:focus-visible {
    outline: 3px solid $teal;
    outline-offset: 3px;
  }
}
.course-thumb {
  aspect-ratio: 16 / 10;
  overflow: hidden;
  background: $teal-soft;
  img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    transition: transform 0.6s ease;
  }
}
.course-card:hover .course-thumb img {
  transform: scale(1.05);
}
.course-body {
  flex: 1;
  display: flex;
  flex-direction: column;
  padding: 24px;
}
.course-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.course-cat {
  padding: 6px 12px;
  border-radius: 999px;
  background: $teal-soft;
  color: $teal-ink;
  font-size: 13px;
  font-weight: 600;
}
.course-price {
  font-size: 15px;
  font-weight: 700;
  color: $brick;
}
.course-price--free {
  color: $teal;
}
.course-title {
  margin: 16px 0 0;
  font-size: 22px;
  font-weight: 700;
  line-height: 1.25;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.course-author {
  margin: 8px 0 0;
  font-size: 15px;
  color: $muted;
}
.course-spacer {
  flex: 1;
  min-height: 20px;
}
.course-foot {
  padding-top: 20px;
  border-top: 1px solid #f0e7d8;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  font-size: 14px;
  color: $muted;
  i {
    color: $brick;
    font-size: 18px;
  }
}
.empty-note {
  margin: 36px 0 0;
  display: flex;
  align-items: center;
  gap: 10px;
  color: $muted;
  font-size: 16px;
}

/* ═════ La plateforme ═════ */
.bento {
  margin-top: 48px;
  display: flex;
  flex-wrap: wrap;
  gap: 20px;
}
.tile {
  flex: 1 1 300px;
  min-width: 0;
  display: flex;
  flex-direction: column;
  padding: 32px;
  border-radius: 28px;
  background: #fff;
}
.tile--live {
  flex: 2 1 560px;
  flex-direction: row;
  flex-wrap: wrap;
  gap: 28px;
  background: $night;
  color: $cream;
  .tile-text {
    color: rgba($cream, 0.75);
    font-size: 16px;
  }
}
.tile--teal {
  background: $teal;
  color: #fff;
  .tile-text {
    color: rgba(#fff, 0.88);
  }
}
.tile-live-text {
  flex: 1 1 220px;
  min-width: 0;
}
.tile-icon {
  font-size: 30px;
  line-height: 1;
  color: $teal;
}
.tile-icon--gold {
  color: $gold;
}
.tile-icon--brick {
  color: $brick;
}
.tile-icon--white {
  color: #fff;
}
.tile-title {
  margin: 18px 0 0;
  font-size: 24px;
  font-weight: 700;
  color: inherit;
}
.tile-text {
  margin: 10px 0 0;
  font-size: 15px;
  line-height: 1.6;
  color: $muted;
}
.tile-link {
  margin-top: 18px;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 15px;
  font-weight: 600;
  color: $teal;
  text-decoration: none;
  &:hover {
    color: $brick;
  }
}
.tile-links {
  margin-top: 18px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
  .tile-link {
    margin-top: 0;
  }
}
.tile-link--light {
  color: #fff;
  text-decoration: underline;
  text-underline-offset: 4px;
  &:hover {
    color: $gold;
  }
}
.live-mock {
  flex: 1 1 260px;
  min-width: 0;
  position: relative;
  min-height: 220px;
  border-radius: 20px;
  overflow: hidden;
  background: $teal;
}
.live-badge {
  position: absolute;
  top: 14px;
  left: 14px;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 12px;
  border-radius: 999px;
  background: rgba($night, 0.7);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.08em;
  .live-dot {
    width: 8px;
    height: 8px;
  }
}
.live-avatar {
  position: absolute;
  top: 50%;
  left: 50%;
  display: grid;
  place-items: center;
  width: 84px;
  height: 84px;
  margin: -42px 0 0 -42px;
  border-radius: 50%;
  background: rgba($cream, 0.16);
  color: $cream;
  font-size: 40px;
}
.live-eq {
  position: absolute;
  left: 14px;
  bottom: 16px;
  display: flex;
  align-items: flex-end;
  gap: 4px;
  height: 26px;
  span {
    width: 4px;
    height: 100%;
    border-radius: 2px;
    background: $gold;
    transform-origin: bottom;
    animation: eq 1s ease-in-out infinite;
    &:nth-child(2) { animation-delay: 0.2s; }
    &:nth-child(3) { animation-delay: 0.4s; }
    &:nth-child(4) { animation-delay: 0.1s; }
  }
}
.live-controls {
  position: absolute;
  right: 14px;
  bottom: 14px;
  display: flex;
  gap: 8px;
  span {
    display: grid;
    place-items: center;
    width: 34px;
    height: 34px;
    border-radius: 50%;
    background: rgba($night, 0.7);
    color: $cream;
    font-size: 15px;
  }
  .live-hangup {
    background: $brick;
    color: #fff;
  }
}
.quiz-mock {
  margin-top: 22px;
  padding: 16px;
  border-radius: 16px;
  background: #f6f1e7;
}
.quiz-mock-top {
  display: flex;
  justify-content: space-between;
  font-size: 13px;
  font-weight: 600;
  color: $muted;
}
.quiz-timer {
  color: $brick;
}
.quiz-bar {
  margin-top: 10px;
  height: 8px;
  border-radius: 999px;
  background: #e6dccb;
  overflow: hidden;
  div {
    width: 80%;
    height: 100%;
    border-radius: 999px;
    background: $teal;
    animation: grow 2.2s ease-out infinite alternate;
  }
}
.quiz-answer {
  margin-top: 12px;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 10px;
  background: $teal-soft;
  color: $teal-ink;
  font-size: 14px;
  font-weight: 600;
}
.cert-mock {
  position: relative;
  overflow: hidden;
  margin-top: 22px;
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 16px;
  border-radius: 16px;
  border: 2px solid #e9c766;
  background: #fffbf1;
}
.cert-lines {
  flex: 1;
}
.cert-label {
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.16em;
  color: #8a6a10;
}
.cert-line {
  margin-top: 10px;
  height: 8px;
  width: 80%;
  border-radius: 4px;
  background: #e6dccb;
}
.cert-line--short {
  margin-top: 8px;
  width: 55%;
}
.cert-qr {
  width: 56px;
  height: 56px;
  fill: $ink;
}
.cert-shine {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 0;
  width: 30%;
  background: linear-gradient(90deg, rgba(#fff, 0), rgba(#fff, 0.75), rgba(#fff, 0));
  animation: sweep 3.5s ease-in-out infinite;
}
.eq-bars {
  margin-top: 22px;
  display: flex;
  align-items: center;
  gap: 5px;
  height: 48px;
  span {
    flex: 1;
    height: 100%;
    border-radius: 3px;
    background: $cream;
    animation: eq 1.1s ease-in-out infinite;
    &:nth-child(-n + 4) {
      background: $gold;
    }
  }
}
.pay-chips {
  margin-top: 22px;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.pay-chip {
  padding: 8px 12px;
  border-radius: 999px;
  font-size: 13px;
  font-weight: 600;
}
.pay-chip--gold {
  background: #f7e3b3;
  color: #5c4100;
}
.pay-chip--teal {
  background: $teal-soft;
  color: $teal-ink;
}
.pay-chip--brick {
  background: #f3d6cc;
  color: #7e2a17;
}

/* ═════ Équipe ═════ */
.cards-row--team {
  margin-top: 52px;
  justify-content: center;
}
.team-card {
  flex: 1 1 230px;
  max-width: 320px;
  min-width: 0;
  padding: 32px 24px;
  border-radius: 24px;
  background: #fff;
  text-align: center;
}
.team-photo {
  margin: 0 auto;
  display: grid;
  place-items: center;
  width: 120px;
  height: 120px;
  overflow: hidden;
  border-radius: 50%;
  font-family: $display;
  font-size: 36px;
  font-weight: 800;
  img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
}
.team-photo--0 {
  background: $teal-soft;
  color: $teal-ink;
}
.team-photo--1 {
  background: #f7e3b3;
  color: #5c4100;
}
.team-photo--2 {
  background: #f3d6cc;
  color: #7e2a17;
}
.team-name {
  margin: 20px 0 0;
  font-size: 20px;
  font-weight: 700;
}
.team-role {
  margin: 6px 0 0;
  font-size: 15px;
  color: $muted;
}
.team-bio-hint {
  margin: 14px 0 0;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: $teal-ink;
}
.team-bio-hint-touch {
  display: none;
}
// Écrans tactiles (pas de survol) : « Touchez la carte… ».
@media (hover: none) {
  .team-bio-hint-hover {
    display: none;
  }
  .team-bio-hint-touch {
    display: inline;
  }
}
.team-socials {
  margin-top: 14px;
  display: flex;
  justify-content: center;
  gap: 6px;
  a {
    display: grid;
    place-items: center;
    width: 44px;
    height: 44px;
    border-radius: 50%;
    color: $teal;
    font-size: 17px;
    transition: background 0.2s, color 0.2s;
    &:hover {
      background: $teal-soft;
      color: $brick;
    }
  }
}

/* ═════ Témoignages ═════ */
.testimonials {
  margin-top: 52px;
  display: flex;
  gap: 24px;
  overflow-x: auto;
  scroll-snap-type: x mandatory;
  padding-bottom: 12px;
}
.testimonial {
  flex: 0 0 min(380px, 85%);
  scroll-snap-align: start;
  position: relative;
  margin: 0;
  padding: 32px;
  border-radius: 24px;
  background: #fff;
  blockquote {
    position: relative;
    margin: 0;
    font-size: 17px;
    line-height: 1.7;
  }
  figcaption {
    margin-top: 24px;
    display: flex;
    align-items: center;
    gap: 12px;
    strong {
      display: block;
      font-size: 15px;
    }
  }
}
.testimonial-quote {
  position: absolute;
  top: 0;
  right: 20px;
  font-size: 80px;
  line-height: 1;
  color: rgba($gold, 0.35);
}
.testimonial-avatar {
  flex-shrink: 0;
  width: 48px;
  height: 48px;
  border-radius: 50%;
  object-fit: cover;
}
.testimonial-initials {
  display: grid;
  place-items: center;
  background: $teal-soft;
  color: $teal-ink;
  font-weight: 700;
}
.testimonial-role {
  display: block;
  font-size: 14px;
  color: $muted;
}

/* ═════ Partenaires ═════ */
.partners {
  margin-top: 48px;
  overflow: hidden;
  mask-image: linear-gradient(90deg, transparent, #000 10%, #000 90%, transparent);
}
.partners-track {
  display: flex;
  width: max-content;
  animation: marquee 40s linear infinite;
  &:hover {
    animation-play-state: paused;
  }
}
.partners-set {
  display: flex;
  gap: 20px;
  padding-right: 20px;
}
.partner {
  display: grid;
  place-items: center;
  min-width: 180px;
  height: 88px;
  padding: 0 24px;
  border-radius: 18px;
  background: #fff;
  border: 1px solid $line;
  color: $ink;
  font-weight: 600;
  text-decoration: none;
  img {
    max-height: 48px;
    max-width: 140px;
    object-fit: contain;
  }
}

/* ═════ Appel à l'action ═════ */
.section--cta {
  padding-top: 0;
  padding-bottom: 104px;
}
.section--sand + .section--cta,
.section--partners + .section--cta {
  padding-top: 104px;
}
.cta {
  position: relative;
  overflow: hidden;
  padding: 88px 32px;
  border-radius: 36px;
  background: $night;
  color: $cream;
  text-align: center;
}
.cta-ring {
  position: absolute;
  top: 50%;
  left: 50%;
  width: 760px;
  height: 760px;
  margin: -380px 0 0 -380px;
  border-radius: 50%;
  border: 1px dashed rgba($gold, 0.25);
  animation: spin 80s linear infinite;
}
.cta-halo {
  position: absolute;
  top: 50%;
  left: 50%;
  width: 560px;
  height: 560px;
  margin: -280px 0 0 -280px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba($gold, 0.18), rgba($gold, 0) 65%);
  animation: glow 6s ease-in-out infinite;
}
.cta-bolt {
  position: absolute;
  font-size: 56px;
  color: $gold;
  animation: flicker 4s infinite;
}
.cta-bolt--left {
  top: 18%;
  left: 7%;
}
.cta-bolt--right {
  bottom: 18%;
  right: 7%;
  animation-delay: 1.5s;
}
.cta-inner {
  position: relative;
  max-width: 680px;
  margin: 0 auto;
}
.cta-title {
  margin: 0;
  font-size: clamp(34px, 4.6vw, 60px);
  line-height: 1.04;
  font-weight: 800;
  color: $cream;
}
.cta-text {
  margin: 20px 0 0;
  font-size: 19px;
  line-height: 1.6;
  color: rgba($cream, 0.78);
}
.cta-actions {
  margin-top: 36px;
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 14px;
}

/* ═════ Écrans moyens et petits ═════ */
@media (max-width: 1040px) {
  .steps-line {
    display: none;
  }
}
@media (max-width: 575.98px) {
  .section {
    padding: 72px 0;
  }
  .section--about {
    padding-top: 88px;
  }
  .hero-grid {
    padding-top: 32px;
  }
  .hero-lead {
    font-size: 17px;
  }
  .chip {
    font-size: 12px;
    padding: 8px 10px;
  }
  .chip-icon {
    width: 24px;
    height: 24px;
    font-size: 13px;
  }
  .about-points {
    grid-template-columns: minmax(0, 1fr);
  }
  .vm-card,
  .tile,
  .priority-card {
    padding: 28px 24px;
  }
  .cta {
    padding: 64px 22px;
    border-radius: 28px;
  }
  .cta-bolt {
    font-size: 36px;
  }
  .marquee-item {
    font-size: 20px;
  }
  // Téléphone : filtres sur une ligne qui défile, chiffres sur deux colonnes.
  .cat-chips {
    flex-wrap: nowrap;
    overflow-x: auto;
    margin-right: -24px;
    padding-right: 24px;
    padding-bottom: 4px;
    scrollbar-width: none;
  }
  .hero-stat {
    flex-basis: 140px;
    padding: 20px;
  }
  .hero-stat-value {
    font-size: 34px;
  }
}

/* Moins d'animations si l'appareil le demande */
@media (prefers-reduced-motion: reduce) {
  .home *,
  .home *::before,
  .home *::after {
    animation: none !important;
    transition: none !important;
  }
}
</style>
