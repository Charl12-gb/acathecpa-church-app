<script setup lang="ts">
import { ref, computed, onBeforeMount } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { useAuthStore } from '../../stores/auth'
import AuthShell from './AuthShell.vue'

const authStore = useAuthStore()
const router = useRouter()

// Already signed in: nothing to recover, go to the personal space.
onBeforeMount(() => {
  if (authStore.isAuthenticated) router.replace('/dashboard')
})

const email = ref('')
const message = ref('')
const loading = computed(() => authStore.loading)
const error = computed(() => authStore.error)
authStore.error = ''

const handleSubmit = async () => {
  message.value = ''
  authStore.error = ''
  const result = await authStore.requestPasswordReset(email.value.trim())
  if (result.success) {
    // Same message whether the address is known or not (no account disclosure).
    message.value = result.message || 'Si un compte existe avec cette adresse, un lien vient de lui être envoyé.'
    email.value = ''
  }
}
</script>

<template>
  <AuthShell
    headline="Retrouvez l'accès à vos formations"
    text="Indiquez l'adresse email de votre compte : nous vous envoyons un lien pour choisir un nouveau mot de passe."
    title="Mot de passe oublié"
    subtitle="Vous recevrez un lien valable quelques minutes."
    :points="[
      'Un lien personnel envoyé à votre adresse',
      'Valable quelques minutes, pour votre sécurité',
      'Vos cours et certificats vous attendent',
    ]"
  >
    <div v-if="error" class="pub-alert pub-alert--error auth-alert" role="alert">
      <i class="bi bi-exclamation-triangle-fill" aria-hidden="true"></i>
      <span class="auth-alert-text">{{ error }}</span>
    </div>
    <div v-if="message" class="pub-alert pub-alert--success auth-alert" role="status">
      <i class="bi bi-envelope-check-fill" aria-hidden="true"></i>
      <span class="auth-alert-text">{{ message }}</span>
    </div>

    <form class="auth-form" @submit.prevent="handleSubmit">
      <div class="pub-field">
        <label for="email" class="pub-label">Adresse email</label>
        <div class="auth-control">
          <i class="bi bi-envelope auth-control-icon" aria-hidden="true"></i>
          <input
            id="email"
            v-model="email"
            type="email"
            class="pub-input"
            placeholder="vous@exemple.com"
            autocomplete="email"
            required
          />
        </div>
      </div>

      <button type="submit" class="pub-btn pub-btn--gold pub-btn--block auth-submit" :disabled="loading">
        <template v-if="loading">
          <span class="spinner-border auth-spinner" aria-hidden="true"></span>
          Envoi en cours…
        </template>
        <template v-else>Recevoir le lien <i class="bi bi-arrow-right" aria-hidden="true"></i></template>
      </button>
    </form>

    <p class="auth-foot">
      Vous vous en souvenez ?
      <RouterLink to="/login" class="auth-link">Retour à la connexion</RouterLink>
    </p>
  </AuthShell>
</template>
