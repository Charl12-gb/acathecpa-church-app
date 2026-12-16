<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { RouterView, useRoute } from 'vue-router'
import Navbar from './components/layout/Navbar.vue'
import Footer from './components/layout/Footer.vue'
import DashboardLayout from './components/layout/DashboardLayout.vue'
import { useAuthStore } from './stores/auth'

const route = useRoute()
const authStore = useAuthStore()

// Compte relu au démarrage puis au retour sur la fenêtre (au plus une fois par minute).
onMounted(() => authStore.startAccountSync())

const hideLayoutRoutes = ['/login', '/register', '/forgot-password', '/reset-password']

// 'auto' : pages publiques qui s'ouvrent dans l'espace privé quand on est connecté.
const isDashboard = computed(
  () =>
    route.meta.layout === 'dashboard' ||
    (route.meta.layout === 'auto' && authStore.isAuthenticated),
)
// layout 'none' : la page gère toute sa mise en page (ex. /documentation).
const isAuthPage = computed(() => hideLayoutRoutes.includes(route.path) || route.meta.layout === 'none')
</script>

<template>
  <div id="app-root">
    <!-- Auth pages: aucun layout -->
    <RouterView v-if="isAuthPage" />

    <!-- Dashboard layout: sidebar + topbar -->
    <DashboardLayout v-else-if="isDashboard" />

    <!-- Public layout: navbar + footer -->
    <template v-else>
      <Navbar />
      <main>
        <RouterView />
      </main>
      <Footer />
    </template>
  </div>
</template>

<style>
main {
  min-height: calc(100vh - 136px);
}
</style>
