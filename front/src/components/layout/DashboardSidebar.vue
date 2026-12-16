<script setup lang="ts">
import { computed, ref, inject, watch, onMounted, onBeforeUnmount, type Ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { useAuthStore } from '../../stores/auth'
import { UserRole, roleLabel } from '../../types/api/userTypes'
import { APP_NAME } from '../../config'
import UserAvatar from './UserAvatar.vue'

const route = useRoute()
const authStore = useAuthStore()

const canAccessStudent = computed(() => authStore.hasMinRole(UserRole.STUDENT))
const canAccessProfessor = computed(() => authStore.hasMinRole(UserRole.PROFESSOR))
const canAccessAdmin = computed(() => authStore.hasMinRole(UserRole.ADMIN))
// Sessions en direct « côté étudiant » : les étudiants et l'administration, qui peut
// s'inscrire aux formations ; un professeur n'est pas inscrit (sa page « Sessions en
// direct » est celle de ses propres sessions).
const showStudentLive = computed(() => !canAccessProfessor.value || canAccessAdmin.value)

const user = computed(() => authStore.user)

// État partagé avec DashboardLayout (marge du contenu, bouton du menu sur téléphone).
const collapsed = inject<Ref<boolean>>('sidebarCollapsed', ref(false))
const mobileMenuOpen = inject<Ref<boolean>>('mobileMenuOpen', ref(false))

// Téléphone et tablette : le menu passe par-dessus la page, il n'a pas de mode réduit.
const MOBILE_QUERY = '(max-width: 991.98px)'
const isMobile = ref(typeof window !== 'undefined' && !!window.matchMedia?.(MOBILE_QUERY).matches)
let media: MediaQueryList | null = null
const onMediaChange = (e: MediaQueryListEvent) => {
  isMobile.value = e.matches
  if (!e.matches) mobileMenuOpen.value = false
}
onMounted(() => {
  media = window.matchMedia?.(MOBILE_QUERY) ?? null
  media?.addEventListener?.('change', onMediaChange)
})
onBeforeUnmount(() => media?.removeEventListener?.('change', onMediaChange))

const isCollapsed = computed(() => collapsed.value && !isMobile.value)

// Chevron : réduit / rouvre le menu sur ordinateur ; le ferme sur téléphone.
const toggle = () => {
  if (isMobile.value) mobileMenuOpen.value = false
  else collapsed.value = !collapsed.value
}
const toggleLabel = computed(() => {
  if (isMobile.value) return 'Fermer le menu'
  return isCollapsed.value ? 'Agrandir le menu' : 'Réduire le menu'
})

// Fermé à chaque navigation (y compris un lien vers la page déjà ouverte).
watch(() => route.fullPath, () => {
  mobileMenuOpen.value = false
})
const closeOnLink = (event: MouseEvent) => {
  if (isMobile.value && (event.target as HTMLElement | null)?.closest('a')) mobileMenuOpen.value = false
}

const isActive = (path: string) => route.path === path
const isActiveGroup = (paths: string[]) => paths.some(p => route.path.startsWith(p))
</script>

<template>
  <aside
    id="dashboard-sidebar"
    class="dashboard-sidebar"
    :class="{ collapsed: isCollapsed, 'mobile-open': mobileMenuOpen }"
    aria-label="Menu de l'espace"
    @click="closeOnLink"
  >
    <!-- Brand -->
    <div class="sidebar-brand">
      <RouterLink to="/" class="brand-link" :title="isCollapsed ? `${APP_NAME} : retour au site` : undefined">
        <i class="bi bi-mortarboard-fill brand-icon"></i>
        <span v-if="!isCollapsed" class="brand-text">{{ APP_NAME }}</span>
      </RouterLink>
      <button
        type="button"
        class="btn-collapse"
        :title="toggleLabel"
        :aria-label="toggleLabel"
        :aria-expanded="isMobile ? mobileMenuOpen : !isCollapsed"
        aria-controls="dashboard-sidebar"
        @click.stop="toggle"
      >
        <i :class="isCollapsed ? 'bi bi-chevron-right' : 'bi bi-chevron-left'" aria-hidden="true"></i>
      </button>
    </div>

    <!-- Navigation -->
    <nav class="sidebar-nav">
      <!-- Général -->
      <div class="nav-section">
        <span v-if="!isCollapsed" class="nav-section-title">Général</span>
        <RouterLink to="/dashboard" class="nav-item" :class="{ active: isActive('/dashboard') }" :title="isCollapsed ? 'Tableau de bord' : undefined">
          <i class="bi bi-grid-1x2-fill"></i>
          <span v-if="!isCollapsed">Tableau de bord</span>
        </RouterLink>
        <RouterLink to="/profile" class="nav-item" :class="{ active: isActive('/profile') }" :title="isCollapsed ? 'Mon profil' : undefined">
          <i class="bi bi-person-fill"></i>
          <span v-if="!isCollapsed">Mon profil</span>
        </RouterLink>
        <RouterLink v-if="canAccessProfessor" to="/my-content" class="nav-item" :class="{ active: isActive('/my-content') || route.path.startsWith('/content/editor') }" :title="isCollapsed ? 'Mes contenus' : undefined">
          <i class="bi bi-file-earmark-text-fill"></i>
          <span v-if="!isCollapsed">Mes contenus</span>
        </RouterLink>
      </div>

      <!-- Étudiant -->
      <div v-if="canAccessStudent" class="nav-section">
        <span v-if="!isCollapsed" class="nav-section-title">Étudiant</span>
        <RouterLink to="/my-courses" class="nav-item" :class="{ active: isActiveGroup(['/my-courses', '/course/', '/lesson/']) }" :title="isCollapsed ? 'Mes cours' : undefined">
          <i class="bi bi-book-fill"></i>
          <span v-if="!isCollapsed">Mes cours</span>
        </RouterLink>
        <RouterLink to="/certificates" class="nav-item" :class="{ active: isActive('/certificates') }" :title="isCollapsed ? 'Certificats' : undefined">
          <i class="bi bi-award-fill"></i>
          <span v-if="!isCollapsed">Certificats</span>
        </RouterLink>
        <RouterLink to="/browse-courses" class="nav-item" :class="{ active: isActive('/browse-courses') }" :title="isCollapsed ? 'Explorer les cours' : undefined">
          <i class="bi bi-search"></i>
          <span v-if="!isCollapsed">Explorer les cours</span>
        </RouterLink>
        <RouterLink v-if="showStudentLive" to="/my-live-sessions" class="nav-item" :class="{ active: isActive('/my-live-sessions') }" :title="isCollapsed ? 'Sessions en direct' : undefined">
          <i class="bi bi-broadcast"></i>
          <span v-if="!isCollapsed">Sessions en direct</span>
        </RouterLink>
      </div>

      <!-- Professeur -->
      <div v-if="canAccessProfessor" class="nav-section">
        <span v-if="!isCollapsed" class="nav-section-title">Professeur</span>
        <RouterLink to="/manage-courses" class="nav-item" :class="{ active: isActiveGroup(['/manage-courses', '/course-editor']) }" :title="isCollapsed ? 'Gérer les cours' : undefined">
          <i class="bi bi-journal-richtext"></i>
          <span v-if="!isCollapsed">Gérer les cours</span>
        </RouterLink>
        <RouterLink to="/live-sessions" class="nav-item" :class="{ active: isActiveGroup(['/live-sessions', '/live-session']) }" :title="isCollapsed ? 'Sessions en direct' : undefined">
          <i class="bi bi-broadcast-pin"></i>
          <span v-if="!isCollapsed">Sessions en direct</span>
        </RouterLink>
        <RouterLink to="/ai-credits" class="nav-item" :class="{ active: isActive('/ai-credits') }" :title="isCollapsed ? 'Crédits IA' : undefined">
          <i class="bi bi-stars"></i>
          <span v-if="!isCollapsed">Crédits IA</span>
        </RouterLink>
      </div>

      <!-- Administration -->
      <div v-if="canAccessAdmin" class="nav-section">
        <span v-if="!isCollapsed" class="nav-section-title">Administration</span>
        <RouterLink to="/all-courses" class="nav-item" :class="{ active: isActive('/all-courses') }" :title="isCollapsed ? 'Tous les cours' : undefined">
          <i class="bi bi-journals"></i>
          <span v-if="!isCollapsed">Tous les cours</span>
        </RouterLink>
        <RouterLink to="/manage-users" class="nav-item" :class="{ active: isActiveGroup(['/manage-users', '/user-form']) }" :title="isCollapsed ? 'Utilisateurs' : undefined">
          <i class="bi bi-people-fill"></i>
          <span v-if="!isCollapsed">Utilisateurs</span>
        </RouterLink>
        <RouterLink to="/manage-professors" class="nav-item" :class="{ active: isActiveGroup(['/manage-professors', '/professor-form', '/professors/']) }" :title="isCollapsed ? 'Professeurs' : undefined">
          <i class="bi bi-person-badge-fill"></i>
          <span v-if="!isCollapsed">Professeurs</span>
        </RouterLink>
        <RouterLink to="/manage-team" class="nav-item" :class="{ active: isActiveGroup(['/manage-team', '/team-form']) }" :title="isCollapsed ? 'Notre équipe' : undefined">
          <i class="bi bi-person-vcard-fill"></i>
          <span v-if="!isCollapsed">Notre équipe</span>
        </RouterLink>
        <RouterLink to="/manage-contents" class="nav-item" :class="{ active: isActive('/manage-contents') }" :title="isCollapsed ? 'Contenus' : undefined">
          <i class="bi bi-collection-fill"></i>
          <span v-if="!isCollapsed">Contenus</span>
        </RouterLink>
        <RouterLink to="/manage-categories" class="nav-item" :class="{ active: isActive('/manage-categories') }" :title="isCollapsed ? 'Catégories' : undefined">
          <i class="bi bi-tags-fill"></i>
          <span v-if="!isCollapsed">Catégories</span>
        </RouterLink>
        <RouterLink to="/roles-permissions" class="nav-item" :class="{ active: isActive('/roles-permissions') }" :title="isCollapsed ? 'Rôles et permissions' : undefined">
          <i class="bi bi-shield-lock-fill"></i>
          <span v-if="!isCollapsed">Rôles et permissions</span>
        </RouterLink>
        <RouterLink to="/audit-log" class="nav-item" :class="{ active: isActive('/audit-log') }" :title="isCollapsed ? 'Journal d’audit' : undefined">
          <i class="bi bi-journal-check"></i>
          <span v-if="!isCollapsed">Journal d'audit</span>
        </RouterLink>
        <RouterLink to="/ai-settings" class="nav-item" :class="{ active: isActive('/ai-settings') }" :title="isCollapsed ? 'Assistant IA' : undefined">
          <i class="bi bi-robot"></i>
          <span v-if="!isCollapsed">Assistant IA</span>
        </RouterLink>
        <RouterLink to="/settings" class="nav-item" :class="{ active: isActive('/settings') }" :title="isCollapsed ? 'Paramètres' : undefined">
          <i class="bi bi-gear-fill"></i>
          <span v-if="!isCollapsed">Paramètres</span>
        </RouterLink>
      </div>
    </nav>

    <!-- Footer -->
    <div class="sidebar-footer">
      <RouterLink
        v-if="user"
        to="/profile"
        class="sidebar-user"
        :class="{ active: isActive('/profile') }"
        :title="isCollapsed ? `${user.name} : mon profil` : undefined"
      >
        <UserAvatar :name="user.name" :avatar-url="user.avatar_url" :size="34" />
        <span v-if="!isCollapsed" class="sidebar-user-text">
          <span class="sidebar-user-name">{{ user.name }}</span>
          <span class="sidebar-user-role">{{ roleLabel(user.role) }}</span>
        </span>
      </RouterLink>
      <RouterLink to="/" class="nav-item" :title="isCollapsed ? 'Retour au site' : undefined">
        <i class="bi bi-box-arrow-left"></i>
        <span v-if="!isCollapsed">Retour au site</span>
      </RouterLink>
    </div>
  </aside>
</template>

<style scoped lang="scss">
@use "sass:color";

$sidebar-width: 250px;
$sidebar-collapsed: 68px;
$sidebar-bg: #1a2332;
$sidebar-hover: #243044;
$sidebar-active: #2453a7;
$sidebar-text: #a0aec0;
$sidebar-text-active: #ffffff;
$transition: 0.25s cubic-bezier(0.4, 0, 0.2, 1);

.dashboard-sidebar {
  width: $sidebar-width;
  // A fixed height (not min-height) lets the menu scroll when it is taller than the screen.
  height: 100vh;
  height: 100dvh;
  background: $sidebar-bg;
  display: flex;
  flex-direction: column;
  transition: width $transition;
  position: fixed;
  top: 0;
  left: 0;
  z-index: 1040;
  overflow-x: hidden;

  &.collapsed {
    width: $sidebar-collapsed;
  }
}

.sidebar-brand {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 1rem;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  min-height: 64px;
}

.brand-link {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  text-decoration: none;
  color: #fff;
  font-weight: 700;
  font-size: 1.1rem;
  white-space: nowrap;
  overflow: hidden;
}

.brand-icon {
  font-size: 1.5rem;
  color: #d4a843;
  flex-shrink: 0;
}

.btn-collapse {
  background: none;
  border: none;
  color: $sidebar-text;
  cursor: pointer;
  padding: 4px;
  border-radius: 6px;
  flex-shrink: 0;
  &:hover { color: #fff; background: $sidebar-hover; }
}

.sidebar-nav {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 0.5rem 0;

  &::-webkit-scrollbar { width: 4px; }
  &::-webkit-scrollbar-track { background: transparent; }
  &::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.1); border-radius: 4px; }
}

