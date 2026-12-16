<script setup lang="ts">
import { ref, computed, provide, watch, onMounted, onBeforeUnmount } from 'vue'
import { RouterView, RouterLink, useRoute } from 'vue-router'
// @ts-ignore Vetur false positive on Vue SFC default export
import DashboardSidebar from './DashboardSidebar.vue'
import UserAvatar from './UserAvatar.vue'
import { useAuthStore } from '../../stores/auth'
import { resendVerification } from '../../services/api/auth'
import { getApiErrorMessage } from '../../services/api/errors'
import Swal from 'sweetalert2'

const authStore = useAuthStore()

// Email confirmation reminder (login is allowed meanwhile).
const resending = ref(false)
const resendMessage = ref('')
// Un renvoi par minute au plus (le serveur applique aussi cette limite).
const resendCooldown = ref(0)
let cooldownTimer: ReturnType<typeof setInterval> | undefined
const startCooldown = (seconds = 60) => {
  resendCooldown.value = seconds
  clearInterval(cooldownTimer)
  cooldownTimer = setInterval(() => {
    resendCooldown.value -= 1
    if (resendCooldown.value <= 0) clearInterval(cooldownTimer)
  }, 1000)
}
const ALREADY_CONFIRMED = /déjà confirmée/i
const resend = async () => {
  resending.value = true
  try {
    const { message } = await resendVerification()
    if (ALREADY_CONFIRMED.test(message)) {
      // Adresse confirmée entre-temps (sur un autre appareil) : compte relu, bandeau masqué.
      await authStore.refreshMe().catch(() => undefined)
      if (authStore.user && authStore.user.email_verified === false) {
        authStore.user.email_verified = true
      }
      resendMessage.value = ''
      return
    }
    resendMessage.value = message
    startCooldown()
  } catch (error) {
    resendMessage.value = getApiErrorMessage(error, "L'envoi a échoué, réessayez dans un instant.")
  } finally {
    resending.value = false
  }
}
onBeforeUnmount(() => clearInterval(cooldownTimer))
const currentUser = computed(() => authStore.user)
const route = useRoute()

// Menu latéral : ouvert par-dessus la page sur téléphone ; réductible sur ordinateur
// (choix gardé d'une visite à l'autre).
const mobileMenuOpen = ref(false)
provide('mobileMenuOpen', mobileMenuOpen)
const COLLAPSED_KEY = 'sidebarCollapsed'
const sidebarCollapsed = ref(localStorage.getItem(COLLAPSED_KEY) === '1')
provide('sidebarCollapsed', sidebarCollapsed)
watch(sidebarCollapsed, value => localStorage.setItem(COLLAPSED_KEY, value ? '1' : '0'))

// Menu ouvert sur téléphone : la page derrière ne défile pas ; Échap le ferme.
watch(mobileMenuOpen, open => {
  document.body.style.overflow = open ? 'hidden' : ''
})
const onKeydown = (event: KeyboardEvent) => {
  if (event.key === 'Escape' && mobileMenuOpen.value) mobileMenuOpen.value = false
}
onMounted(() => document.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKeydown)
  document.body.style.overflow = ''
})

const handleLogout = async () => {
  const result = await Swal.fire({
    title: 'Déconnexion',
    text: 'Êtes-vous sûr de vouloir vous déconnecter ?',
    icon: 'question',
    showCancelButton: true,
    confirmButtonText: 'Oui, me déconnecter',
    cancelButtonText: 'Annuler',
    confirmButtonColor: '#dc3545',
    cancelButtonColor: '#6b7280',
    reverseButtons: true,
  })
  if (result.isConfirmed) {
    authStore.logout()
  }
}

interface Breadcrumb {
  label: string
  to?: string
}

interface PageInfo {
  title: string
  section?: Breadcrumb
}

// Page d'où l'on vient (Vue Router la garde dans l'historique, même après un rechargement).
const previousPath = ref('')
watch(
  () => route.fullPath,
  () => {
    const back = (window.history.state as { back?: unknown } | null)?.back
    previousPath.value = typeof back === 'string' ? back : ''
  },
  { immediate: true },
)

