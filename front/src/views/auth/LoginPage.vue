<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { useAuthStore } from '../../stores/auth'
import AuthShell from './AuthShell.vue'

onMounted(() => {
  // Demo accounts of `seed_demo_data`: never print them outside local development.
  if (!import.meta.env.DEV) return
  console.log(
    '%c📋 Identifiants de test par profil',
    'font-weight:bold; font-size:14px; color:#2453a7;'
  )
  console.table([
    { Profil: 'Super Admin', Email: 'admin@example.com', 'Mot de passe': 'admin123' },
    { Profil: 'Professeur 1', Email: 'prof1@example.com', 'Mot de passe': 'password123' },
    { Profil: 'Professeur 2', Email: 'prof2@example.com', 'Mot de passe': 'password123' },
    { Profil: 'Professeur 3', Email: 'prof3@example.com', 'Mot de passe': 'password123' },
    { Profil: 'Étudiant', Email: 'student@example.com', 'Mot de passe': 'password123' },
  ])
})

const authStore = useAuthStore()
const route = useRoute()
const loading = computed(() => authStore.loading)
const error = computed(() => authStore.error)
// Arrivée depuis l'inscription : le compte existe, l'email de confirmation est parti.
const justRegistered = computed(() => route.query.registered === '1')

// Pas d'ancien message d'erreur (d'une autre page) à l'arrivée.
authStore.error = ''

const form = ref({
  identifier: '',
  password: '',
})

const loginWithIdentifier = async () => {
  await authStore.login(form.value.identifier.trim(), form.value.password, route.query.redirect)
}
</script>

<template>
  <AuthShell
    headline="Élevez vos compétences"
    text="Accédez à vos formations en théologie et en missiologie, suivez votre progression et obtenez vos certificats."
  >
    <div class="mb-4">
      <h2 class="fw-bold mb-2 text-dark-blue">Connexion</h2>
      <p class="text-muted mb-0">Ravi de vous revoir ! Connectez-vous à votre espace.</p>
    </div>

    <div v-if="justRegistered && !error" class="alert alert-success custom-alert" role="status">
      <i class="bi bi-envelope-check-fill me-2"></i>
      <strong>Compte créé !</strong> Vérifiez votre boîte email : un lien de confirmation vient de vous être envoyé.
      Vous pouvez déjà vous connecter ci-dessous.
    </div>

    <div v-if="error" class="alert alert-danger custom-alert anim-shake" role="alert">
      <i class="bi bi-exclamation-triangle-fill me-2"></i>
      {{ error }}
    </div>

    <form @submit.prevent="loginWithIdentifier" novalidate>
      <div class="mb-3">
        <label for="identifier" class="form-label fw-semibold">Email ou téléphone</label>
        <div class="input-group custom-input-group">
          <span class="input-group-text"><i class="bi bi-person"></i></span>
          <input
            type="text"
            class="form-control"
            id="identifier"
            v-model="form.identifier"
            placeholder="vous@exemple.com ou +229…"
            autocomplete="username"
            required
          >
        </div>
      </div>

      <div class="mb-4">
        <div class="d-flex justify-content-between align-items-center mb-1 gap-2 flex-wrap">
          <label for="password" class="form-label fw-semibold mb-0">Mot de passe</label>
          <RouterLink to="/forgot-password" class="auth-link small text-decoration-none">Mot de passe oublié ?</RouterLink>
        </div>
        <div class="input-group custom-input-group">
          <span class="input-group-text"><i class="bi bi-lock"></i></span>
          <input
            type="password"
            class="form-control"
            id="password"
            v-model="form.password"
            placeholder="Votre mot de passe"
            autocomplete="current-password"
            required
          >
        </div>
      </div>

      <div class="d-grid mb-4">
        <button
          type="submit"
          class="btn btn-primary btn-lg custom-btn"
          :disabled="loading || !form.identifier.trim() || !form.password"
        >
          <span v-if="loading" class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>
          <span v-if="loading">Connexion en cours…</span>
          <span v-else>Se connecter <i class="bi bi-arrow-right ms-1"></i></span>
        </button>
      </div>
    </form>

    <div class="text-center">
      <p class="text-muted mb-0">
        Nouveau sur la plateforme ?
        <RouterLink
          :to="{ path: '/register', query: route.query.redirect ? { redirect: route.query.redirect } : {} }"
          class="auth-link fw-bold text-decoration-none"
        >Créer un compte</RouterLink>
      </p>
    </div>
  </AuthShell>
</template>
