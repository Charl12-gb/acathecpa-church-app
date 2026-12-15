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
// Renvoyé ici parce que la session a expiré (25d).
const sessionExpired = computed(() => !!route.query.sessionExpired)

// Pas d'ancien message d'erreur (d'une autre page) à l'arrivée.
authStore.error = ''

const form = ref({
  identifier: '',
  password: '',
})
const showPassword = ref(false)

const loginWithIdentifier = async () => {
  await authStore.login(form.value.identifier.trim(), form.value.password, route.query.redirect)
}
</script>

<template>
  <AuthShell
    headline="Élevez vos compétences"
    text="Accédez à vos formations en théologie et en missiologie, suivez votre progression et obtenez vos certificats."
    title="Connexion"
    subtitle="Ravi de vous revoir ! Connectez-vous à votre espace."
    :points="[
      'Reprenez vos cours là où vous les avez laissés',
      'Suivez votre progression leçon après leçon',
      'Retrouvez vos certificats vérifiables',
    ]"
  >
    <div v-if="justRegistered && !error" class="pub-alert pub-alert--success auth-alert" role="status">
      <i class="bi bi-envelope-check-fill" aria-hidden="true"></i>
      <span>
        <strong>Compte créé !</strong> Vérifiez votre boîte email : un lien de confirmation vient de vous être envoyé.
        Vous pouvez déjà vous connecter ci-dessous.
      </span>
    </div>

    <div v-if="sessionExpired && !error" class="pub-alert pub-alert--info auth-alert" role="status">
      <i class="bi bi-clock-history" aria-hidden="true"></i>
      <span>
        <strong>Votre session a expiré.</strong> Reconnectez-vous pour retrouver votre espace.
      </span>
    </div>

    <div v-if="error" class="pub-alert pub-alert--error auth-alert anim-shake" role="alert">
      <i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i>
      <span class="auth-alert-text">{{ error }}</span>
    </div>

    <form class="auth-form" novalidate @submit.prevent="loginWithIdentifier">
      <div class="pub-field">
        <label for="identifier" class="pub-label">Email ou téléphone</label>
        <div class="auth-control">
          <i class="bi bi-person auth-control-icon" aria-hidden="true"></i>
          <input
            id="identifier"
            v-model="form.identifier"
            type="text"
            class="pub-input"
            placeholder="vous@exemple.com ou +229…"
            autocomplete="username"
            required
          >
        </div>
      </div>

      <div class="pub-field">
        <div class="auth-label-row">
          <label for="password" class="pub-label">Mot de passe</label>
          <RouterLink to="/forgot-password" class="auth-link auth-link--sm">Mot de passe oublié ?</RouterLink>
        </div>
        <div class="auth-control auth-control--eye">
          <i class="bi bi-lock auth-control-icon" aria-hidden="true"></i>
          <input
            id="password"
            v-model="form.password"
            :type="showPassword ? 'text' : 'password'"
            class="pub-input"
            placeholder="Votre mot de passe"
            autocomplete="current-password"
            required
          >
          <button
            type="button"
            class="auth-eye"
            aria-label="Afficher le mot de passe"
            aria-controls="password"
            :aria-pressed="showPassword"
            @click="showPassword = !showPassword"
          >
            <i class="bi" :class="showPassword ? 'bi-eye-slash' : 'bi-eye'" aria-hidden="true"></i>
          </button>
        </div>
      </div>

      <button
        type="submit"
        class="pub-btn pub-btn--gold pub-btn--block auth-submit"
        :disabled="loading || !form.identifier.trim() || !form.password"
      >
        <template v-if="loading">
          <span class="spinner-border auth-spinner" aria-hidden="true"></span>
          Connexion en cours…
        </template>
        <template v-else>Se connecter <i class="bi bi-arrow-right" aria-hidden="true"></i></template>
      </button>
    </form>

    <p class="auth-foot">
      Nouveau sur la plateforme ?
      <RouterLink
        :to="{ path: '/register', query: route.query.redirect ? { redirect: route.query.redirect } : {} }"
        class="auth-link"
      >Créer un compte</RouterLink>
    </p>
  </AuthShell>
</template>