// L'éditeur et la liste des étudiants d'un cours s'ouvrent depuis « Gérer les cours »
// ou depuis « Tous les cours » (admin) : le fil d'Ariane suit la page d'origine.
const courseListSection = computed<Breadcrumb>(() => {
  const back = previousPath.value
  if (/^\/all-courses(?:[?#]|$)/.test(back)) return { label: 'Tous les cours', to: back }
  if (/^\/manage-courses(?:[?#]|$)/.test(back)) return { label: 'Gérer les cours', to: back }
  return { label: 'Gérer les cours', to: '/manage-courses' }
})

// Titre et rubrique de chaque page privée (fil d'Ariane : Tableau de bord > rubrique > page).
const pages = computed<Record<string, PageInfo>>(() => {
  const editing = !!route.params.id
  return {
    dashboard: { title: 'Tableau de bord' },
    profile: { title: 'Mon profil' },
    'my-content': { title: 'Mes contenus' },
    'content-editor': {
      title: editing ? 'Modifier le contenu' : 'Nouveau contenu',
      section: { label: 'Mes contenus', to: '/my-content' },
    },
    'student-courses': { title: 'Mes cours', section: { label: 'Étudiant' } },
    'course-detail': { title: 'Détail du cours', section: { label: 'Cours', to: '/browse-courses' } },
    certificates: { title: 'Certificats', section: { label: 'Étudiant' } },
    'browse-courses': { title: 'Explorer les cours', section: { label: 'Étudiant' } },
    'lesson-viewer': { title: 'Leçon', section: { label: 'Mes cours', to: '/my-courses' } },
    'section-viewer': {
      title: route.params.part === 'quiz' ? 'Quiz' : 'Leçon',
      section: { label: 'Mes cours', to: '/my-courses' },
    },
    'student-live-sessions': { title: 'Sessions en direct', section: { label: 'Étudiant' } },
    'professor-courses': { title: 'Gérer les cours', section: { label: 'Professeur' } },
    'course-students': { title: 'Étudiants du cours', section: courseListSection.value },
    'course-editor': {
      title: editing ? 'Modifier le cours' : 'Nouveau cours',
      section: courseListSection.value,
    },
    'live-sessions': { title: 'Sessions en direct', section: { label: 'Professeur' } },
    'live-session': {
      title: editing ? 'Session en direct' : 'Nouvelle session',
      section: { label: 'Sessions en direct', to: '/live-sessions' },
    },
    'admin-courses': { title: 'Tous les cours', section: { label: 'Administration' } },
    'manage-professors': { title: 'Professeurs', section: { label: 'Administration' } },
    'professor-form': {
      title: editing ? 'Modifier le professeur' : 'Nouveau professeur',
      section: { label: 'Professeurs', to: '/manage-professors' },
    },
    'professor-detail': {
      title: 'Détail du professeur',
      section: { label: 'Professeurs', to: '/manage-professors' },
    },
    'manage-users': { title: 'Utilisateurs', section: { label: 'Administration' } },
    'user-form': {
      title: editing ? 'Modifier l’utilisateur' : 'Nouvel utilisateur',
      section: { label: 'Utilisateurs', to: '/manage-users' },
    },
    'manage-team': { title: 'Notre équipe', section: { label: 'Administration' } },
    'team-form': {
      title: editing ? 'Modifier le membre' : 'Nouveau membre',
      section: { label: 'Notre équipe', to: '/manage-team' },
    },
    'manage-contents': { title: 'Contenus', section: { label: 'Administration' } },
    'manage-categories': { title: 'Catégories', section: { label: 'Administration' } },
    'roles-permissions': { title: 'Rôles et permissions', section: { label: 'Administration' } },
    'audit-log': { title: 'Journal d’audit', section: { label: 'Administration' } },
    settings: { title: 'Paramètres', section: { label: 'Administration' } },
    'ai-credits': { title: 'Mes crédits IA', section: { label: 'Professeur' } },
    'ai-settings': { title: 'Assistant IA', section: { label: 'Administration' } },
  }
})

const currentPage = computed<PageInfo | undefined>(() => pages.value[route.name as string])

const pageTitle = computed(() => currentPage.value?.title ?? 'Espace privé')

const breadcrumbs = computed<Breadcrumb[]>(() => {
  const crumbs: Breadcrumb[] = [{ label: 'Tableau de bord', to: '/dashboard' }]
  const page = currentPage.value
  if (page && route.name !== 'dashboard') {
    if (page.section) crumbs.push(page.section)
    crumbs.push({ label: page.title })
  }
  return crumbs
})
</script>

<script lang="ts">
export default {
  name: 'DashboardLayout',
}
</script>

<template>
  <div class="dashboard-wrapper" :class="{ 'sidebar-is-collapsed': sidebarCollapsed }">
    <DashboardSidebar />
    <!-- Téléphone : fond assombri sous le menu ; un toucher à côté le ferme. -->
    <Transition name="backdrop">
      <div v-if="mobileMenuOpen" class="sidebar-backdrop d-lg-none" aria-hidden="true" @click="mobileMenuOpen = false"></div>
    </Transition>

    <!-- Main Content Area -->
    <div class="dashboard-main">
      <!-- Topbar -->
      <header class="dashboard-topbar">
        <div class="topbar-left">
          <button
            type="button"
            class="btn-mobile-menu d-lg-none"
            aria-label="Ouvrir le menu"
            aria-controls="dashboard-sidebar"
            :aria-expanded="mobileMenuOpen"
            @click="mobileMenuOpen = !mobileMenuOpen"
          >
            <i class="bi bi-list" aria-hidden="true"></i>
          </button>
          <h1 class="topbar-title">{{ pageTitle }}</h1>
        </div>

        <div class="topbar-right">
          <!-- Back to public site -->
          <RouterLink to="/" class="topbar-link me-3" title="Retour au site">
            <i class="bi bi-house-door"></i>
          </RouterLink>

          <!-- User dropdown -->
          <div class="dropdown">
            <button
              class="topbar-user"
              type="button"
              data-bs-toggle="dropdown"
              aria-expanded="false"
            >
              <UserAvatar :name="currentUser?.name" :avatar-url="currentUser?.avatar_url" :size="32" />
              <span class="user-name d-none d-md-inline">{{ currentUser?.name }}</span>
              <i class="bi bi-chevron-down ms-1 small"></i>
            </button>
            <ul class="dropdown-menu dropdown-menu-end shadow-sm">
              <li>
                <div class="dropdown-header">
                  <strong>{{ currentUser?.name }}</strong>
                  <br><small class="text-muted">{{ currentUser?.email }}</small>
                </div>
              </li>
              <li><hr class="dropdown-divider"></li>
              <li><RouterLink class="dropdown-item" to="/profile"><i class="bi bi-person me-2"></i>Mon profil</RouterLink></li>
              <li><RouterLink class="dropdown-item" to="/"><i class="bi bi-house-door me-2"></i>Retour au site</RouterLink></li>
              <li><hr class="dropdown-divider"></li>
              <li><button class="dropdown-item text-danger" @click="handleLogout"><i class="bi bi-box-arrow-right me-2"></i>Déconnexion</button></li>
            </ul>
          </div>
        </div>
      </header>

      <!-- Breadcrumb -->
      <nav v-if="breadcrumbs.length > 1" class="dashboard-breadcrumb" aria-label="Fil d'Ariane">
        <ol>
          <li v-for="(crumb, idx) in breadcrumbs" :key="idx" :class="{ active: idx === breadcrumbs.length - 1 }">
            <RouterLink v-if="crumb.to && idx !== breadcrumbs.length - 1" :to="crumb.to">
              <i v-if="idx === 0" class="bi bi-house-door-fill"></i>
              {{ crumb.label }}
            </RouterLink>
            <span v-else>
              <i v-if="idx === 0" class="bi bi-house-door-fill"></i>
              {{ crumb.label }}
            </span>
            <i v-if="idx < breadcrumbs.length - 1" class="bi bi-chevron-right separator"></i>
          </li>
        </ol>
      </nav>

      <!-- Page Content -->
      <main class="dashboard-content">
        <div v-if="authStore.user && authStore.user.email_verified === false" class="verify-banner" role="status">
          <i class="bi bi-envelope-exclamation"></i>
          <span v-if="resendMessage">{{ resendMessage }}</span>
          <!-- Vrai dans tous les cas : un compte créé par un admin avec un mot de passe n'a reçu aucun lien. -->
          <span v-else>
            Votre adresse email <strong class="d-none d-md-inline">{{ authStore.user.email }}</strong>
            n'est pas encore confirmée.
          </span>
          <button type="button" class="btn btn-sm btn-outline-dark" :disabled="resending || resendCooldown > 0" @click="resend">
            {{ resendCooldown > 0 ? `Envoyer le lien (${resendCooldown} s)` : 'Envoyer le lien de confirmation' }}
          </button>
        </div>
        <RouterView />
      </main>
    </div>
  </div>
</template>

<style scoped lang="scss">
.verify-banner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 16px;
  padding: 10px 14px;
  border-radius: 10px;
  background: #fff7e6;
  border: 1px solid #f5d48a;
  color: #5c3c00;
}
.verify-banner > span { flex: 1; min-width: 180px; }
@media (max-width: 575.98px) {
  .verify-banner {
    gap: 6px;
    margin-bottom: 10px;
    padding: 6px 10px;
    font-size: 0.8rem;
  }
  .verify-banner .btn { padding: 2px 8px; font-size: 0.75rem; }
}

$sidebar-width: 250px;
$sidebar-collapsed: 68px;

.sidebar-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1035; // au-dessus de la barre du haut, sous le menu
  background: rgba(15, 23, 42, 0.5);
}
.backdrop-enter-active,
.backdrop-leave-active { transition: opacity 0.25s ease; }
.backdrop-enter-from,
.backdrop-leave-to { opacity: 0; }

.dashboard-wrapper {
  display: flex;
  min-height: 100vh;
  background: #f4f6fb;
}

.dashboard-main {
  flex: 1;
  margin-left: $sidebar-width;
  .sidebar-is-collapsed & { margin-left: $sidebar-collapsed; }
  display: flex;
  flex-direction: column;
  min-width: 0;
  transition: margin-left 0.25s cubic-bezier(0.4, 0, 0.2, 1);
}

.dashboard-topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  height: 64px;
  padding: 0 1.5rem;
  background: #fff;
  border-bottom: 1px solid #e7edf5;
  position: sticky;
  top: 0;
  z-index: 1030;
}

.topbar-left {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.topbar-title {
  font-size: 1.15rem;
  font-weight: 600;
  color: #1a2332;
  margin: 0;
}

.btn-mobile-menu {
  background: none;
  border: none;
  font-size: 1.4rem;
  color: #4b5563;
  cursor: pointer;
  padding: 4px 8px;
  border-radius: 6px;
  &:hover { background: #f0f2f5; }
}

.topbar-right {
  display: flex;
  align-items: center;
}

.topbar-link {
  color: #6b7280;
  font-size: 1.2rem;
  padding: 6px;
  border-radius: 8px;
  transition: all 0.15s;
  &:hover { color: #2453a7; background: #f0f4ff; }
}

.topbar-user {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  background: none;
  border: 1px solid #e7edf5;
  border-radius: 24px;
  padding: 0.3rem 0.75rem 0.3rem 0.3rem;
  cursor: pointer;
  transition: all 0.15s;
  &:hover { border-color: #d0d7e3; background: #f8f9fb; }
}


.user-name {
  font-size: 0.875rem;
  font-weight: 500;
  color: #1a2332;
}

.dashboard-breadcrumb {
  padding: 0.65rem 1.5rem;
  background: #fff;
  border-bottom: 1px solid #eef1f6;

  ol {
    display: flex;
    align-items: center;
    list-style: none;
    margin: 0;
    padding: 0;
    gap: 0;
    flex-wrap: wrap;
  }

  li {
    display: flex;
    align-items: center;
    font-size: 0.8rem;
    color: #6b7280;

    a {
      color: #2453a7;
      text-decoration: none;
      font-weight: 500;
      transition: color 0.15s;

      &:hover {
        color: #1a3d7c;
        text-decoration: underline;
      }

      i {
        font-size: 0.85rem;
        margin-right: 0.2rem;
        vertical-align: -1px;
      }
    }

    span {
      i {
        font-size: 0.85rem;
        margin-right: 0.2rem;
        vertical-align: -1px;
      }
    }

    &.active {
      color: #1a2332;
      font-weight: 600;
    }
  }

  .separator {
    font-size: 0.55rem;
    color: #c0c7d1;
    margin: 0 0.45rem;
  }
}

.dashboard-content {
  flex: 1;
  padding: 1.5rem;
  overflow-y: auto;
}

// Mobile
@media (max-width: 991.98px) {
  .dashboard-main,
  .sidebar-is-collapsed .dashboard-main {
    margin-left: 0;
  }
}
</style>