.nav-section {
  padding: 0.25rem 0;

  & + .nav-section {
    border-top: 1px solid rgba(255, 255, 255, 0.06);
    margin-top: 0.25rem;
    padding-top: 0.5rem;
  }
}

.nav-section-title {
  display: block;
  padding: 0.35rem 1.25rem;
  font-size: 0.65rem;
  text-transform: uppercase;
  letter-spacing: 1.5px;
  color: rgba(160, 174, 192, 0.55);
  font-weight: 600;
  white-space: nowrap;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  padding: 0.55rem 1.25rem;
  color: $sidebar-text;
  text-decoration: none;
  font-size: 0.875rem;
  font-weight: 500;
  white-space: nowrap;
  transition: all 0.15s;
  border-left: 3px solid transparent;

  i {
    font-size: 1.1rem;
    flex-shrink: 0;
    width: 20px;
    text-align: center;
  }

  &:hover {
    color: $sidebar-text-active;
    background: $sidebar-hover;
  }

  &.active {
    color: $sidebar-text-active;
    background: rgba($sidebar-active, 0.18);
    border-left-color: $sidebar-active;

    i { color: color.adjust($sidebar-active, $lightness: 15%); }
  }
}

.sidebar-footer {
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  padding: 0.5rem 0;
}

.sidebar-user {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  margin: 0.25rem 0.75rem 0.35rem;
  padding: 0.5rem;
  border-radius: 10px;
  color: $sidebar-text-active;
  text-decoration: none;
  transition: background 0.15s;
  &:hover,
  &.active { background: $sidebar-hover; }
}
.sidebar-user-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
  line-height: 1.25;
}
.sidebar-user-name {
  overflow: hidden;
  font-size: 0.85rem;
  font-weight: 600;
  white-space: nowrap;
  text-overflow: ellipsis;
}
.sidebar-user-role {
  font-size: 0.72rem;
  color: $sidebar-text;
}

// Menu réduit (ordinateur) : icônes seules ; le chevron, sous le logo, le rouvre.
.collapsed {
  .sidebar-brand { flex-direction: column; justify-content: center; gap: 0.35rem; padding: 0.75rem 0.5rem; }
  .brand-link { justify-content: center; }
  .nav-item { justify-content: center; padding: 0.65rem 0; border-left: none; }
  .nav-section-title { display: none; }
  .sidebar-user { justify-content: center; margin: 0.25rem 0.5rem 0.35rem; padding: 0.4rem 0; }
}

// Téléphone et tablette : le menu glisse par-dessus la page (fond assombri dans
// DashboardLayout) et se ferme au chevron, au toucher à côté et à chaque navigation.
@media (max-width: 991.98px) {
  .dashboard-sidebar {
    width: min(#{$sidebar-width} + 30px, 85vw);
    transform: translateX(-100%);
    transition: transform $transition, box-shadow $transition;

    &.mobile-open {
      transform: translateX(0);
      box-shadow: 4px 0 24px rgba(0, 0, 0, 0.3);
    }
  }
  .btn-collapse { padding: 6px 10px; font-size: 1.1rem; }
}

@media (prefers-reduced-motion: reduce) {
  .dashboard-sidebar { transition: none; }
}
</style>
